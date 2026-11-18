"""FastAPI service: GET /health and POST /chat.

Run locally:  uvicorn incident_swarm.app.api:app --reload
"""

from __future__ import annotations

import logging
import uuid
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from langgraph.errors import GraphRecursionError
from livekit import api as livekit_api
from pydantic import BaseModel, Field

from incident_swarm.app import tracing
from incident_swarm.app.chat_history import ChatHistoryStore
from incident_swarm.app.graph import build_graph
from incident_swarm.app.nodes import (
    Services,
    default_metrics_tool,
    default_procedural_search,
    default_runbook_search,
)
from incident_swarm.config import ROOT, Settings, get_settings, load_model_config
from incident_swarm.memory import cag

log = logging.getLogger("api")
VERSION = "0.1.0"


class ChatRequest(BaseModel):
    """One user turn."""

    message: str = Field(min_length=1, max_length=4000)
    session_id: str | None = None
    employee_id: str | None = Field(default=None, pattern=r"^EMP-\d{4}$")
    channel: Literal["chat", "voice"] = "chat"


class ChatResponse(BaseModel):
    """The agent's reply plus the facts a client or grader wants to see."""

    session_id: str
    ticket_id: str | None
    reply: str
    ticket_type: str | None
    severity: str | None
    service: str | None
    cache_hit: bool
    escalated_to_human: bool
    escalation_reason: str | None
    needs_voice_escalation: bool
    runbook_citations: list[dict]
    procedural_citations: list[dict] = Field(default_factory=list)
    path: list[str]


class VoiceTokenResponse(BaseModel):
    """Access token and connection endpoint for a LiveKit room."""

    token: str
    url: str
    room: str
    identity: str
    server_time: str



def default_services() -> Services:
    """Production services: CAG FAQ cache, Observability MCP telemetry, and Runbook/Procedural retrieval."""
    faq = ROOT / "config" / "faq.yaml"
    cag_lookup = None
    if faq.exists():
        entries, _ = cag.load_faq(faq)
        cag_lookup = cag.FaqCache(entries).lookup
    else:
        log.warning("config/faq.yaml not found: running without the FAQ cache")

    return Services(
        cag_lookup=cag_lookup,
        metrics_tool=default_metrics_tool,
        runbook_search=default_runbook_search,
        procedural_search=default_procedural_search,
    )


def create_app(graph=None, settings: Settings | None = None, history_store=None) -> FastAPI:
    """Build the app. Tests pass their own graph; production uses the defaults."""
    if settings is None:
        try:
            settings = get_settings()
        except Exception as exc:  # noqa: BLE001 - e.g. no .env in a bare container: tracing off
            log.warning("settings unavailable (%s); tracing disabled", exc)
            settings = Settings.model_construct()
    limits = load_model_config().limits
    compiled = graph or build_graph(default_services(), limits)
    history = history_store or ChatHistoryStore(getattr(settings, "database_url", None))
    max_hops = int(limits["max_hops"])

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        yield
        tracing.flush()

    app = FastAPI(title="IT Support & Incident Resolution Swarm", version=VERSION, lifespan=lifespan)

    @app.get("/", include_in_schema=False)
    @app.get("/ui", include_in_schema=False)
    def serve_ui():
        """Serve the modern Enterprise Ops Console UI."""
        ui_file = ROOT / "src" / "incident_swarm" / "app" / "static" / "index.html"
        if not ui_file.exists():
            # Fallback when running inside container package install
            import incident_swarm
            pkg_root = Path(incident_swarm.__file__).parent
            ui_file = pkg_root / "app" / "static" / "index.html"
        return FileResponse(ui_file)

    @app.get("/health")
    def health() -> dict:
        """Liveness check used by the load balancer."""
        return {"status": "ok", "version": VERSION, "tracing": bool(
            getattr(settings, "langfuse_public_key", None))}

    @app.get("/chat/history")
    def list_chat_history(employee_id: str = Query(pattern=r"^EMP-\d{4}$")) -> dict:
        """List recent conversations for an employee ID (prototype identity, not authentication)."""
        try:
            return {"conversations": history.list_conversations(employee_id)}
        except Exception:
            log.exception("Could not load chat history")
            raise HTTPException(status_code=503, detail="chat history is unavailable") from None

    @app.get("/chat/history/{session_id}")
    def get_chat_history(
        session_id: str,
        employee_id: str = Query(pattern=r"^EMP-\d{4}$"),
    ) -> dict:
        """Load a conversation only when it is associated with the requested employee ID."""
        try:
            conversation = history.get_conversation(employee_id, session_id)
        except Exception:
            log.exception("Could not load chat session %s", session_id)
            raise HTTPException(status_code=503, detail="chat history is unavailable") from None
        if conversation is None:
            raise HTTPException(status_code=404, detail="conversation not found")
        return conversation

    @app.get("/voice/token", response_model=VoiceTokenResponse)
    def voice_token(
        room: str = "incident-room",
        identity: str | None = None,
        name: str | None = None,
    ) -> VoiceTokenResponse:
        """Issue a JWT token to connect to a LiveKit voice room."""
        user_identity = identity or f"user-{uuid.uuid4().hex[:8]}"
        user_name = name or f"User-{user_identity[-4:]}"
        api_key = getattr(settings, "livekit_api_key", None) or "devkey"
        api_secret = getattr(settings, "livekit_api_secret", None) or (
            "secret_key_development_32_characters_long_min"
        )
        lk_url = getattr(settings, "livekit_url", None) or "ws://localhost:7880"

        grant = livekit_api.VideoGrants(room_join=True, room=room)
        token = (
            livekit_api.AccessToken(api_key, api_secret)
            .with_identity(user_identity)
            .with_name(user_name)
            .with_grants(grant)
            .to_jwt()
        )
        return VoiceTokenResponse(
            token=token,
            url=lk_url,
            room=room,
            identity=user_identity,
            server_time=datetime.now(UTC).isoformat(),
        )


    @app.post("/chat", response_model=ChatResponse)
    def chat(req: ChatRequest) -> ChatResponse:
        """Run one turn through the swarm. The same session_id continues the same conversation."""
        session_id = req.session_id or uuid.uuid4().hex
        if req.employee_id:
            try:
                owned = history.start_turn(req.employee_id, session_id, req.message)
            except Exception:
                log.exception("Could not persist chat turn for session %s", session_id)
                raise HTTPException(status_code=503, detail="chat history is unavailable") from None
            if not owned:
                raise HTTPException(status_code=404, detail="conversation not found")
        config = tracing.run_config(session_id, req.channel, max_hops, tracing.make_handler(settings))
        inputs = {"messages": [("user", req.message)], "session_id": session_id, "channel": req.channel}
        try:
            state = compiled.invoke(inputs, config)
        except GraphRecursionError:
            log.error("recursion limit hit for session %s", session_id)
            if req.employee_id:
                try:
                    history.finish_turn(
                        req.employee_id,
                        session_id,
                        "I could not finish this automatically, so I'm handing it to a human engineer.",
                    )
                except Exception:
                    log.exception("Could not persist escalation reply for session %s", session_id)
            return ChatResponse(
                session_id=session_id, ticket_id=None, cache_hit=False, ticket_type=None, severity=None,
                service=None, escalated_to_human=True, needs_voice_escalation=False,
                escalation_reason="loop guard: the graph exceeded its step limit",
                reply="I could not finish this automatically, so I'm handing it to a human engineer.",
                runbook_citations=[], path=[])
        except Exception:
            log.exception("graph failed for session %s", session_id)
            raise HTTPException(status_code=500, detail="internal error while handling the request") from None
        if req.employee_id:
            try:
                saved = history.finish_turn(req.employee_id, session_id, state.get("reply", ""))
            except Exception:
                log.exception("Could not persist chat reply for session %s", session_id)
                raise HTTPException(status_code=503, detail="chat history is unavailable") from None
            if not saved:
                raise HTTPException(status_code=404, detail="conversation not found")
        return ChatResponse(
            session_id=session_id, ticket_id=state.get("ticket_id"), reply=state.get("reply", ""),
            ticket_type=state.get("ticket_type"), severity=state.get("severity"), service=state.get("service"),
            cache_hit=state.get("cache_hit", False), escalated_to_human=state.get("escalated_to_human", False),
            escalation_reason=state.get("escalation_reason"),
            needs_voice_escalation=state.get("needs_voice_escalation", False),
            runbook_citations=state.get("runbook_citations", []),
            procedural_citations=state.get("procedural_citations", []),
            path=state.get("path", []))

    return app


app = create_app()

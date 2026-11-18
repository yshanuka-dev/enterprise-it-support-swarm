"""Persistence for employee-scoped chat history."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

_CREATE_TABLES = """
CREATE TABLE IF NOT EXISTS chat_conversations (
    session_id TEXT PRIMARY KEY,
    employee_id TEXT NOT NULL,
    title TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_chat_conversations_employee_updated
    ON chat_conversations (employee_id, updated_at DESC);
CREATE TABLE IF NOT EXISTS chat_messages (
    id BIGSERIAL PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES chat_conversations(session_id) ON DELETE CASCADE,
    role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
    content TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_chat_messages_session_created
    ON chat_messages (session_id, created_at, id);
"""


class ChatHistoryStore:
    """PostgreSQL-backed chat history; history requires a configured database."""

    def __init__(self, dsn: str | None) -> None:
        self.dsn = dsn

    def _connect(self):
        if not self.dsn:
            raise RuntimeError("DATABASE_URL is required to use persistent chat history")

        import psycopg

        return psycopg.connect(self.dsn)

    @staticmethod
    def _ensure_tables(conn: Any) -> None:
        with conn.cursor() as cur:
            cur.execute(_CREATE_TABLES)

    def start_turn(self, employee_id: str, session_id: str, message: str) -> bool:
        """Create/verify a conversation and append a user turn."""
        with self._connect() as conn:
            self._ensure_tables(conn)
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO chat_conversations (session_id, employee_id, title)
                    VALUES (%s, %s, %s)
                    ON CONFLICT (session_id) DO NOTHING;
                    """,
                    (session_id, employee_id, message[:80]),
                )
                cur.execute(
                    "SELECT employee_id FROM chat_conversations WHERE session_id = %s;",
                    (session_id,),
                )
                row = cur.fetchone()
                if row is None or row[0] != employee_id:
                    return False
                cur.execute(
                    "INSERT INTO chat_messages (session_id, role, content) VALUES (%s, 'user', %s);",
                    (session_id, message),
                )
                cur.execute(
                    "UPDATE chat_conversations SET updated_at = NOW() WHERE session_id = %s;",
                    (session_id,),
                )
        return True

    def finish_turn(self, employee_id: str, session_id: str, reply: str) -> bool:
        """Append the assistant response, only for the owning employee."""
        with self._connect() as conn:
            self._ensure_tables(conn)
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO chat_messages (session_id, role, content)
                    SELECT session_id, 'assistant', %s FROM chat_conversations
                    WHERE session_id = %s AND employee_id = %s;
                    """,
                    (reply, session_id, employee_id),
                )
                if cur.rowcount != 1:
                    return False
                cur.execute(
                    "UPDATE chat_conversations SET updated_at = NOW() WHERE session_id = %s;",
                    (session_id,),
                )
        return True

    def list_conversations(self, employee_id: str) -> list[dict[str, Any]]:
        """Return recent conversations owned by an employee."""
        with self._connect() as conn:
            self._ensure_tables(conn)
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT session_id, title, created_at, updated_at
                    FROM chat_conversations
                    WHERE employee_id = %s
                    ORDER BY updated_at DESC
                    LIMIT 100;
                    """,
                    (employee_id,),
                )
                rows = cur.fetchall()
        return [
            {
                "session_id": row[0],
                "title": row[1],
                "created_at": row[2].isoformat(),
                "updated_at": row[3].isoformat(),
            }
            for row in rows
        ]

    def get_conversation(self, employee_id: str, session_id: str) -> dict[str, Any] | None:
        """Return one owned conversation with its user and assistant messages."""
        with self._connect() as conn:
            self._ensure_tables(conn)
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT session_id, title, created_at, updated_at
                    FROM chat_conversations
                    WHERE session_id = %s AND employee_id = %s;
                    """,
                    (session_id, employee_id),
                )
                conversation = cur.fetchone()
                if conversation is None:
                    return None
                cur.execute(
                    """
                    SELECT role, content, created_at FROM chat_messages
                    WHERE session_id = %s ORDER BY created_at, id;
                    """,
                    (session_id,),
                )
                messages = cur.fetchall()
        return {
            "session_id": conversation[0],
            "title": conversation[1],
            "created_at": conversation[2].isoformat(),
            "updated_at": conversation[3].isoformat(),
            "messages": [
                {"role": row[0], "content": row[1], "created_at": row[2].isoformat()}
                for row in messages
            ],
        }


class InMemoryChatHistoryStore:
    """Non-persistent test double; production app uses ChatHistoryStore."""

    def __init__(self) -> None:
        self.conversations: dict[str, dict[str, Any]] = {}

    def start_turn(self, employee_id: str, session_id: str, message: str) -> bool:
        conversation = self.conversations.get(session_id)
        if conversation and conversation["employee_id"] != employee_id:
            return False
        now = datetime.now(UTC).isoformat()
        if conversation is None:
            conversation = {
                "session_id": session_id,
                "employee_id": employee_id,
                "title": message[:80],
                "created_at": now,
                "updated_at": now,
                "messages": [],
            }
            self.conversations[session_id] = conversation
        conversation["messages"].append({"role": "user", "content": message, "created_at": now})
        conversation["updated_at"] = now
        return True

    def finish_turn(self, employee_id: str, session_id: str, reply: str) -> bool:
        conversation = self.conversations.get(session_id)
        if conversation is None or conversation["employee_id"] != employee_id:
            return False
        now = datetime.now(UTC).isoformat()
        conversation["messages"].append({"role": "assistant", "content": reply, "created_at": now})
        conversation["updated_at"] = now
        return True

    def list_conversations(self, employee_id: str) -> list[dict[str, Any]]:
        conversations = [
            {key: value for key, value in item.items() if key != "messages"}
            for item in self.conversations.values()
            if item["employee_id"] == employee_id
        ]
        return sorted(conversations, key=lambda item: item["updated_at"], reverse=True)[:100]

    def get_conversation(self, employee_id: str, session_id: str) -> dict[str, Any] | None:
        conversation = self.conversations.get(session_id)
        if conversation is None or conversation["employee_id"] != employee_id:
            return None
        return dict(conversation)

# 3-Minute Capstone Demo Video Script & Walkthrough

**Target Duration**: 3 minutes (180 seconds)  
**Goal**: Demonstrate all rubric criteria in a crisp, continuous recording.  
**Screen Setup**: 
- Left 2/3 of screen: Web Ops Console UI (`http://localhost:8000`)
- Right 1/3 of screen: Terminal (running tests) or Langfuse Cloud dashboard tab ready

---

## ⏱️ Timeline & Step-by-Step Actions

### **Segment 1: Tier 1 FAQ Instant Cache Hit (0:00 – 0:30)**

* **Spoken**:  
  > *"Welcome to the Enterprise IT Incident Resolution Swarm demonstration. First, let's observe our Cache-Augmented Generation (CAG) fast path for Tier 1 requests."*
* **Action on Screen**:
  1. Click the quick prompt pill: `VPN FAQ (CAG Cache)` (or type *"How to reset VPN?"*).
  2. Hit Enter.
* **Observe & Highlight**:
  - Point to the instant response ($<15\text{ms}$).
  - Point to the right sidebar: **Cited SOP Runbooks** and note that the turn completely bypassed agent LLM loops, returning $0 cost.

---

### **Segment 2: Critical Incident Investigation & Trace Chain (0:30 – 1:15)**

* **Spoken**:  
  > *"Now let's trigger a multi-tier infrastructure incident. Here, an engineer reports that auth-db is down and rejecting connections."*
* **Action on Screen**:
  1. Click `auth-db Down (L1-L3)` (or type *"auth-db is down and rejecting connections"*).
  2. Hit Enter.
* **Observe & Highlight**:
  - Show the response detailing:
    - **L1 Classification**: Critical outage on `auth` service.
    - **L2 Observability**: Telemetry check on PostgreSQL database.
    - **L3 Resolution**: Runbook `RB-PG-CONNECTIONS` cited with procedural precedent from past incidents.
    - **Security Clearance**: Verified `restart_service` approved for employee `EMP-0012`.
  - Switch briefly to the **Langfuse Tracing tab**:
    - Show the full trace chain: `intake` $\rightarrow$ `l1_triage` $\rightarrow$ `l2_investigator` $\rightarrow$ `l3_resolver` $\rightarrow$ `writeback`.
    - Point out the token usage and cost per model tier.

---

### **Segment 3: Live Voice Call, Barge-In & Clearance Restart (1:15 – 2:15)**

* **Spoken**:  
  > *"Next, let's test the voice path with our LiveKit voice agent. We'll report an outage, demonstrate barge-in interruption, and execute a clearance-checked mock restart."*
* **Action on Screen**:
  1. Click the **Voice** button in the bottom left corner to open the voice orb overlay.
  2. Speak: *"Redis is out of memory on prod-cache-01"*
  3. When the agent begins speaking its response, **interrupt verbally**:  
     Say: *"Stop, check clearance and restart redis-cluster for EMP-0012."*
* **Observe & Highlight**:
  - The voice agent immediately halts speaking (barge-in handled).
  - The agent verifies clearance with SQL permissions and executes the `restart_service` Action MCP tool.
  - The voice agent verbally confirms: *"Restart executed successfully. Service redis-cluster has been restarted and verified healthy. Audit trail reference: AUD-..."*
  - Close the voice overlay and point out that the interrupted turn was cleanly tagged `[interrupted]` without storing unsaid words in memory.

---

### **Segment 4: Ambiguous Input Fallback & Procedural Memory (2:15 – 2:45)**

* **Spoken**:  
  > *"Now let's examine ambiguous input handling and procedural memory recall."*
* **Action on Screen**:
  1. Type: *"it is broken"* $\rightarrow$ Agent asks: *"Which system or device is affected, and what error do you see?"*
  2. Type: *"still broken"* $\rightarrow$ Agent gracefully escalates: *"I'm handing this to a human engineer: the request is still unclear after a clarifying question."*
  3. Type a memory recall question: *"The cache memory is full and rejecting keys"* $\rightarrow$ Agent recalls precedent from earlier Redis OOM incidents!

---

### **Segment 5: Observability, Cost Savings & 100% Green CI (2:45 – 3:00)**

* **Spoken**:  
  > *"Finally, reviewing our Langfuse dashboard: by routing 42% of traffic to the CAG cache, using Gemini Flash Lite for triage and voice, and reserving Grok for hard reasoning, we achieved a 93% reduction in inference costs. In our terminal, all 170+ unit tests and all 7 golden eval scenarios pass with a 100% pass rate. Thank you!"*
* **Action on Screen**:
  - Show the Langfuse cost breakdown chart.
  - Flip to terminal showing `170 passed, 0 failures` from `pytest`.
  - Conclude recording.

---

## 💡 Quick Tips for High Marks
1. Keep the audio clear—speak directly into your microphone.
2. Don't pause too long between turns; keep the momentum brisk and confident.
3. Keep the 5 golden highlights clear: CAG cache hit, LangGraph trace, Voice barge-in, Action clearance check, and Langfuse cost dashboard.

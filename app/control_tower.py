"""Streamlit Control Tower — P01 Enterprise AI Workflow & Multi-Channel Automation Hub.

A bounded-MVP control tower for inspecting and operating the FastAPI automation hub.
All integrations are simulated unless wired to real endpoints. See docs/INTEGRATIONS.md.
"""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import streamlit as st

APP_DIR = Path(__file__).resolve().parents[2]
BASE_URL = "http://localhost:8000"

st.set_page_config(page_title="fotros lab — P01 Control Tower", page_icon="🗼", layout="wide")

# Minimal, disciplined 8px-inspired styling (Slate/Charcoal high-contrast).
st.markdown(
    """
    <style>
    :root { --slate: #0f172a; --charcoal: #1e293b; --teal: #2dd4bf; --muted: #94a3b8; }
    .block-container { padding-top: 1rem; padding-bottom: 2rem; max-width: 1440px; }
    h1, h2, h3 { color: #0f172a; }
    .kpi { background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 12px 16px; }
    .kpi-label { color: #64748b; font-size: 0.875rem; }
    .kpi-value { font-size: 1.5rem; font-weight: 700; color: #0f172a; }
    .tag { display: inline-block; font-size: 0.75rem; padding: 2px 8px; border-radius: 999px; margin-right: 6px; }
    .tag-pending { background: #fef3c7; color: #92400e; }
    .tag-delivered { background: #d1fae5; color: #065f46; }
    .tag-failed { background: #fee2e2; color: #991b1b; }
    .tag-simulated { background: #e2e8f0; color: #334155; }
    .small { font-size: 0.875rem; color: #475569; }
    </style>
    """,
    unsafe_allow_html=True,
)

st.title("🗼 P01 Control Tower")
st.caption("Enterprise AI Workflow & Multi-Channel Automation Hub · fotros lab · bounded MVP · all integrations simulated")

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
@st.cache_data(ttl=5)
def _get(path: str):
    try:
        r = httpx.get(f"{BASE_URL}{path}", timeout=5.0)
        if r.status_code == 404:
            return None
        r.raise_for_status()
        return r.json()
    except Exception as exc:
        st.error(f"Backend unreachable at {BASE_URL}: {exc}")
        return None


def _post(path: str, json_body: dict | None = None):
    try:
        r = httpx.post(f"{BASE_URL}{path}", json=json_body or {}, timeout=15.0)
        r.raise_for_status()
        return r.json()
    except Exception as exc:
        st.error(f"Request failed: {exc}")
        return None


def tag(status: str) -> str:
    mapping = {
        "pending_approval": "pending_approval",
        "delivered": "delivered",
        "dead_lettered": "failed",
        "failed": "failed",
        "rejected_duplicate": "failed",
    }
    cls = mapping.get(status, "simulated")
    return f'<span class="tag tag-{cls}">{status.replace("_", " ").title()}</span>'


# ---------------------------------------------------------------------------
# Sidebar navigation
# ---------------------------------------------------------------------------
section = st.sidebar.radio(
    "Navigate",
    ["Dashboard", "Intake Simulator", "Approval Queue", "Dead-Letter Queue", "Audit Logs", "Telemetry"],
    index=0,
)
st.sidebar.divider()
st.sidebar.markdown("### Backend")
if st.sidebar.button("Health check"):
    health = _get("/health")
    st.sidebar.json(health or {})
st.sidebar.markdown("---")
st.sidebar.markdown(
    '<span class="tag tag-simulated">Simulated CRM</span><br>'
    '<span class="tag tag-simulated">Rule-based classifier</span><br>'
    '<span class="tag tag-simulated">No live customer data</span>',
    unsafe_allow_html=True,
)

# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------
if section == "Dashboard":
    runs = _get("/runs?limit=200") or []
    dlq = _get("/dlq") or []
    telemetry = _get("/telemetry") or {}

    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.markdown('<div class="kpi"><div class="kpi-label">Total runs</div><div class="kpi-value">{}</div></div>'.format(len(runs)), unsafe_allow_html=True)
    with col2:
        delivered = sum(1 for r in runs if r.get("status") == "delivered")
        st.markdown('<div class="kpi"><div class="kpi-label">Delivered</div><div class="kpi-value">{}</div></div>'.format(delivered), unsafe_allow_html=True)
    with col3:
        pending = sum(1 for r in runs if r.get("status") == "pending_approval")
        st.markdown('<div class="kpi"><div class="kpi-label">Awaiting approval</div><div class="kpi-value">{}</div></div>'.format(pending), unsafe_allow_html=True)
    with col4:
        dead = sum(1 for r in runs if r.get("status") in ("dead_lettered", "failed"))
        st.markdown('<div class="kpi"><div class="kpi-label">Dead-lettered / failed</div><div class="kpi-value">{}</div></div>'.format(dead), unsafe_allow_html=True)

    st.subheader("Recent runs")
    if runs:
        import pandas as pd

        df = pd.DataFrame(
            [
                {
                    "Run ID": r["run_id"][:8],
                    "Channel": r["channel"],
                    "Subject": r["subject"][:60],
                    "Status": r["status"],
                    "Confidence": (r.get("classification") or {}).get("confidence", "—"),
                    "Delivered": bool(r.get("delivery")),
                }
                for r in runs[:10]
            ]
        )
        st.dataframe(df, use_container_width=True, hide_index=True)
    else:
        st.info("No runs yet. Use the Intake Simulator to submit a message.")

    st.subheader("Telemetry snapshot")
    if telemetry:
        col1, col2, col3 = st.columns(3)
        col1.metric("Stages measured", telemetry.get("stages", 0))
        col2.metric("Total latency (ms)", telemetry.get("total_latency_ms", 0))
        col3.metric("SLA breaches", telemetry.get("sla_breaches", 0))

# ---------------------------------------------------------------------------
# Intake Simulator
# ---------------------------------------------------------------------------
elif section == "Intake Simulator":
    st.subheader("Submit intake message (simulated channel)")
    with st.form("intake_form"):
        channel = st.selectbox("Channel", ["email", "ticket", "order"], index=0)
        subject = st.text_input("Subject", value="Billing question about last invoice")
        text = st.text_area(
            "Message body",
            value="I was charged twice for the same invoice last month. Can you please refund the duplicate charge?",
            height=160,
        )
        idem = st.text_input("Idempotency key (optional)", placeholder="Leave blank for a new run")
        meta_json = st.text_area("Metadata JSON (optional)", value="{}", height=100)
        submitted = st.form_submit_button("Submit to pipeline")

    if submitted:
        try:
            metadata = json.loads(meta_json) if meta_json.strip() else {}
        except json.JSONDecodeError:
            st.error("Invalid metadata JSON")
            metadata = {}
        payload = {
            "channel": channel,
            "subject": subject,
            "text": text,
            "metadata": metadata,
            "idempotency_key": idem or None,
        }
        result = _post("/intake", payload)
        if result:
            run = result["run"]
            st.success("Run submitted.")
            st.json(run)
            if result.get("approval_required"):
                st.warning("⚠️ Confidence below 85% — awaiting human approval. Visit Approval Queue.")
            elif result.get("duplicate"):
                st.info("Duplicate idempotency key — cached result returned.")

# ---------------------------------------------------------------------------
# Approval Queue
# ---------------------------------------------------------------------------
elif section == "Approval Queue":
    st.subheader("Human-in-the-loop approval queue (confidence < 85%)")
    runs = _get("/runs?limit=200") or []
    pending = [r for r in runs if r.get("status") == "pending_approval"]
    if not pending:
        st.info("No runs awaiting approval.")
    for r in pending:
        with st.expander(f"{r['run_id'][:8]} · {r['channel']} · {r['subject'][:50]}"):
            st.write(f"**Subject:** {r['subject']}")
            st.write(f"**Text:** {r['text'][:300]}")
            conf = (r.get("classification") or {}).get("confidence")
            st.write(f"**Classification confidence:** {conf} (threshold 0.85)")
            st.write(f"**Category:** {(r.get('classification') or {}).get('category')}")
            st.write(f"**Extraction:** {json.dumps(r.get('extraction') or {}, indent=2)}")
            col1, col2 = st.columns(2)
            if col1.button(f"Approve {r['run_id'][:8]}", key=f"approve-{r['run_id']}"):
                res = _post(f"/approve/{r['run_id']}")
                if res:
                    st.success("Approved and delivered.")
                    st.rerun()

# ---------------------------------------------------------------------------
# Dead-Letter Queue
# ---------------------------------------------------------------------------
elif section == "Dead-Letter Queue":
    st.subheader("Dead-letter queue & one-click replay")
    dlq = _get("/dlq") or []
    if not dlq:
        st.info("DLQ is empty.")
    for e in dlq:
        with st.expander(f"{e['entry_id'][:8]} · {e['channel']} · {e['failure_reason'][:60]}"):
            st.write(f"**Source run:** {e['run_id'][:8]}")
            st.write(f"**Subject:** {e['subject']}")
            st.write(f"**Reason:** {e['failure_reason']}")
            st.write(f"**Failed at:** {e['failed_at']}")
            st.write(f"**Retries:** {e['retry_count']}")
            st.write(f"**Replayed:** {e.get('replayed', False)}")
            if st.button(f"Replay now", key=f"replay-{e['entry_id']}"):
                res = _post(f"/replay/{e['entry_id']}")
                if res:
                    st.success("Replay submitted.")
                    st.rerun()

# ---------------------------------------------------------------------------
# Audit Logs
# ---------------------------------------------------------------------------
elif section == "Audit Logs":
    st.subheader("Audit logs (CSV / JSONL)")
    audit_info = _get("/audit") or {}
    st.json(audit_info)
    st.write("Open the files under `Portfolio delivery/data/audit/` for the complete, immutable event log.")

# ---------------------------------------------------------------------------
# Telemetry
# ---------------------------------------------------------------------------
elif section == "Telemetry":
    st.subheader("Per-stage latency / token cost / SLA telemetry")
    telemetry = _get("/telemetry") or {}
    st.json(telemetry)
    st.caption("Latency and cost are measured from actual MVP runs. Token cost is a simulation estimate, not a real provider bill.")

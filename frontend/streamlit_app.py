import json
import os
import uuid
from datetime import datetime
from typing import Optional

import plotly.graph_objects as go
import requests
import streamlit as st

API_URL = os.getenv("API_URL", "http://localhost:8000")

st.set_page_config(
    page_title="FinBot AI",
    page_icon="💬",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Custom CSS ──────────────────────────────────────────────────────────────────
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

:root {
    --primary: #6C63FF;
    --primary-light: #8B83FF;
    --bg-dark: #0E1117;
    --bg-card: #1A1D27;
    --bg-hover: #252836;
    --text-primary: #EAEAEA;
    --text-secondary: #9CA3AF;
    --border: #2D3142;
    --success: #10B981;
    --danger: #EF4444;
}

html, body, [class*="css"] {
    font-family: 'Inter', sans-serif;
}

#MainMenu {visibility: hidden;}
footer {visibility: hidden;}
header {visibility: visible;}

/* Keep native sidebar open/close control accessible */
[data-testid="collapsedControl"] {
    visibility: visible !important;
    opacity: 1 !important;
    z-index: 10000 !important;
}

/* Lock entire app scroll — only chat content scrolls */
html {
    overflow: hidden !important;
    height: 100% !important;
}
body {
    overflow: hidden !important;
    height: 100% !important;
    margin: 0 !important;
}
/* Streamlit app container: no scroll anywhere except chat block */
div[data-testid="stAppViewContainer"],
div[data-testid="stAppViewContainer"] > div,
div[data-testid="stScrollableContainer"],
div[data-testid="stVerticalBlockBoundary"] {
    overflow: hidden !important;
    height: 100% !important;
    max-height: 100vh !important;
}
/* Force no scroll on main content wrapper */
section.main {
    overflow: hidden !important;
}

section[data-testid="stSidebar"] {
    background-color: var(--bg-card);
    border-right: 1px solid var(--border);
    padding-top: 1rem;
    transform: none !important;
    margin-left: 0 !important;
}

section[data-testid="stSidebar"] .block-container {
    padding-top: 1rem;
}

/* ChatGPT-style: full height, chat scrolls, input fixed at bottom */
section.main {
    display: flex !important;
    flex-direction: column !important;
    height: 100vh !important;
    max-height: 100vh !important;
    overflow: hidden !important;
}

.main .block-container {
    flex: 1 1 0 !important;
    display: flex !important;
    flex-direction: column !important;
    min-height: 0 !important;
    max-width: 900px;
    width: 100%;
    padding-top: 1rem;
    padding-bottom: 0;
    overflow: hidden !important;
}

/* Wrapper between block-container and vertical blocks (Streamlit structure) */
.main .block-container > div {
    flex: 1 1 0 !important;
    display: flex !important;
    flex-direction: column !important;
    min-height: 0 !important;
    overflow: hidden !important;
}

/* First vertical block = chat or welcome+suggestions — only this scrolls */
.main .block-container div[data-testid="stVerticalBlock"]:first-of-type {
    flex: 1 1 0 !important;
    min-height: 0 !important;
    overflow-y: auto !important;
    overflow-x: hidden !important;
    -webkit-overflow-scrolling: touch;
}

/* Input row (all other vertical blocks): fixed at bottom */
.main .block-container div[data-testid="stVerticalBlock"]:not(:first-of-type) {
    flex: 0 0 auto !important;
    flex-shrink: 0 !important;
}

.stChatMessage {
    background-color: transparent !important;
    border: none !important;
    padding: 0.75rem 0 !important;
}

.stChatInput > div {
    border-color: var(--border) !important;
    background-color: var(--bg-card) !important;
    border-radius: 12px !important;
}

.stButton > button {
    border-radius: 8px !important;
    font-weight: 500 !important;
    transition: all 0.2s ease !important;
}

.new-chat-btn > button {
    background: linear-gradient(135deg, var(--primary), var(--primary-light)) !important;
    color: white !important;
    border: none !important;
    width: 100% !important;
    padding: 0.6rem 1rem !important;
    font-size: 0.9rem !important;
}

.new-chat-btn > button:hover {
    transform: translateY(-1px) !important;
    box-shadow: 0 4px 12px rgba(108, 99, 255, 0.4) !important;
}

.welcome-container {
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    padding: 4rem 2rem;
    text-align: center;
}

.welcome-logo { font-size: 3.5rem; margin-bottom: 0.5rem; }

.welcome-title {
    font-size: 2rem;
    font-weight: 700;
    color: var(--text-primary);
    margin-bottom: 0.25rem;
}

.welcome-subtitle {
    font-size: 1rem;
    color: var(--text-secondary);
    margin-bottom: 2.5rem;
    max-width: 520px;
}

.suggestion-grid {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 12px;
    max-width: 580px;
    width: 100%;
}

.suggestion-card {
    background-color: var(--bg-card);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 1rem;
    text-align: left;
    transition: all 0.2s ease;
    cursor: pointer;
}

.suggestion-card:hover {
    border-color: var(--primary);
    background-color: var(--bg-hover);
    transform: translateY(-2px);
}

.suggestion-icon { font-size: 1.2rem; margin-bottom: 0.4rem; }

.suggestion-text {
    font-size: 0.82rem;
    color: var(--text-secondary);
    line-height: 1.4;
}

.streamlit-expanderHeader {
    font-size: 0.85rem !important;
    color: var(--text-secondary) !important;
}

.stFileUploader > div {
    border: 2px dashed var(--border) !important;
    border-radius: 10px !important;
    background-color: var(--bg-dark) !important;
}

::-webkit-scrollbar { width: 6px; }
::-webkit-scrollbar-track { background: transparent; }
::-webkit-scrollbar-thumb { background: var(--border); border-radius: 3px; }

hr { border-color: var(--border) !important; margin: 0.75rem 0 !important; }

</style>
""", unsafe_allow_html=True)


# ── Session State Init ──────────────────────────────────────────────────────────

if "access_token" not in st.session_state:
    st.session_state.access_token = None
if "company_ids" not in st.session_state:
    st.session_state.company_ids = []
if "active_company_id" not in st.session_state:
    st.session_state.active_company_id = None

if "upload_status" not in st.session_state:
    st.session_state.upload_status = None


def api_headers():
    tok = st.session_state.get("access_token")
    if not tok:
        return {}
    return {"Authorization": f"Bearer {tok}"}


# ── Auth gate (all API routes require JWT) ────────────────────────────────────

if not st.session_state.access_token:
    st.markdown("### Sign in to FinBot")
    st.caption("Default seed: `aravind@finbot.com` / `aravind1234` (override with `DEMO_SEED_*` in `.env`). Or register a new account.")
    c1, c2 = st.columns(2)
    with c1:
        email = st.text_input("Email", key="login_email")
    with c2:
        password = st.text_input("Password", type="password", key="login_pw")
    b1, b2 = st.columns(2)
    with b1:
        if st.button("Log in", type="primary", width="stretch"):
            try:
                lr = requests.post(
                    f"{API_URL}/api/auth/login",
                    json={"email": email.strip(), "password": password},
                    timeout=30,
                )
                if lr.status_code == 200:
                    data = lr.json()
                    st.session_state.access_token = data["access_token"]
                    mr = requests.get(f"{API_URL}/api/auth/me", headers=api_headers(), timeout=15)
                    if mr.status_code == 200:
                        cids = mr.json().get("company_ids", [])
                        st.session_state.company_ids = cids
                        st.session_state.active_company_id = cids[0] if cids else None
                    st.session_state.chats_hydrated = False
                    st.rerun()
                else:
                    st.error(lr.json().get("detail", "Login failed"))
            except requests.RequestException as e:
                st.error(f"Cannot reach API: {e}")
    with b2:
        if st.button("Register (new org)", width="stretch"):
            try:
                rr = requests.post(
                    f"{API_URL}/api/auth/register",
                    json={
                        "email": email.strip(),
                        "password": password,
                        "full_name": email.split("@")[0] if "@" in email else "User",
                    },
                    timeout=30,
                )
                if rr.status_code == 200:
                    data = rr.json()
                    st.session_state.access_token = data["access_token"]
                    mr = requests.get(f"{API_URL}/api/auth/me", headers=api_headers(), timeout=15)
                    if mr.status_code == 200:
                        cids = mr.json().get("company_ids", [])
                        st.session_state.company_ids = cids
                        st.session_state.active_company_id = cids[0] if cids else None
                    st.session_state.chats_hydrated = False
                    st.rerun()
                else:
                    st.error(rr.json().get("detail", "Registration failed"))
            except requests.RequestException as e:
                st.error(f"Cannot reach API: {e}")
    st.stop()


def _parse_ts(ts: Optional[str]):
    if not ts:
        return datetime.now()
    try:
        if ts.endswith("Z"):
            ts = ts[:-1] + "+00:00"
        return datetime.fromisoformat(ts)
    except Exception:
        return datetime.now()


def _hydrate_chats_from_api():
    """Load persisted chats from Postgres (survives refresh / new device)."""
    if st.session_state.get("chats_hydrated"):
        return
    st.session_state.chats_hydrated = True
    if "chats" not in st.session_state:
        st.session_state.chats = {}

    try:
        r = requests.get(f"{API_URL}/api/chats/bootstrap", headers=api_headers(), timeout=20)
        if r.status_code != 200:
            return
        data = r.json()
        if not data:
            _create_local_chat(register_api=True)
            return
        st.session_state.chats = {}
        for s in data:
            sid = s["session_id"]
            msgs = []
            for m in s.get("messages", []):
                entry = {
                    "role": m["role"],
                    "content": m["content"],
                }
                if m.get("citations"):
                    entry["citations"] = m["citations"]
                if m.get("chart_data"):
                    entry["chart_data"] = m["chart_data"]
                msgs.append(entry)
            st.session_state.chats[sid] = {
                "title": s.get("title", "Chat"),
                "messages": msgs,
                "created_at": _parse_ts(s.get("created_at")),
            }
        st.session_state.active_chat = data[0]["session_id"]
    except Exception:
        if not st.session_state.chats:
            _create_local_chat(register_api=False)


def _create_local_chat(register_api: bool = True):
    chat_id = str(uuid.uuid4())
    st.session_state.chats[chat_id] = {
        "title": "New Chat",
        "messages": [],
        "created_at": datetime.now(),
    }
    st.session_state.active_chat = chat_id
    if register_api:
        try:
            _body = {"session_id": chat_id, "title": "New Chat"}
            _ac = st.session_state.get("active_company_id")
            if _ac is not None:
                _body["company_id"] = _ac
            requests.post(
                f"{API_URL}/api/chats",
                json=_body,
                headers=api_headers(),
                timeout=10,
            )
        except Exception:
            pass


if "chats_hydrated" not in st.session_state:
    st.session_state.chats_hydrated = False

_hydrate_chats_from_api()

if "chats" not in st.session_state or not st.session_state.chats:
    st.session_state.chats = {}
    _create_local_chat(register_api=True)

if "active_chat" not in st.session_state or st.session_state.active_chat not in st.session_state.chats:
    st.session_state.active_chat = next(iter(st.session_state.chats.keys()))


def get_active_chat():
    return st.session_state.chats.get(st.session_state.active_chat, {})


def get_active_messages():
    return get_active_chat().get("messages", [])


def create_new_chat():
    chat_id = str(uuid.uuid4())
    st.session_state.chats[chat_id] = {
        "title": "New Chat",
        "messages": [],
        "created_at": datetime.now(),
    }
    st.session_state.active_chat = chat_id
    try:
        _body = {"session_id": chat_id, "title": "New Chat"}
        _ac = st.session_state.get("active_company_id")
        if _ac is not None:
            _body["company_id"] = _ac
        requests.post(
            f"{API_URL}/api/chats",
            json=_body,
            headers=api_headers(),
            timeout=10,
        )
    except Exception:
        pass


def sync_pending_documents(max_documents: int = 200) -> None:
    """Run manual document embedding for current user/company scope."""
    try:
        response = requests.post(
            f"{API_URL}/api/sync-documents",
            params={"max_documents": max_documents},
            headers=api_headers(),
            timeout=300,
        )
        if response.status_code == 200:
            data = response.json()
            embedded = int(data.get("embedded", 0))
            skipped = int(data.get("skipped", 0))
            failed = int(data.get("failed", 0))
            summary = f"Sync complete. Embedded={embedded}, Skipped={skipped}, Failed={failed}."
            if failed > 0:
                st.warning(summary)
                errors = data.get("errors") or []
                if errors:
                    shown = errors[:5]
                    lines = []
                    for err in shown:
                        did = err.get("doc_db_id", "?")
                        msg = str(err.get("error", "unknown error"))
                        lines.append(f"- doc {did}: {msg}")
                    st.error("Some documents failed:\n" + "\n".join(lines))
                    if len(errors) > len(shown):
                        st.caption(f"...and {len(errors) - len(shown)} more errors.")
            else:
                st.success(summary)
        else:
            detail = response.json().get("detail", "Unknown error")
            st.error(f"Sync failed: {detail}")
    except requests.ConnectionError:
        st.error("Cannot connect to backend. Is it running?")
    except requests.Timeout:
        st.error("Sync timed out. Try lower max_documents or retry.")
    except Exception as exc:
        st.error(f"Sync failed: {exc}")


def generate_chat_title(first_message: str) -> str:
    return first_message[:40] + ("..." if len(first_message) > 40 else "")


def delete_chat(chat_id: str):
    if chat_id in st.session_state.chats:
        try:
            requests.delete(f"{API_URL}/api/chats/{chat_id}", headers=api_headers(), timeout=10)
        except Exception:
            pass
        del st.session_state.chats[chat_id]
        if st.session_state.active_chat == chat_id:
            if st.session_state.chats:
                st.session_state.active_chat = list(st.session_state.chats.keys())[0]
            else:
                create_new_chat()


# ── Chart renderer ──────────────────────────────────────────────────────────────

def render_chart(chart_spec: dict, *, key: str):
    """Render a Plotly chart from the spec returned by the SQL node.

    `key` must be unique per chart on the page (Streamlit requires this when multiple
    plotly_chart elements exist, e.g. in chat history).
    """
    if not chart_spec:
        return

    chart_type = chart_spec.get("type")
    title = chart_spec.get("title", "")

    if chart_type == "bar":
        fig = go.Figure(
            go.Bar(
                x=chart_spec.get("x", []),
                y=chart_spec.get("y", []),
                marker_color=chart_spec.get("color", "#6C63FF"),
            )
        )
        fig.update_layout(
            title=title,
            xaxis_title=chart_spec.get("x_label", ""),
            yaxis_title=chart_spec.get("y_label", ""),
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(26,29,39,0.8)",
            font=dict(color="#EAEAEA"),
            title_font=dict(size=15, color="#EAEAEA"),
            height=380,
            margin=dict(l=40, r=20, t=50, b=40),
        )
        fig.update_xaxes(showgrid=False, tickfont=dict(color="#9CA3AF"))
        fig.update_yaxes(gridcolor="#2D3142", tickfont=dict(color="#9CA3AF"))
        st.plotly_chart(fig, width="stretch", key=key)

    elif chart_type == "pie":
        fig = go.Figure(
            go.Pie(
                labels=chart_spec.get("labels", []),
                values=chart_spec.get("values", []),
                hole=0.4,
                textinfo="label+percent",
                textfont=dict(color="#EAEAEA"),
            )
        )
        fig.update_layout(
            title=title,
            paper_bgcolor="rgba(0,0,0,0)",
            font=dict(color="#EAEAEA"),
            title_font=dict(size=15, color="#EAEAEA"),
            height=380,
            margin=dict(l=20, r=20, t=50, b=20),
            legend=dict(font=dict(color="#9CA3AF")),
        )
        st.plotly_chart(fig, width="stretch", key=key)


# ── Sidebar: Chat History ───────────────────────────────────────────────────────

with st.sidebar:
    st.markdown("""
        <div style="display: flex; align-items: center; gap: 10px; padding: 0.25rem 0;">
            <span style="font-size: 1.6rem;">💬</span>
            <span style="font-size: 1.3rem; font-weight: 700; color: #EAEAEA;">FinBot AI</span>
        </div>
        """, unsafe_allow_html=True)

    if st.button("Log out", key="logout_sidebar", help="Clear session token"):
        st.session_state.access_token = None
        st.session_state.company_ids = []
        st.session_state.active_company_id = None
        st.session_state.chats_hydrated = False
        st.session_state.chats = {}
        st.session_state.active_chat = None
        st.rerun()

    _cids = st.session_state.get("company_ids") or []
    if len(_cids) > 1:
        def _fmt_org(cid):
            return f"Company #{cid}"

        _cur = st.session_state.active_company_id
        if _cur not in _cids:
            _cur = _cids[0]
            st.session_state.active_company_id = _cur
        _idx = _cids.index(_cur)
        st.session_state.active_company_id = st.selectbox(
            "Active organization",
            options=_cids,
            index=_idx,
            format_func=_fmt_org,
        )
    elif len(_cids) == 1:
        st.session_state.active_company_id = _cids[0]

    st.markdown('<div class="new-chat-btn">', unsafe_allow_html=True)
    if st.button("✦  New Chat", width="stretch"):
        create_new_chat()
        st.rerun()
    st.markdown("</div>", unsafe_allow_html=True)

    sync_limit = st.number_input(
        "Sync docs batch size",
        min_value=1,
        max_value=2000,
        value=200,
        step=50,
        help="Embeds pending documents now using manual sync.",
    )
    if st.button("🔄 Sync Documents", width="stretch"):
        with st.spinner("Embedding pending documents..."):
            sync_pending_documents(max_documents=int(sync_limit))

    st.divider()

    st.markdown(
        '<p style="font-size: 0.75rem; color: #9CA3AF; text-transform: uppercase; '
        'letter-spacing: 0.05em; margin-bottom: 0.5rem; padding-left: 0.25rem;">'
        "Chat History</p>",
        unsafe_allow_html=True,
    )

    past_chats = sorted(
        list(st.session_state.chats.items()),
        key=lambda x: x[1]["created_at"],
        reverse=True,
    )

    if past_chats:
        for chat_id, chat_data in past_chats:
            is_active = chat_id == st.session_state.active_chat
            title = chat_data["title"]
            col1, col2 = st.columns([5, 1])
            with col1:
                if st.button(
                    f"{'💬' if is_active else '○'}  {title}",
                    key=f"chat_{chat_id}",
                    width="stretch",
                ):
                    st.session_state.active_chat = chat_id
                    st.rerun()
            with col2:
                if st.button("🗑", key=f"del_{chat_id}", help="Delete chat"):
                    delete_chat(chat_id)
                    st.rerun()
    else:
        st.caption("No conversations yet")

    st.divider()

    st.markdown(
        '<p style="font-size: 0.72rem; color: #6B7280; text-align: center; padding: 0.5rem;">'
        "FinBot AI · Powered by LangGraph</p>",
        unsafe_allow_html=True,
    )


# ── Main Chat Area (above input), scrollable ────────────────────────────────────

messages = get_active_messages()

# Chat content in a scrollable container: messages above, input fixed at bottom
chat_container = st.container()
with chat_container:
    if not messages:
        st.markdown("""
        <div class="welcome-container">
            <div class="welcome-logo">💬</div>
            <div class="welcome-title">FinBot AI</div>
            <div class="welcome-subtitle">
                Your intelligent financial assistant. Ask about your business finances,
                request charts, upload documents, or run financial calculations.
            </div>
            <div class="suggestion-grid">
                <div class="suggestion-card">
                    <div class="suggestion-icon">📊</div>
                    <div class="suggestion-text">"Show me monthly expenses as a chart"</div>
                </div>
                <div class="suggestion-card">
                    <div class="suggestion-icon">💰</div>
                    <div class="suggestion-text">"What is our net profit vs expenses?"</div>
                </div>
                <div class="suggestion-card">
                    <div class="suggestion-icon">🧾</div>
                    <div class="suggestion-text">"Show invoice status breakdown"</div>
                </div>
                <div class="suggestion-card">
                    <div class="suggestion-icon">📈</div>
                    <div class="suggestion-text">"Expense breakdown by category"</div>
                </div>
            </div>
        </div>
        """, unsafe_allow_html=True)
    else:
        active_id = st.session_state.active_chat
        for i, msg in enumerate(messages):
            with st.chat_message(msg["role"], avatar="💬" if msg["role"] == "assistant" else "👤"):
                st.markdown(msg["content"])
                chart = msg.get("chart_data")
                if chart:
                    render_chart(chart, key=f"plotly_{active_id}_{i}")
                if msg.get("citations"):
                    with st.expander("📎 Sources"):
                        for cite in msg["citations"]:
                            fname = cite.get("filename", cite.get("source", "Unknown"))
                            score = cite.get("score")
                            if score is not None and isinstance(score, (int, float)):
                                st.markdown(f"• **{fname}** — relevance: `{score:.2f}`")
                            else:
                                st.markdown(f"• **{fname}**")


# ── Upload Status Toast ─────────────────────────────────────────────────────────

if st.session_state.upload_status:
    status = st.session_state.upload_status
    if status["type"] == "success":
        st.toast(status["message"], icon="✅")
    else:
        st.toast(status["message"], icon="❌")
    st.session_state.upload_status = None


# ── Chat Input with Upload ──────────────────────────────────────────────────────

input_cols = st.columns([1, 14])

with input_cols[0]:
    with st.popover("➕", help="Upload a document"):
        st.markdown("**Upload Financial Document**")
        st.caption("Invoices, P&L, Balance Sheets, Expenses")
        uploaded_file = st.file_uploader(
            "Choose file",
            type=["pdf", "txt", "md"],
            label_visibility="collapsed",
        )
        if uploaded_file:
            if st.button("Upload & Process", type="primary", width="stretch"):
                with st.spinner("Uploading to Cloudinary..."):
                    try:
                        files = {"file": (uploaded_file.name, uploaded_file.getvalue(), uploaded_file.type or "application/octet-stream")}
                        _ac = st.session_state.get("active_company_id")
                        _cids = st.session_state.get("company_ids") or []
                        _target = _ac if _ac is not None else (_cids[0] if _cids else 1)
                        form_data = {"company_id": str(_target)}
                        response = requests.post(
                            f"{API_URL}/api/upload",
                            files=files,
                            data=form_data,
                            headers=api_headers(),
                        )
                        if response.status_code == 200:
                            resp_data = response.json()
                            st.session_state.upload_status = {
                                "type": "success",
                                "message": f"{uploaded_file.name} uploaded to Cloudinary. Embedding is pending — click Sync Documents to index it.",
                            }
                        else:
                            st.session_state.upload_status = {
                                "type": "error",
                                "message": f"Error: {response.json().get('detail', 'Unknown error')}",
                            }
                    except requests.ConnectionError:
                        st.session_state.upload_status = {
                            "type": "error",
                            "message": "Cannot connect to backend. Is it running?",
                        }
                    st.rerun()

with input_cols[1]:
    if prompt := st.chat_input("Ask FinBot anything — try 'Show monthly expenses chart'"):
        active_id = st.session_state.active_chat
        chat_data = st.session_state.chats[active_id]
        msg_list = chat_data["messages"]

        # Append user message and persist immediately
        msg_list.append({"role": "user", "content": prompt})
        if len(msg_list) == 1:
            chat_data["title"] = generate_chat_title(prompt)
            try:
                requests.patch(
                    f"{API_URL}/api/chats/{active_id}",
                    json={"title": chat_data["title"]},
                    headers=api_headers(),
                    timeout=8,
                )
            except Exception:
                pass
        st.session_state.chats[active_id] = chat_data

        with st.chat_message("user", avatar="👤"):
            st.markdown(prompt)

        with st.chat_message("assistant", avatar="💬"):
            with st.spinner("Thinking..."):
                try:
                    _qbody = {"question": prompt, "session_id": active_id}
                    _ac = st.session_state.get("active_company_id")
                    if _ac is not None:
                        _qbody["company_id"] = _ac
                    response = requests.post(
                        f"{API_URL}/api/query",
                        json=_qbody,
                        headers=api_headers(),
                        timeout=120,
                    )
                    if response.status_code == 200:
                        data = response.json()
                        answer = data["answer"]
                        citations = data.get("citations", [])
                        chart_data = data.get("chart_data")

                        st.markdown(answer)

                        if chart_data:
                            render_chart(
                                chart_data,
                                key=f"plotly_{active_id}_pending_{len(msg_list)}",
                            )

                        if citations:
                            with st.expander("📎 Sources"):
                                for cite in citations:
                                    fname = cite.get("filename", cite.get("source", "Unknown"))
                                    score = cite.get("score")
                                    if score is not None and isinstance(score, (int, float)):
                                        st.markdown(f"• **{fname}** — relevance: `{score:.2f}`")
                                    else:
                                        st.markdown(f"• **{fname}**")

                        # Append assistant message and persist to session state
                        msg_list.append({
                            "role": "assistant",
                            "content": answer,
                            "citations": citations,
                            "chart_data": chart_data,
                        })
                        st.session_state.chats[active_id]["messages"] = msg_list
                    else:
                        error = response.json().get("detail", "Unknown error")
                        st.error(f"Error: {error}")
                        # Remove the user message so we don't have a dangling user msg
                        msg_list.pop()
                        st.session_state.chats[active_id]["messages"] = msg_list
                except requests.ConnectionError:
                    st.error("Cannot connect to backend. Make sure the API is running.")
                    msg_list.pop()
                    st.session_state.chats[active_id]["messages"] = msg_list
                except requests.Timeout:
                    st.error("Request timed out. Try a simpler question.")
                    msg_list.pop()
                    st.session_state.chats[active_id]["messages"] = msg_list

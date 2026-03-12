import os
import uuid

import requests
import streamlit as st

API_URL = os.getenv("API_URL", "http://localhost:8000")

st.set_page_config(
    page_title="Agentic RAG System",
    page_icon="\U0001f50d",
    layout="wide",
)

st.title("\U0001f50d Agentic RAG System")
st.caption("Intelligent document search powered by LangGraph agents")

if "session_id" not in st.session_state:
    st.session_state.session_id = str(uuid.uuid4())
if "messages" not in st.session_state:
    st.session_state.messages = []

with st.sidebar:
    st.header("\U0001f4c4 Document Upload")
    uploaded_file = st.file_uploader(
        "Upload a document",
        type=["pdf", "txt", "md"],
        help="Supported formats: PDF, TXT, Markdown",
    )

    if uploaded_file:
        if st.button("Process Document", type="primary"):
            with st.spinner("Processing..."):
                try:
                    files = {"file": (uploaded_file.name, uploaded_file.getvalue())}
                    response = requests.post(f"{API_URL}/api/upload", files=files)
                    if response.status_code == 200:
                        data = response.json()
                        st.success(
                            f"Processed: {data.get('chunks', 'N/A')} chunks, "
                            f"{data.get('vectors_stored', 'N/A')} vectors stored"
                        )
                    else:
                        st.error(
                            f"Error: {response.json().get('detail', 'Unknown error')}"
                        )
                except requests.ConnectionError:
                    st.error("Cannot connect to backend. Is it running?")

    st.divider()

    if st.button("Clear Chat History"):
        st.session_state.messages = []
        st.rerun()

    st.divider()
    st.caption(f"Session: {st.session_state.session_id[:8]}...")

for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        if msg.get("citations"):
            with st.expander("\U0001f4da Sources"):
                for cite in msg["citations"]:
                    score = cite.get("score", 0)
                    fname = cite.get("filename", "Unknown")
                    st.markdown(f"- **{fname}** (relevance: {score:.2f})")

if prompt := st.chat_input("Ask a question about your documents..."):
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        with st.spinner("Thinking..."):
            try:
                response = requests.post(
                    f"{API_URL}/api/query",
                    json={
                        "question": prompt,
                        "session_id": st.session_state.session_id,
                    },
                    timeout=120,
                )
                if response.status_code == 200:
                    data = response.json()
                    answer = data["answer"]
                    citations = data.get("citations", [])

                    st.markdown(answer)

                    if data.get("cached"):
                        st.caption("\u26a1 Served from cache")

                    if citations:
                        with st.expander("\U0001f4da Sources"):
                            for cite in citations:
                                score = cite.get("score", 0)
                                fname = cite.get("filename", "Unknown")
                                st.markdown(f"- **{fname}** (relevance: {score:.2f})")

                    st.session_state.messages.append(
                        {
                            "role": "assistant",
                            "content": answer,
                            "citations": citations,
                        }
                    )
                else:
                    error = response.json().get("detail", "Unknown error")
                    st.error(f"Error: {error}")
            except requests.ConnectionError:
                st.error(
                    "Cannot connect to backend. Make sure the API is running at "
                    + API_URL
                )
            except requests.Timeout:
                st.error("Request timed out. The query may be too complex.")

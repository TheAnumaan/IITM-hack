"""
Streamlit UI for the Agentic AI Copilot

Displays:
- Current belief state
- Document monitoring
- Query interface
- Reasoning traces
- Change history
"""

import streamlit as st
import requests
import json
from datetime import datetime
from typing import Dict, Any

# Configuration
API_URL = "http://localhost:5000"

st.set_page_config(
    page_title="Agentic AI Copilot",
    page_icon="🧠",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Custom CSS
st.markdown("""
<style>
    .belief-card {
        border-left: 4px solid #1f77b4;
        padding: 12px;
        margin: 8px 0;
        background-color: #f0f2f6;
        border-radius: 4px;
    }
    .change-card {
        border-left: 4px solid #ff7f0e;
        padding: 12px;
        margin: 8px 0;
        background-color: #fff8e1;
        border-radius: 4px;
    }
    .event-added {
        color: #2ca02c;
        font-weight: bold;
    }
    .event-modified {
        color: #ff7f0e;
        font-weight: bold;
    }
    .event-deleted {
        color: #d62728;
        font-weight: bold;
    }
</style>
""", unsafe_allow_html=True)


@st.cache_data(ttl=60)
def get_system_state() -> Dict[str, Any]:
    """Fetch current system state."""
    try:
        response = requests.get(f"{API_URL}/state")
        if response.status_code == 200:
            return response.json()
    except Exception as e:
        st.error(f"Failed to fetch state: {e}")
    return {}


@st.cache_data(ttl=30)
def get_beliefs() -> Dict[str, Any]:
    """Fetch beliefs."""
    try:
        response = requests.get(f"{API_URL}/beliefs")
        if response.status_code == 200:
            return response.json()
    except Exception as e:
        st.error(f"Failed to fetch beliefs: {e}")
    return {}


@st.cache_data(ttl=30)
def get_documents() -> Dict[str, Any]:
    """Fetch documents."""
    try:
        response = requests.get(f"{API_URL}/documents")
        if response.status_code == 200:
            return response.json()
    except Exception as e:
        st.error(f"Failed to fetch documents: {e}")
    return {}


@st.cache_data(ttl=30)
def get_changes() -> Dict[str, Any]:
    """Fetch recent changes."""
    try:
        response = requests.get(f"{API_URL}/changes/history?limit=5")
        if response.status_code == 200:
            return response.json()
    except Exception as e:
        st.error(f"Failed to fetch changes: {e}")
    return {}


def main():
    st.title("🧠 Event-Driven Agentic AI Copilot")
    st.markdown("**Live data reasoning with continuous belief updates**")
    
    # Sidebar: Navigation
    with st.sidebar:
        st.header("Navigation")
        page = st.radio(
            "Select page:",
            ["Dashboard", "Query", "Upload Document", "Reasoning Traces", "System Info"],
            label_visibility="collapsed"
        )
    
    if page == "Dashboard":
        show_dashboard()
    elif page == "Query":
        show_query_page()
    elif page == "Upload Document":
        show_upload_page()
    elif page == "Reasoning Traces":
        show_traces_page()
    elif page == "System Info":
        show_system_info()


def show_dashboard():
    """Main dashboard view."""
    st.header("System Dashboard")
    
    # Metrics
    col1, col2, col3, col4 = st.columns(4)
    
    state = get_system_state()
    
    with col1:
        st.metric(
            "Total Beliefs",
            state.get('total_beliefs', 0),
            delta=f"+{state.get('active_beliefs', 0)} active",
        )
    
    with col2:
        st.metric(
            "Tracked Documents",
            state.get('tracked_documents', 0),
        )
    
    with col3:
        st.metric(
            "Events Processed",
            state.get('events_processed', 0),
        )
    
    with col4:
        last_update = state.get('last_update', 'Never')
        st.metric(
            "Last Update",
            last_update[:10] if isinstance(last_update, str) else "--",
        )
    
    # Two column layout
    col_left, col_right = st.columns(2)
    
    # Left: Documents
    with col_left:
        st.subheader("📄 Tracked Documents")
        
        docs = get_documents()
        if docs and docs.get('documents'):
            for doc in docs['documents'][:5]:
                event_class = f"event-{doc.get('last_event', 'added').lower()}"
                st.markdown(
                    f"<div class='belief-card'>"
                    f"<span class='{event_class}'>{doc['last_event'].upper()}</span> "
                    f"<b>{doc['name']}</b><br/>"
                    f"<small>{doc['last_update']}</small>"
                    f"</div>",
                    unsafe_allow_html=True
                )
        else:
            st.info("No documents tracked yet")
    
    # Right: Recent Changes
    with col_right:
        st.subheader("⚡ Recent Belief Changes")
        
        changes = get_changes()
        if changes and changes.get('recent_changes'):
            for change in changes['recent_changes'][:3]:
                st.markdown(
                    f"<div class='change-card'>"
                    f"<b>{change['timestamp'][:19]}</b><br/>"
                    f"{change.get('explanation', 'Belief state updated')}"
                    f"</div>",
                    unsafe_allow_html=True
                )
        else:
            st.info("No changes yet")
    
    # Bottom: Beliefs
    st.subheader("💡 Sample Beliefs")
    
    beliefs = get_beliefs()
    if beliefs and beliefs.get('beliefs'):
        for belief in beliefs['beliefs'][:5]:
            col_text, col_conf = st.columns([4, 1])
            
            with col_text:
                st.markdown(
                    f"<div class='belief-card'>"
                    f"<b>{belief['statement'][:60]}...</b><br/>"
                    f"<small>ID: {belief['belief_id']}</small>"
                    f"</div>",
                    unsafe_allow_html=True
                )
            
            with col_conf:
                st.metric("Confidence", belief['confidence'])
    else:
        st.info("No beliefs in system yet. Add documents to extract beliefs.")


def show_query_page():
    """Query interface."""
    st.header("Query the Belief System")
    st.markdown("Ask questions about your documents. The system will reason across beliefs and explain what changed.")
    
    query = st.text_area(
        "Your question:",
        placeholder="What insights can you draw from the documents?",
        height=100,
    )
    
    show_trace = st.checkbox("Show reasoning trace", value=False)
    
    if st.button("🔍 Ask Agent", use_container_width=True):
        if not query:
            st.error("Please enter a query")
            return
        
        with st.spinner("Reasoning..."):
            try:
                response = requests.post(
                    f"{API_URL}/query",
                    json={
                        "query": query,
                        "show_trace": show_trace,
                    }
                )
                
                if response.status_code == 200:
                    result = response.json()
                    
                    # Display answer
                    st.success("✅ Answer Generated")
                    
                    col1, col2 = st.columns(2)
                    with col1:
                        st.metric("Confidence", result.get('confidence', '--'))
                    with col2:
                        st.metric("Sources", result.get('source_beliefs_count', 0))
                    
                    st.markdown("### Answer")
                    st.write(result.get('answer', 'No answer generated'))
                    
                    # Display actions
                    if result.get('actions'):
                        st.markdown("### Recommended Actions")
                        for action in result['actions']:
                            action_type = action.get('type', 'unknown')
                            if action_type == 'answer':
                                st.info(f"**Answer**: {action.get('content')}")
                            elif action_type == 'warning':
                                st.warning(f"**Warning**: {action.get('content')}")
                            elif action_type == 'suggest_followup':
                                st.markdown("**Follow-up questions:**")
                                for q in action.get('queries', []):
                                    st.markdown(f"- {q}")
                    
                    # Display trace if requested
                    if show_trace and result.get('trace'):
                        st.markdown("### Reasoning Trace")
                        trace = result['trace']
                        
                        with st.expander("Planning Stage"):
                            st.json(trace.get('stages', {}).get('planning', {}))
                        
                        with st.expander("Belief Resolution"):
                            st.write(f"Retrieved {trace.get('stages', {}).get('belief_resolution', 0)} beliefs")
                        
                        with st.expander("Reasoning"):
                            st.json(trace.get('stages', {}).get('reasoning', {}))
                        
                        with st.expander("Validation"):
                            st.json(trace.get('stages', {}).get('validation', {}))
                
                else:
                    st.error(f"Error: {response.text}")
            
            except Exception as e:
                st.error(f"Request failed: {e}")
    
    # Demo section
    st.markdown("---")
    st.subheader("💬 Try These Questions")
    
    demo_queries = [
        "What are the main topics in the documents?",
        "What patterns do you see?",
        "What contradictions exist in the knowledge?",
        "What should we do next?",
    ]
    
    for demo_query in demo_queries:
        if st.button(f"'{demo_query}'"):
            st.session_state.query = demo_query
            st.rerun()


def show_upload_page():
    """Document upload interface."""
    st.header("Add Documents to System")
    st.markdown("Upload documents to the system. Changes will be detected immediately and beliefs updated.")
    
    # Method 1: File upload
    st.subheader("Method 1: Upload Files")
    uploaded_file = st.file_uploader("Choose a document", type=['txt', 'md', 'pdf'])
    
    if uploaded_file and st.button("📤 Upload File"):
        files = {'file': uploaded_file.getvalue()}
        
        with st.spinner("Uploading..."):
            try:
                response = requests.post(
                    f"{API_URL}/documents/upload",
                    files={'file': (uploaded_file.name, uploaded_file.getvalue())},
                )
                
                if response.status_code == 200:
                    result = response.json()
                    st.success(f"✅ File uploaded: {result.get('filename')}")
                    
                    if result.get('events_triggered'):
                        st.info(f"🔄 Triggered {result['events_triggered']} belief update(s)")
                        st.json(result.get('update_summary', {}))
                else:
                    st.error(f"Error: {response.text}")
            
            except Exception as e:
                st.error(f"Upload failed: {e}")
    
    # Method 2: Text input
    st.markdown("---")
    st.subheader("Method 2: Add Text Document")
    
    col1, col2 = st.columns(2)
    
    with col1:
        filename = st.text_input("Filename", value="document.txt")
    
    with col2:
        action = st.radio("Action", ["Add New", "Modify Existing"], horizontal=True)
    
    content = st.text_area(
        "Document content:",
        placeholder="Enter your document content here...",
        height=200,
    )
    
    if st.button("💾 Save Document"):
        if not filename or not content:
            st.error("Filename and content are required")
            return
        
        with st.spinner("Processing..."):
            try:
                if action == "Add New":
                    response = requests.post(
                        f"{API_URL}/demo/add-document",
                        json={"filename": filename, "content": content}
                    )
                else:
                    response = requests.post(
                        f"{API_URL}/demo/modify-document",
                        json={"filename": filename, "content": content}
                    )
                
                if response.status_code == 200:
                    result = response.json()
                    st.success(f"✅ Document saved: {result.get('filename')}")
                    
                    if result.get('events'):
                        st.info(f"🔄 Events triggered: {len(result['events'])}")
                        
                        for event in result['events']:
                            event_type = event['event_type'].upper()
                            st.markdown(f"- **{event_type}**: {event.get('document_name')}")
                    
                    if result.get('state_update'):
                        st.info(result['state_update']['explanation'])
                else:
                    st.error(f"Error: {response.text}")
            
            except Exception as e:
                st.error(f"Failed: {e}")


def show_traces_page():
    """Reasoning traces view."""
    st.header("Reasoning Traces")
    st.markdown("View detailed reasoning logs from recent queries.")
    
    try:
        response = requests.get(f"{API_URL}/traces?limit=10")
        
        if response.status_code == 200:
            data = response.json()
            traces = data.get('recent_traces', [])
            
            if traces:
                st.write(f"Showing {len(traces)} recent trace(s)")
                
                for trace in traces:
                    with st.expander(f"Query: {trace['query'][:50]}... ({trace['timestamp'][:19]})"):
                        col1, col2, col3 = st.columns(3)
                        
                        with col1:
                            st.metric("Confidence", trace.get('confidence'))
                        with col2:
                            st.metric("Source Beliefs", len(trace.get('source_beliefs', [])))
                        with col3:
                            st.metric("Stages", len(trace.get('stages', {})))
                        
                        st.markdown("**Stages Executed:**")
                        stages = trace.get('stages', {})
                        for stage_name, stage_info in stages.items():
                            if isinstance(stage_info, dict):
                                st.write(f"- {stage_name}: {len(stage_info)} details")
                            else:
                                st.write(f"- {stage_name}: {stage_info}")
                        
                        st.json(trace)
            else:
                st.info("No traces yet. Try asking some queries!")
        else:
            st.error(f"Error: {response.text}")
    
    except Exception as e:
        st.error(f"Failed to fetch traces: {e}")


def show_system_info():
    """System information."""
    st.header("System Information")
    
    col1, col2 = st.columns(2)
    
    with col1:
        st.subheader("Status")
        try:
            response = requests.get(f"{API_URL}/health")
            if response.status_code == 200:
                health = response.json()
                st.success("✅ System is healthy")
                st.write(f"**State ID**: {health.get('belief_state_id')}")
        except:
            st.error("❌ System is unreachable")
    
    with col2:
        st.subheader("Architecture")
        st.markdown("""
        **Components:**
        - 🔍 Document Stream Processor (file monitoring)
        - 🛣️ Pathway Streaming Pipeline (event-driven)
        - 🧠 Belief State Manager
        - 🤖 Multi-Stage Agent (Planner → Reasoner → Validator → Action)
        - 🌐 REST API + Streamlit UI
        """)
    
    st.markdown("---")
    st.subheader("Full State Export")
    
    if st.button("📊 Export Full Belief State"):
        try:
            response = requests.get(f"{API_URL}/state/full")
            if response.status_code == 200:
                state = response.json()
                st.json(state)
        except Exception as e:
            st.error(f"Failed to fetch: {e}")


if __name__ == "__main__":
    main()

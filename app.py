"""
Main Application: Event-Driven Agentic AI Copilot

This is the entry point that orchestrates:
1. Live document monitoring (Pathway streaming)
2. Belief state management
3. Agent reasoning pipeline
4. Web API and UI
"""

import os
import json
import asyncio
import uuid
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Any, Optional

# Flask for REST API
from flask import Flask, request, jsonify
from flask_cors import CORS

# Core modules
from belief_state import BeliefState, DocumentEvent, DocumentEventType
from pathway_pipeline import DocumentStreamProcessor, EventStreamConnector, IncrementalIndexManager
from agent import EventDrivenAgent

# Initialize Flask app
app = Flask(__name__)
CORS(app)

# Global state
BELIEF_STATE: Optional[BeliefState] = None
AGENT: Optional[EventDrivenAgent] = None
DOC_PROCESSOR: Optional[DocumentStreamProcessor] = None
EVENT_CONNECTOR: Optional[EventStreamConnector] = None
INDEX_MANAGER: Optional[IncrementalIndexManager] = None

# Configuration
DATA_DIRECTORY = "/tmp/copilot_data"
MONITOR_INTERVAL = 5  # seconds


def initialize_system() -> None:
    """Initialize the entire system."""
    global BELIEF_STATE, AGENT, DOC_PROCESSOR, EVENT_CONNECTOR, INDEX_MANAGER
    
    print("[INIT] Starting Agentic AI Copilot...")
    
    # Create data directory
    os.makedirs(DATA_DIRECTORY, exist_ok=True)
    
    # Initialize belief state
    BELIEF_STATE = BeliefState(
        state_id=f"state_{uuid.uuid4().hex[:8]}",
        timestamp=datetime.now(),
        version=1,
    )
    print(f"[INIT] Belief state created: {BELIEF_STATE.state_id}")
    
    # Initialize document processing pipeline
    DOC_PROCESSOR = DocumentStreamProcessor(
        data_directory=DATA_DIRECTORY,
        monitor_interval=MONITOR_INTERVAL,
    )
    print(f"[INIT] Document processor initialized, monitoring: {DATA_DIRECTORY}")
    
    EVENT_CONNECTOR = EventStreamConnector(DOC_PROCESSOR)
    INDEX_MANAGER = IncrementalIndexManager()
    
    # Initialize agent
    AGENT = EventDrivenAgent(BELIEF_STATE)
    print("[INIT] Agent initialized with all reasoning stages")
    
    print("[INIT] System ready!\n")


async def monitor_documents_background() -> None:
    """
    Background task: continuously monitor documents and process events.
    This is the streaming heart of the system.
    """
    print("[MONITOR] Starting document monitoring loop...")
    
    while True:
        try:
            # Poll for document events
            events = EVENT_CONNECTOR.emit_events()
            
            if events:
                print(f"\n[STREAM] Detected {len(events)} document event(s)")
                
                for event in events:
                    print(f"  - {event.event_type.value.upper()}: {event.document_name}")
                
                # Process events through the agent
                result = AGENT.process_events(events)
                
                print(f"[UPDATE] Belief state updated:")
                print(f"  - Beliefs added: {result['beliefs_added']}")
                print(f"  - Beliefs invalidated: {result['beliefs_invalidated']}")
                print(f"  - Explanation: {result['explanation']}\n")
            
            # Wait before next poll
            await asyncio.sleep(MONITOR_INTERVAL)
        
        except Exception as e:
            print(f"[ERROR] Document monitoring error: {e}")
            await asyncio.sleep(MONITOR_INTERVAL)


# ============================================================================
# REST API ENDPOINTS
# ============================================================================

@app.route('/health', methods=['GET'])
def health_check() -> tuple[Dict[str, Any], int]:
    """Health check endpoint."""
    return jsonify({
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
        "belief_state_id": BELIEF_STATE.state_id if BELIEF_STATE else None,
    }), 200


@app.route('/state', methods=['GET'])
def get_state() -> tuple[Dict[str, Any], int]:
    """Get current belief state."""
    if not AGENT:
        return jsonify({"error": "System not initialized"}), 500
    
    return jsonify(AGENT.get_state_summary()), 200


@app.route('/state/full', methods=['GET'])
def get_full_state() -> tuple[Dict[str, Any], int]:
    """Export full belief state."""
    if not BELIEF_STATE:
        return jsonify({"error": "System not initialized"}), 500
    
    return jsonify(BELIEF_STATE.export_full_state()), 200


@app.route('/query', methods=['POST'])
def process_query() -> tuple[Dict[str, Any], int]:
    """
    Process a query through the agent.
    
    Request body:
    {
        "query": "What do we know about X?",
        "show_trace": true
    }
    """
    if not AGENT:
        return jsonify({"error": "System not initialized"}), 500
    
    data = request.get_json()
    query = data.get('query', '')
    show_trace = data.get('show_trace', False)
    
    if not query:
        return jsonify({"error": "Query is required"}), 400
    
    try:
        print(f"\n[QUERY] Processing: {query}")
        
        # Process through agent
        result = AGENT.process_query(query)
        
        # Get reasoning trace if requested
        if show_trace and AGENT.traces:
            trace = AGENT.traces[-1]
            result['trace'] = trace.to_dict()
        
        print(f"[QUERY] Answer: {result['answer'][:100]}...")
        print(f"[QUERY] Confidence: {result['confidence']}\n")
        
        return jsonify(result), 200
    
    except Exception as e:
        print(f"[ERROR] Query processing error: {e}")
        return jsonify({"error": str(e)}), 500


@app.route('/documents', methods=['GET'])
def list_documents() -> tuple[Dict[str, Any], int]:
    """List all tracked documents."""
    if not BELIEF_STATE:
        return jsonify({"error": "System not initialized"}), 500
    
    documents = [
        {
            "id": doc_id,
            "name": metadata.get("name"),
            "last_event": metadata.get("last_event_type"),
            "last_update": metadata.get("last_update"),
        }
        for doc_id, metadata in BELIEF_STATE.tracked_documents.items()
    ]
    
    return jsonify({
        "total": len(documents),
        "documents": documents,
    }), 200


@app.route('/documents/upload', methods=['POST'])
def upload_document() -> tuple[Dict[str, Any], int]:
    """
    Upload a document to the system.
    This will trigger immediate event detection and belief updates.
    
    Request: multipart/form-data with 'file' field
    """
    if not AGENT:
        return jsonify({"error": "System not initialized"}), 500
    
    if 'file' not in request.files:
        return jsonify({"error": "No file provided"}), 400
    
    file = request.files['file']
    if file.filename == '':
        return jsonify({"error": "No file selected"}), 400
    
    try:
        # Save file to data directory
        file_path = os.path.join(DATA_DIRECTORY, file.filename)
        file.save(file_path)
        
        print(f"\n[UPLOAD] File saved: {file.filename}")
        
        # Trigger event detection
        events = EVENT_CONNECTOR.emit_events()
        
        if events:
            print(f"[UPLOAD] Detected {len(events)} event(s) from new file")
            result = AGENT.process_events(events)
            
            return jsonify({
                "status": "uploaded",
                "filename": file.filename,
                "events_triggered": len(events),
                "update_summary": result,
            }), 200
        else:
            return jsonify({
                "status": "uploaded",
                "filename": file.filename,
                "events_triggered": 0,
            }), 200
    
    except Exception as e:
        print(f"[ERROR] File upload error: {e}")
        return jsonify({"error": str(e)}), 500


@app.route('/documents/<doc_id>', methods=['GET'])
def get_document_info(doc_id: str) -> tuple[Dict[str, Any], int]:
    """Get information about a specific document and its beliefs."""
    if not BELIEF_STATE:
        return jsonify({"error": "System not initialized"}), 500
    
    # Get document metadata
    doc_metadata = BELIEF_STATE.tracked_documents.get(doc_id)
    if not doc_metadata:
        return jsonify({"error": "Document not found"}), 404
    
    # Get beliefs from this document
    beliefs = BELIEF_STATE.get_beliefs_from_document(doc_id)
    
    return jsonify({
        "document_id": doc_id,
        "metadata": doc_metadata,
        "beliefs_count": len(beliefs),
        "beliefs": [b.to_dict() for b in beliefs[:10]],  # Limit to 10
    }), 200


@app.route('/beliefs', methods=['GET'])
def list_beliefs() -> tuple[Dict[str, Any], int]:
    """List all beliefs in the system."""
    if not BELIEF_STATE:
        return jsonify({"error": "System not initialized"}), 500
    
    active_beliefs = BELIEF_STATE.get_active_beliefs()
    
    return jsonify({
        "total_beliefs": len(BELIEF_STATE.beliefs),
        "active_beliefs": len(active_beliefs),
        "beliefs": [b.to_dict() for b in active_beliefs[:20]],  # Limit to 20
    }), 200


@app.route('/changes/history', methods=['GET'])
def get_change_history() -> tuple[Dict[str, Any], int]:
    """Get recent changes to belief state."""
    if not BELIEF_STATE:
        return jsonify({"error": "System not initialized"}), 500
    
    limit = request.args.get('limit', default=10, type=int)
    
    changes = [
        change.to_dict()
        for change in BELIEF_STATE.change_history[:limit]
    ]
    
    return jsonify({
        "total_changes": len(BELIEF_STATE.change_history),
        "recent_changes": changes,
    }), 200


@app.route('/traces', methods=['GET'])
def get_reasoning_traces() -> tuple[Dict[str, Any], int]:
    """Get reasoning traces from queries."""
    if not AGENT:
        return jsonify({"error": "System not initialized"}), 500
    
    limit = request.args.get('limit', default=5, type=int)
    
    traces = [
        trace.to_dict()
        for trace in AGENT.traces[-limit:]
    ]
    
    return jsonify({
        "total_traces": len(AGENT.traces),
        "recent_traces": traces,
    }), 200


@app.route('/demo/add-document', methods=['POST'])
def demo_add_document() -> tuple[Dict[str, Any], int]:
    """
    Demo endpoint: Add a document with given content.
    Used for live demos to show event-driven updates.
    """
    if not AGENT:
        return jsonify({"error": "System not initialized"}), 500
    
    data = request.get_json()
    filename = data.get('filename', 'document.txt')
    content = data.get('content', '')
    
    if not content:
        return jsonify({"error": "Content is required"}), 400
    
    try:
        print(f"\n[DEMO] Adding document: {filename}")
        
        # Write file
        file_path = os.path.join(DATA_DIRECTORY, filename)
        with open(file_path, 'w') as f:
            f.write(content)
        
        # Trigger events
        events = EVENT_CONNECTOR.emit_events()
        
        if events:
            print(f"[DEMO] Processing {len(events)} event(s)")
            result = AGENT.process_events(events)
            
            return jsonify({
                "status": "success",
                "filename": filename,
                "events": [e.to_dict() for e in events],
                "state_update": result,
            }), 200
        
        return jsonify({
            "status": "success",
            "filename": filename,
            "events": [],
        }), 200
    
    except Exception as e:
        print(f"[ERROR] Demo endpoint error: {e}")
        return jsonify({"error": str(e)}), 500


@app.route('/demo/modify-document', methods=['POST'])
def demo_modify_document() -> tuple[Dict[str, Any], int]:
    """
    Demo endpoint: Modify an existing document.
    Shows how changing source data triggers belief updates.
    """
    if not AGENT:
        return jsonify({"error": "System not initialized"}), 500
    
    data = request.get_json()
    filename = data.get('filename', '')
    new_content = data.get('content', '')
    
    if not filename or not new_content:
        return jsonify({"error": "Filename and content are required"}), 400
    
    try:
        print(f"\n[DEMO] Modifying document: {filename}")
        
        # Modify file
        file_path = os.path.join(DATA_DIRECTORY, filename)
        with open(file_path, 'w') as f:
            f.write(new_content)
        
        # Trigger events
        events = EVENT_CONNECTOR.emit_events()
        
        if events:
            print(f"[DEMO] Processing {len(events)} event(s)")
            result = AGENT.process_events(events)
            
            return jsonify({
                "status": "success",
                "filename": filename,
                "events": [e.to_dict() for e in events],
                "state_update": result,
            }), 200
        
        return jsonify({
            "status": "success",
            "filename": filename,
            "events": [],
        }), 200
    
    except Exception as e:
        print(f"[ERROR] Demo endpoint error: {e}")
        return jsonify({"error": str(e)}), 500


# ============================================================================
# MAIN ENTRY POINT
# ============================================================================

if __name__ == '__main__':
    print("\n" + "=" * 70)
    print("AGENTIC AI COPILOT - EVENT-DRIVEN REASONING SYSTEM")
    print("=" * 70 + "\n")
    
    # Initialize system
    initialize_system()
    
    # Start background monitoring (would run in separate thread in production)
    # For now, we'll just initialize it
    print("[API] Starting REST API on http://localhost:5000\n")
    
    # Run Flask app
    app.run(
        host='0.0.0.0',
        port=5000,
        debug=False,
        use_reloader=False,  # Prevent multiple monitor processes
    )

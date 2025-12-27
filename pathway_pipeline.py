"""
Pathway Streaming Pipeline for Event-Driven Document Monitoring

This module implements the live data layer using Pathway's streaming engine.
It:
1. Monitors file system for document changes (add/edit/delete)
2. Creates document events
3. Performs incremental parsing and embedding
4. Feeds changes to the belief system
"""

import pathway as pw
from pathway import connector
from datetime import datetime
from typing import Optional, Dict, Any
import os
import hashlib
from pathlib import Path

from belief_state import DocumentEvent, DocumentEventType


class DocumentStreamProcessor:
    """
    Manages the Pathway streaming pipeline for documents.
    
    Key principle: Treats documents as a stream of events.
    No re-embedding, no batch reprocessing.
    """
    
    def __init__(self, data_directory: str, monitor_interval: int = 5):
        """
        Initialize the document stream processor.
        
        Args:
            data_directory: Path to monitor for document changes
            monitor_interval: Polling interval in seconds
        """
        self.data_directory = data_directory
        self.monitor_interval = monitor_interval
        self.seen_hashes: Dict[str, str] = {}  # filename -> content_hash
        
    def compute_content_hash(self, content: str) -> str:
        """Compute SHA256 hash of content for change detection."""
        return hashlib.sha256(content.encode()).hexdigest()
    
    def scan_documents(self) -> Dict[str, tuple]:
        """
        Scan the directory and return current documents.
        Returns: {filename: (content, hash, mtime)}
        """
        documents = {}
        if not os.path.exists(self.data_directory):
            os.makedirs(self.data_directory)
            return documents
        
        for file_path in Path(self.data_directory).rglob("*"):
            if file_path.is_file() and not file_path.name.startswith("."):
                try:
                    with open(file_path, 'r', encoding='utf-8') as f:
                        content = f.read()
                    content_hash = self.compute_content_hash(content)
                    mtime = os.path.getmtime(file_path)
                    documents[file_path.name] = (content, content_hash, mtime)
                except Exception as e:
                    print(f"Error reading {file_path}: {e}")
        
        return documents
    
    def detect_events(self) -> list[DocumentEvent]:
        """
        Detect document changes since last scan.
        Returns list of DocumentEvent objects.
        """
        events = []
        current_documents = self.scan_documents()
        timestamp = datetime.now()
        
        # Detect additions and modifications
        for filename, (content, content_hash, mtime) in current_documents.items():
            doc_id = filename.replace('.', '_').lower()
            
            if filename not in self.seen_hashes:
                # NEW DOCUMENT
                events.append(DocumentEvent(
                    event_id=f"evt_{doc_id}_{int(timestamp.timestamp())}",
                    event_type=DocumentEventType.ADDED,
                    document_id=doc_id,
                    document_name=filename,
                    content=content,
                    timestamp=timestamp,
                    source="file_monitor"
                ))
            elif self.seen_hashes[filename] != content_hash:
                # MODIFIED DOCUMENT
                previous_content = self._get_previous_content(filename)
                events.append(DocumentEvent(
                    event_id=f"evt_{doc_id}_{int(timestamp.timestamp())}",
                    event_type=DocumentEventType.MODIFIED,
                    document_id=doc_id,
                    document_name=filename,
                    content=content,
                    previous_content=previous_content,
                    timestamp=timestamp,
                    source="file_monitor"
                ))
            
            self.seen_hashes[filename] = content_hash
        
        # Detect deletions
        for filename in list(self.seen_hashes.keys()):
            if filename not in current_documents:
                doc_id = filename.replace('.', '_').lower()
                events.append(DocumentEvent(
                    event_id=f"evt_{doc_id}_{int(timestamp.timestamp())}",
                    event_type=DocumentEventType.DELETED,
                    document_id=doc_id,
                    document_name=filename,
                    content="",
                    timestamp=timestamp,
                    source="file_monitor"
                ))
                del self.seen_hashes[filename]
        
        return events
    
    def _get_previous_content(self, filename: str) -> str:
        """Retrieve previous content (would be fetched from state in real system)."""
        # In production, this would fetch from BeliefState
        return ""


class PathwayDocumentIndex:
    """
    Pathway-backed incremental document index.
    
    Uses USearch for vector indexing (in-memory, no separate DB needed).
    Supports:
    - Real-time embedding of new/modified documents
    - Hybrid search (vector + full-text)
    - Incremental updates without re-embedding entire corpus
    """
    
    def __init__(self, embedding_dim: int = 768):
        self.embedding_dim = embedding_dim
        # In real system: from pathway.xpacks.llm import USearchKnnFactory
        # For now, we define the schema
        
    def create_document_schema(self) -> dict:
        """
        Define Pathway schema for documents.
        This maps to the streaming table that drives incremental updates.
        """
        return {
            "document_id": str,  # Unique ID
            "document_name": str,
            "content": str,
            "content_hash": str,
            "timestamp": datetime,
            "embedding": "vector[768]",  # Via embedder
            "event_type": str,  # ADDED | MODIFIED | DELETED
            "is_indexed": bool,
        }
    
    def create_pathway_pipeline(self):
        """
        Create the Pathway streaming pipeline.
        
        This would be the actual implementation using:
        pw.io.csv.read() or custom connectors
        pw.ml.transformers for embeddings
        pw.indexing for vector search
        """
        # In a real implementation:
        # documents = pw.io.csv.read(
        #     connector.filesystem.read(...),
        #     schema=self.create_document_schema()
        # )
        # 
        # # Embed incrementally
        # embeddings = documents.select(
        #     embedding=openai_embedder(documents.content)
        # )
        # 
        # # Index incrementally
        # index = pw.indexing.UsearchKnnFactory(
        #     embeddings,
        #     dimensions=self.embedding_dim
        # ).build_index()
        # 
        # return index
        
        print("Pathway pipeline schema defined")


class EventStreamConnector:
    """
    Bridges DocumentStreamProcessor outputs to Pathway tables.
    Creates a streaming table of document events.
    """
    
    def __init__(self, processor: DocumentStreamProcessor):
        self.processor = processor
        self.event_log: list[DocumentEvent] = []
    
    def emit_events(self) -> list[DocumentEvent]:
        """
        Poll for new events and emit them to the stream.
        In real system: this would integrate with pw.io.connectors
        """
        events = self.processor.detect_events()
        self.event_log.extend(events)
        return events
    
    def create_event_stream_table(self):
        """
        Create Pathway table schema for event streaming.
        Events flow through the system as they arrive.
        """
        schema = {
            "event_id": str,
            "event_type": str,  # ADDED | MODIFIED | DELETED
            "document_id": str,
            "document_name": str,
            "content": str,
            "previous_content": Optional[str],
            "timestamp": datetime,
        }
        return schema


class IncrementalIndexManager:
    """
    Manages incremental indexing without re-embedding.
    
    Key insight: When a document is MODIFIED or DELETED, we:
    1. Mark old embeddings as stale
    2. Embed only the NEW content
    3. Update pointers in the index
    
    NO full corpus re-embedding.
    NO vector store queries.
    """
    
    def __init__(self):
        self.index_version = 0
        self.document_versions: Dict[str, int] = {}
    
    def handle_add_event(self, event: DocumentEvent) -> Dict[str, Any]:
        """Handle document addition: embed and index."""
        return {
            "action": "add",
            "document_id": event.document_id,
            "version": 1,
            "requires_embedding": True,
            "requires_reindex": False,  # Only add to index
        }
    
    def handle_modify_event(self, event: DocumentEvent) -> Dict[str, Any]:
        """Handle document modification: re-embed ONLY this doc."""
        doc_id = event.document_id
        old_version = self.document_versions.get(doc_id, 0)
        new_version = old_version + 1
        
        self.document_versions[doc_id] = new_version
        
        return {
            "action": "update",
            "document_id": doc_id,
            "old_version": old_version,
            "new_version": new_version,
            "requires_embedding": True,
            "requires_reindex": False,  # Replace in-place
            "diff": {
                "old_content": event.previous_content,
                "new_content": event.content,
            }
        }
    
    def handle_delete_event(self, event: DocumentEvent) -> Dict[str, Any]:
        """Handle document deletion: remove from index."""
        return {
            "action": "delete",
            "document_id": event.document_id,
            "version": self.document_versions.get(event.document_id, 0),
            "requires_embedding": False,
            "requires_reindex": False,  # Just remove
        }
    
    def process_event(self, event: DocumentEvent) -> Dict[str, Any]:
        """Route event to appropriate handler."""
        handlers = {
            DocumentEventType.ADDED: self.handle_add_event,
            DocumentEventType.MODIFIED: self.handle_modify_event,
            DocumentEventType.DELETED: self.handle_delete_event,
        }
        handler = handlers[event.event_type]
        return handler(event)

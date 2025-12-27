"""
Event-Driven Belief State Management

This module defines the core data structures for the agentic copilot's belief system.
It tracks:
- Document events (add/edit/delete) with timestamps
- Belief state with versioning and reasoning traces
- Change logs for explainability
- Confidence scores for assertions
"""

from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional, Set
from datetime import datetime
from enum import Enum
import json


class DocumentEventType(Enum):
    """Types of document events that trigger belief updates."""
    ADDED = "added"
    MODIFIED = "modified"
    DELETED = "deleted"


class BeliefConfidence(Enum):
    """Confidence levels for beliefs."""
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    CONTRADICTED = "contradicted"


@dataclass
class DocumentEvent:
    """Represents a single document event in the stream."""
    event_id: str
    event_type: DocumentEventType
    document_id: str
    document_name: str
    content: str
    timestamp: datetime
    previous_content: Optional[str] = None  # For MODIFIED events
    source: str = "file_monitor"
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "event_id": self.event_id,
            "event_type": self.event_type.value,
            "document_id": self.document_id,
            "document_name": self.document_name,
            "timestamp": self.timestamp.isoformat(),
            "source": self.source,
        }


@dataclass
class Belief:
    """A single belief with provenance and confidence."""
    belief_id: str
    statement: str
    confidence: BeliefConfidence
    source_documents: Set[str]  # Document IDs this belief comes from
    created_at: datetime
    updated_at: datetime
    reasoning_chain: List[str] = field(default_factory=list)  # How we derived this
    contradictions: List[str] = field(default_factory=list)  # Conflicting beliefs
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "belief_id": self.belief_id,
            "statement": self.statement,
            "confidence": self.confidence.value,
            "source_documents": list(self.source_documents),
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
            "reasoning_chain": self.reasoning_chain,
            "contradictions": self.contradictions,
        }


@dataclass
class BeliefStateChange:
    """Records what changed in the belief state and why."""
    change_id: str
    timestamp: datetime
    triggering_event: DocumentEvent
    
    beliefs_added: List[Belief] = field(default_factory=list)
    beliefs_updated: List[Belief] = field(default_factory=list)
    beliefs_invalidated: List[str] = field(default_factory=list)  # belief_ids
    beliefs_promoted: Dict[str, str] = field(default_factory=dict)  # id -> new_confidence
    
    explanation: str = ""  # Human-readable summary of what changed
    confidence_shifts: Dict[str, str] = field(default_factory=dict)  # belief_id -> old_confidence
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "change_id": self.change_id,
            "timestamp": self.timestamp.isoformat(),
            "triggering_event": self.triggering_event.to_dict(),
            "beliefs_added": len(self.beliefs_added),
            "beliefs_updated": len(self.beliefs_updated),
            "beliefs_invalidated": self.beliefs_invalidated,
            "beliefs_promoted": self.beliefs_promoted,
            "explanation": self.explanation,
            "confidence_shifts": self.confidence_shifts,
        }


@dataclass
class BeliefState:
    """
    The complete belief state at a point in time.
    This is the "single source of truth" for what the copilot knows.
    """
    state_id: str
    timestamp: datetime
    version: int
    
    # Core beliefs
    beliefs: Dict[str, Belief] = field(default_factory=dict)  # belief_id -> Belief
    
    # Document tracking
    tracked_documents: Dict[str, dict] = field(default_factory=dict)  # doc_id -> metadata
    
    # Change history (most recent changes first)
    change_history: List[BeliefStateChange] = field(default_factory=list)
    
    # Contradictions and uncertainties
    contradiction_pairs: Set[str] = field(default_factory=set)  # Set of "belief_id1:belief_id2"
    unresolved_questions: List[str] = field(default_factory=list)
    
    # Metadata
    total_events_processed: int = 0
    last_update: datetime = field(default_factory=datetime.now)
    
    def add_belief(self, belief: Belief) -> None:
        """Add or update a belief in the state."""
        self.beliefs[belief.belief_id] = belief
        self.last_update = datetime.now()
    
    def invalidate_belief(self, belief_id: str, reason: str = "") -> None:
        """Mark a belief as contradicted."""
        if belief_id in self.beliefs:
            self.beliefs[belief_id].confidence = BeliefConfidence.CONTRADICTED
            if reason:
                self.beliefs[belief_id].contradictions.append(reason)
            self.last_update = datetime.now()
    
    def get_beliefs_from_document(self, document_id: str) -> List[Belief]:
        """Get all beliefs that cite a specific document."""
        return [
            b for b in self.beliefs.values()
            if document_id in b.source_documents
        ]
    
    def get_active_beliefs(self) -> List[Belief]:
        """Get non-contradicted beliefs."""
        return [
            b for b in self.beliefs.values()
            if b.confidence != BeliefConfidence.CONTRADICTED
        ]
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "state_id": self.state_id,
            "timestamp": self.timestamp.isoformat(),
            "version": self.version,
            "total_beliefs": len(self.beliefs),
            "active_beliefs": len(self.get_active_beliefs()),
            "total_events_processed": self.total_events_processed,
            "last_update": self.last_update.isoformat(),
            "tracked_documents": len(self.tracked_documents),
            "contradictions": len(self.contradiction_pairs),
        }
    
    def export_full_state(self) -> Dict[str, Any]:
        """Export complete state for serialization."""
        return {
            "metadata": self.to_dict(),
            "beliefs": {
                bid: belief.to_dict()
                for bid, belief in self.beliefs.items()
            },
            "tracked_documents": self.tracked_documents,
            "recent_changes": [
                change.to_dict()
                for change in self.change_history[:10]
            ],
        }


@dataclass
class ReasoningTrace:
    """
    Traces the reasoning path from data to conclusions.
    Used for explainability.
    """
    trace_id: str
    query: str
    timestamp: datetime
    
    # Reasoning stages
    planning_stage: Dict[str, Any] = field(default_factory=dict)
    retrieval_stage: List[Dict[str, Any]] = field(default_factory=list)  # Retrieved documents
    belief_resolution_stage: List[Belief] = field(default_factory=list)  # Relevant beliefs
    reasoning_stage: Dict[str, Any] = field(default_factory=dict)  # LLM reasoning
    validation_stage: Dict[str, Any] = field(default_factory=dict)
    action_stage: Dict[str, Any] = field(default_factory=dict)
    
    # Final output
    conclusion: str = ""
    confidence: BeliefConfidence = BeliefConfidence.MEDIUM
    source_beliefs: List[str] = field(default_factory=list)  # belief_ids used
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "trace_id": self.trace_id,
            "query": self.query,
            "timestamp": self.timestamp.isoformat(),
            "conclusion": self.conclusion,
            "confidence": self.confidence.value,
            "source_beliefs": self.source_beliefs,
            "stages": {
                "planning": self.planning_stage,
                "retrieval": len(self.retrieval_stage),
                "belief_resolution": len(self.belief_resolution_stage),
                "reasoning": bool(self.reasoning_stage),
                "validation": bool(self.validation_stage),
                "action": bool(self.action_stage),
            }
        }


@dataclass
class BeliefDelta:
    """
    Represents the difference between two belief states.
    Used for explaining what changed after a document update.
    """
    old_state_id: str
    new_state_id: str
    timestamp: datetime
    
    # Changes
    new_beliefs: List[Belief] = field(default_factory=list)
    removed_beliefs: List[str] = field(default_factory=list)  # belief_ids
    modified_beliefs: Dict[str, tuple] = field(default_factory=dict)  # belief_id -> (old, new)
    confidence_changes: Dict[str, tuple] = field(default_factory=dict)  # belief_id -> (old, new)
    
    # Summary
    summary: str = ""
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "timestamp": self.timestamp.isoformat(),
            "beliefs_added": len(self.new_beliefs),
            "beliefs_removed": len(self.removed_beliefs),
            "beliefs_modified": len(self.modified_beliefs),
            "confidence_shifts": len(self.confidence_changes),
            "summary": self.summary,
        }

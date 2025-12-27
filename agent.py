"""
Multi-Stage Event-Driven Reasoning Agent

Implements the agent pipeline:
1. Planner - Understand the query
2. Live Knowledge Resolver - Fetch beliefs from current state
3. Belief Updater - Incorporate new events
4. Reasoner - Multi-hop reasoning across beliefs
5. Validator - Check for contradictions
6. Action Generator - Produce actionable insights

This agent is stateful and can explain what changed.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Dict, Any, Optional
from enum import Enum
import uuid

from belief_state import (
    BeliefState, Belief, BeliefConfidence, DocumentEvent, DocumentEventType,
    ReasoningTrace, BeliefStateChange, BeliefDelta
)


class ReasoningStage(Enum):
    """Stages of the reasoning pipeline."""
    PLANNING = "planning"
    KNOWLEDGE_RESOLUTION = "knowledge_resolution"
    BELIEF_UPDATE = "belief_update"
    REASONING = "reasoning"
    VALIDATION = "validation"
    ACTION_GENERATION = "action_generation"


@dataclass
class PlanningStageOutput:
    """Output from the planner."""
    query: str
    decomposed_subqueries: List[str]
    required_context: List[str]
    search_strategy: str  # "vector" | "hybrid" | "reasoning"
    expected_belief_types: List[str]


@dataclass
class KnowledgeResolutionOutput:
    """Results from belief resolution stage."""
    relevant_beliefs: List[Belief]
    belief_confidence_distribution: Dict[str, int]  # confidence -> count
    coverage_score: float  # 0-1, how well we can answer
    gaps: List[str]  # What we don't know
    contradictions_found: List[tuple]  # (belief_id1, belief_id2)


@dataclass
class BeliefUpdateOutput:
    """Results from processing new events."""
    events_processed: List[DocumentEvent]
    beliefs_added: List[Belief]
    beliefs_invalidated: List[str]
    belief_modifications: Dict[str, str]  # belief_id -> change description
    state_delta: Optional[BeliefDelta] = None


@dataclass
class ReasoningOutput:
    """Results from multi-hop reasoning."""
    reasoning_steps: List[Dict[str, Any]]
    intermediate_conclusions: List[str]
    confidence_chain: List[float]  # Confidence at each step
    final_conclusion: str
    reasoning_quality_score: float  # 0-1


@dataclass
class ValidationOutput:
    """Results from validation stage."""
    is_valid: bool
    contradictions: List[str]
    confidence_level: BeliefConfidence
    required_refinements: List[str]
    fallback_answer: Optional[str] = None


@dataclass
class ActionOutput:
    """Results from action generation."""
    actions: List[Dict[str, Any]]
    priority: str  # "urgent" | "high" | "medium" | "low"
    requires_human_review: bool
    next_queries_to_ask: List[str]


class QueryPlanner:
    """
    Stage 1: Understand the query and plan reasoning strategy.
    """
    
    def plan(self, query: str, current_state: BeliefState) -> PlanningStageOutput:
        """Plan how to answer the query."""
        
        # Decompose the query
        subqueries = self._decompose_query(query)
        
        # Determine what context we need
        required_context = self._identify_required_context(query)
        
        # Choose search strategy based on query type
        search_strategy = self._choose_search_strategy(query)
        
        # Determine what types of beliefs we're looking for
        belief_types = self._identify_belief_types(query)
        
        return PlanningStageOutput(
            query=query,
            decomposed_subqueries=subqueries,
            required_context=required_context,
            search_strategy=search_strategy,
            expected_belief_types=belief_types,
        )
    
    def _decompose_query(self, query: str) -> List[str]:
        """Break query into sub-questions."""
        # In production: use LLM for this
        # For demo: simple heuristics
        subqueries = [query]
        
        if " and " in query.lower():
            parts = query.split(" and ")
            subqueries = [p.strip() for p in parts]
        
        return subqueries
    
    def _identify_required_context(self, query: str) -> List[str]:
        """What information do we need?"""
        return ["recent_documents", "domain_knowledge", "historical_trends"]
    
    def _choose_search_strategy(self, query: str) -> str:
        """Choose: vector search, hybrid, or reasoning-heavy."""
        if "how" in query.lower() or "why" in query.lower():
            return "reasoning"
        elif "what" in query.lower():
            return "hybrid"
        else:
            return "vector"
    
    def _identify_belief_types(self, query: str) -> List[str]:
        """What kinds of beliefs should we look for?"""
        return ["facts", "relationships", "trends"]


class LiveKnowledgeResolver:
    """
    Stage 2: Retrieve relevant beliefs from current state.
    This is live query against the belief state, not against external DB.
    """
    
    def resolve(
        self,
        plan: PlanningStageOutput,
        belief_state: BeliefState
    ) -> KnowledgeResolutionOutput:
        """Resolve beliefs that answer the query."""
        
        # Get all active beliefs
        active_beliefs = belief_state.get_active_beliefs()
        
        # Score beliefs by relevance
        scored_beliefs = [
            (belief, self._compute_relevance(belief, plan.expected_belief_types))
            for belief in active_beliefs
        ]
        
        # Sort by relevance
        scored_beliefs.sort(key=lambda x: x[1], reverse=True)
        relevant_beliefs = [b for b, score in scored_beliefs if score > 0.3]
        
        # Analyze coverage
        coverage_score = min(1.0, len(relevant_beliefs) / max(1, len(plan.expected_belief_types)))
        
        # Find gaps
        gaps = self._identify_gaps(relevant_beliefs, plan.expected_belief_types)
        
        # Detect contradictions in relevant beliefs
        contradictions = self._detect_contradictions(relevant_beliefs)
        
        # Analyze confidence distribution
        confidence_dist = self._compute_confidence_distribution(relevant_beliefs)
        
        return KnowledgeResolutionOutput(
            relevant_beliefs=relevant_beliefs,
            belief_confidence_distribution=confidence_dist,
            coverage_score=coverage_score,
            gaps=gaps,
            contradictions_found=contradictions,
        )
    
    def _compute_relevance(self, belief: Belief, expected_types: List[str]) -> float:
        """Score how relevant this belief is."""
        # In production: embedding similarity or semantic relevance
        # For demo: keyword matching
        score = 0.0
        
        for expected_type in expected_types:
            if expected_type.lower() in belief.statement.lower():
                score += 0.5
        
        # Boost high-confidence beliefs
        if belief.confidence == BeliefConfidence.HIGH:
            score *= 1.5
        
        return min(1.0, score)
    
    def _identify_gaps(self, beliefs: List[Belief], expected_types: List[str]) -> List[str]:
        """What information is missing?"""
        covered = {b.statement for b in beliefs}
        gaps = []
        
        for expected in expected_types:
            if not any(expected.lower() in b.statement.lower() for b in beliefs):
                gaps.append(f"Missing {expected}")
        
        return gaps
    
    def _detect_contradictions(self, beliefs: List[Belief]) -> List[tuple]:
        """Find contradictory beliefs."""
        contradictions = []
        
        for i, b1 in enumerate(beliefs):
            for b2 in beliefs[i+1:]:
                if self._are_contradictory(b1, b2):
                    contradictions.append((b1.belief_id, b2.belief_id))
        
        return contradictions
    
    def _are_contradictory(self, b1: Belief, b2: Belief) -> bool:
        """Check if two beliefs contradict."""
        # Heuristic: if they mention opposite concepts
        opposite_pairs = [
            ("increase", "decrease"),
            ("improve", "deteriorate"),
            ("yes", "no"),
        ]
        
        s1_lower = b1.statement.lower()
        s2_lower = b2.statement.lower()
        
        for word1, word2 in opposite_pairs:
            if (word1 in s1_lower and word2 in s2_lower) or \
               (word2 in s1_lower and word1 in s2_lower):
                return True
        
        return False
    
    def _compute_confidence_distribution(self, beliefs: List[Belief]) -> Dict[str, int]:
        """Count beliefs by confidence level."""
        dist = {conf.value: 0 for conf in BeliefConfidence}
        
        for belief in beliefs:
            dist[belief.confidence.value] += 1
        
        return dist


class BeliefUpdater:
    """
    Stage 3: Process new document events and update beliefs.
    This is where the system adapts to changing data.
    """
    
    def update(
        self,
        belief_state: BeliefState,
        events: List[DocumentEvent],
        resolver: LiveKnowledgeResolver,
    ) -> BeliefUpdateOutput:
        """Process events and update belief state."""
        
        beliefs_added = []
        beliefs_invalidated = []
        belief_modifications = {}
        
        # Group events by document
        doc_events = {}
        for event in events:
            if event.document_id not in doc_events:
                doc_events[event.document_id] = []
            doc_events[event.document_id].append(event)
        
        # Process each document's changes
        for doc_id, doc_event_list in doc_events.items():
            latest_event = max(doc_event_list, key=lambda e: e.timestamp)
            
            if latest_event.event_type.value == "added":
                # Extract beliefs from new document
                new_beliefs = self._extract_beliefs_from_document(latest_event)
                beliefs_added.extend(new_beliefs)
                
                for belief in new_beliefs:
                    belief_state.add_belief(belief)
            
            elif latest_event.event_type.value == "modified":
                # Invalidate old beliefs if content changed significantly
                old_beliefs = belief_state.get_beliefs_from_document(doc_id)
                
                for old_belief in old_beliefs:
                    if self._content_significantly_changed(
                        latest_event.previous_content or "",
                        latest_event.content
                    ):
                        belief_state.invalidate_belief(
                            old_belief.belief_id,
                            reason=f"Source document {latest_event.document_name} was modified"
                        )
                        beliefs_invalidated.append(old_belief.belief_id)
                        belief_modifications[old_belief.belief_id] = "invalidated"
                
                # Extract new beliefs
                new_beliefs = self._extract_beliefs_from_document(latest_event)
                beliefs_added.extend(new_beliefs)
                
                for belief in new_beliefs:
                    belief_state.add_belief(belief)
            
            elif latest_event.event_type.value == "deleted":
                # Invalidate all beliefs from this document
                old_beliefs = belief_state.get_beliefs_from_document(doc_id)
                
                for old_belief in old_beliefs:
                    belief_state.invalidate_belief(
                        old_belief.belief_id,
                        reason=f"Source document {latest_event.document_name} was deleted"
                    )
                    beliefs_invalidated.append(old_belief.belief_id)
                    belief_modifications[old_belief.belief_id] = "deleted"
        
        # Update document metadata
        for event in events:
            belief_state.tracked_documents[event.document_id] = {
                "name": event.document_name,
                "last_event_type": event.event_type.value,
                "last_update": event.timestamp.isoformat(),
            }
        
        belief_state.total_events_processed += len(events)
        
        return BeliefUpdateOutput(
            events_processed=events,
            beliefs_added=beliefs_added,
            beliefs_invalidated=beliefs_invalidated,
            belief_modifications=belief_modifications,
        )
    
    def _extract_beliefs_from_document(self, event: DocumentEvent) -> List[Belief]:
        """Extract assertions/beliefs from document content."""
        # In production: use LLM to extract structured beliefs
        # For demo: simple sentence extraction
        
        beliefs = []
        sentences = event.content.split(".")
        
        for i, sentence in enumerate(sentences):
            sentence = sentence.strip()
            if len(sentence) > 10:  # Skip very short sentences
                belief = Belief(
                    belief_id=f"belief_{event.document_id}_{i}",
                    statement=sentence,
                    confidence=BeliefConfidence.MEDIUM,
                    source_documents={event.document_id},
                    created_at=event.timestamp,
                    updated_at=event.timestamp,
                    reasoning_chain=[f"Extracted from {event.document_name}"],
                )
                beliefs.append(belief)
        
        return beliefs
    
    def _content_significantly_changed(self, old: str, new: str) -> bool:
        """Check if document content changed significantly."""
        # Simple heuristic: more than 20% different
        old_words = set(old.lower().split())
        new_words = set(new.lower().split())
        
        if not old_words:
            return bool(new_words)
        
        similarity = len(old_words & new_words) / len(old_words | new_words)
        return similarity < 0.8


class ReasonerEngine:
    """
    Stage 4: Multi-hop reasoning across beliefs.
    Answers "why" and "how" questions by chaining beliefs.
    """
    
    def reason(
        self,
        plan: PlanningStageOutput,
        knowledge: KnowledgeResolutionOutput,
    ) -> ReasoningOutput:
        """Perform multi-hop reasoning."""
        
        reasoning_steps = []
        intermediate_conclusions = []
        confidence_chain = []
        
        # Start from relevant beliefs
        current_beliefs = knowledge.relevant_beliefs
        step = 0
        
        while step < 3 and current_beliefs:  # Max 3 hops
            step_info = {
                "step": step,
                "beliefs_considered": len(current_beliefs),
                "reasoning_type": self._identify_reasoning_type(current_beliefs),
            }
            
            # Synthesize intermediate conclusion
            conclusion = self._synthesize_conclusion(current_beliefs, plan.query)
            intermediate_conclusions.append(conclusion)
            
            # Compute confidence at this step
            avg_confidence = self._compute_avg_confidence(current_beliefs)
            confidence_chain.append(avg_confidence)
            
            step_info["conclusion"] = conclusion
            step_info["confidence"] = avg_confidence
            reasoning_steps.append(step_info)
            
            step += 1
        
        # Final conclusion
        final_conclusion = intermediate_conclusions[-1] if intermediate_conclusions else ""
        reasoning_quality = sum(confidence_chain) / len(confidence_chain) if confidence_chain else 0.5
        
        return ReasoningOutput(
            reasoning_steps=reasoning_steps,
            intermediate_conclusions=intermediate_conclusions,
            confidence_chain=confidence_chain,
            final_conclusion=final_conclusion,
            reasoning_quality_score=reasoning_quality,
        )
    
    def _identify_reasoning_type(self, beliefs: List[Belief]) -> str:
        """What kind of reasoning is this?"""
        if len(beliefs) > 5:
            return "synthesis"
        elif any("because" in b.statement.lower() for b in beliefs):
            return "causal"
        else:
            return "direct"
    
    def _synthesize_conclusion(self, beliefs: List[Belief], query: str) -> str:
        """Combine beliefs into a conclusion."""
        if not beliefs:
            return "Insufficient information"
        
        # Simple heuristic: concatenate top beliefs
        top_beliefs = sorted(
            beliefs,
            key=lambda b: b.confidence == BeliefConfidence.HIGH,
            reverse=True
        )[:3]
        
        conclusion = ". ".join([b.statement for b in top_beliefs])
        return conclusion
    
    def _compute_avg_confidence(self, beliefs: List[Belief]) -> float:
        """Average confidence of beliefs."""
        if not beliefs:
            return 0.0
        
        conf_values = {
            BeliefConfidence.HIGH: 0.9,
            BeliefConfidence.MEDIUM: 0.6,
            BeliefConfidence.LOW: 0.3,
            BeliefConfidence.CONTRADICTED: 0.0,
        }
        
        total = sum(conf_values.get(b.confidence, 0.5) for b in beliefs)
        return total / len(beliefs)


class Validator:
    """
    Stage 5: Validate conclusions and detect issues.
    """
    
    def validate(
        self,
        reasoning: ReasoningOutput,
        knowledge: KnowledgeResolutionOutput,
        belief_state: BeliefState,
    ) -> ValidationOutput:
        """Validate the reasoning."""
        
        # Check for contradictions
        contradictions = knowledge.contradictions_found
        
        # Check for confidence drop
        has_low_confidence = any(c < 0.5 for c in reasoning.confidence_chain)
        
        # Determine overall confidence
        if has_low_confidence:
            confidence = BeliefConfidence.LOW
        elif contradictions:
            confidence = BeliefConfidence.MEDIUM
        elif reasoning.reasoning_quality_score > 0.7:
            confidence = BeliefConfidence.HIGH
        else:
            confidence = BeliefConfidence.MEDIUM
        
        # Identify refinements needed
        refinements = []
        if knowledge.gaps:
            refinements.extend(knowledge.gaps)
        if contradictions:
            refinements.append(f"Resolve {len(contradictions)} belief contradictions")
        
        # Generate fallback if needed
        fallback = None
        if has_low_confidence or len(refinements) > 2:
            fallback = "I'm uncertain about this. Let me ask for clarification."
        
        return ValidationOutput(
            is_valid=len(contradictions) == 0,
            contradictions=[str(c) for c in contradictions],
            confidence_level=confidence,
            required_refinements=refinements,
            fallback_answer=fallback,
        )


class ActionGenerator:
    """
    Stage 6: Generate actions and recommendations.
    """
    
    def generate_actions(
        self,
        validation: ValidationOutput,
        reasoning: ReasoningOutput,
        belief_state: BeliefState,
    ) -> ActionOutput:
        """Generate recommended actions."""
        
        actions = []
        
        # Action 1: Answer the query
        actions.append({
            "type": "answer",
            "content": reasoning.final_conclusion,
            "confidence": validation.confidence_level.value,
        })
        
        # Action 2: Highlight contradictions
        if validation.contradictions:
            actions.append({
                "type": "warning",
                "content": f"Found {len(validation.contradictions)} contradictory beliefs",
                "details": validation.contradictions,
            })
        
        # Action 3: Suggest follow-up queries
        followups = self._suggest_followups(reasoning, validation, belief_state)
        if followups:
            actions.append({
                "type": "suggest_followup",
                "queries": followups,
            })
        
        # Determine priority
        priority = "high" if validation.confidence_level == BeliefConfidence.HIGH else "medium"
        
        # Check if human review needed
        requires_review = validation.confidence_level == BeliefConfidence.LOW or bool(validation.contradictions)
        
        return ActionOutput(
            actions=actions,
            priority=priority,
            requires_human_review=requires_review,
            next_queries_to_ask=followups,
        )
    
    def _suggest_followups(
        self,
        reasoning: ReasoningOutput,
        validation: ValidationOutput,
        belief_state: BeliefState,
    ) -> List[str]:
        """Suggest follow-up questions."""
        
        followups = []
        
        # If there are gaps, ask about them
        if validation.required_refinements:
            followups.append(f"Can you provide more info on: {validation.required_refinements[0]}")
        
        # If there are contradictions, ask to clarify
        if validation.contradictions:
            followups.append("Which source should we trust more?")
        
        return followups[:2]  # Limit to 2 suggestions


class EventDrivenAgent:
    """
    The complete agentic system.
    Orchestrates all stages and maintains state.
    """
    
    def __init__(self, belief_state: BeliefState):
        self.belief_state = belief_state
        self.planner = QueryPlanner()
        self.resolver = LiveKnowledgeResolver()
        self.updater = BeliefUpdater()
        self.reasoner = ReasonerEngine()
        self.validator = Validator()
        self.action_generator = ActionGenerator()
        self.traces: List[ReasoningTrace] = []
    
    def process_query(self, query: str) -> Dict[str, Any]:
        """
        End-to-end query processing with full reasoning trace.
        Returns answer plus trace showing what changed.
        """
        
        # Create trace
        trace = ReasoningTrace(
            trace_id=f"trace_{uuid.uuid4().hex[:8]}",
            query=query,
            timestamp=datetime.now(),
        )
        
        # Stage 1: Planning
        plan = self.planner.plan(query, self.belief_state)
        trace.planning_stage = {
            "decomposed_queries": plan.decomposed_subqueries,
            "strategy": plan.search_strategy,
        }
        
        # Stage 2: Knowledge Resolution
        knowledge = self.resolver.resolve(plan, self.belief_state)
        trace.belief_resolution_stage = knowledge.relevant_beliefs
        
        # Stage 3: Reasoning
        reasoning = self.reasoner.reason(plan, knowledge)
        trace.reasoning_stage = {
            "steps": reasoning.reasoning_steps,
            "quality": reasoning.reasoning_quality_score,
        }
        
        # Stage 4: Validation
        validation = self.validator.validate(reasoning, knowledge, self.belief_state)
        trace.validation_stage = {
            "is_valid": validation.is_valid,
            "contradictions": len(validation.contradictions),
            "confidence": validation.confidence_level.value,
        }
        
        # Stage 5: Action Generation
        actions = self.action_generator.generate_actions(validation, reasoning, self.belief_state)
        trace.action_stage = {
            "action_count": len(actions.actions),
            "priority": actions.priority,
        }
        
        trace.conclusion = reasoning.final_conclusion
        trace.confidence = validation.confidence_level
        trace.source_beliefs = [b.belief_id for b in knowledge.relevant_beliefs]
        
        self.traces.append(trace)
        
        return {
            "trace_id": trace.trace_id,
            "query": query,
            "answer": reasoning.final_conclusion,
            "confidence": validation.confidence_level.value,
            "actions": actions.actions,
            "requires_review": actions.requires_human_review,
            "source_beliefs_count": len(knowledge.relevant_beliefs),
            "reasoning_quality": reasoning.reasoning_quality_score,
        }
    
    def process_events(self, events: List[DocumentEvent]) -> Dict[str, Any]:
        """
        Process document events and update belief state.
        Returns summary of what changed.
        """
        
        # Update beliefs
        update_result = self.updater.update(self.belief_state, events, self.resolver)
        
        # Record change
        change = BeliefStateChange(
            change_id=f"change_{uuid.uuid4().hex[:8]}",
            timestamp=datetime.now(),
            triggering_event=events[0] if events else DocumentEvent(
                event_id="none",
                event_type=DocumentEventType.ADDED,
                document_id="none",
                document_name="none",
                content="",
                timestamp=datetime.now(),
            ),
            beliefs_added=update_result.beliefs_added,
            beliefs_invalidated=update_result.beliefs_invalidated,
            explanation=self._generate_change_explanation(update_result),
        )
        
        self.belief_state.change_history.insert(0, change)
        
        return {
            "change_id": change.change_id,
            "events_processed": len(events),
            "beliefs_added": len(update_result.beliefs_added),
            "beliefs_invalidated": len(update_result.beliefs_invalidated),
            "explanation": change.explanation,
        }
    
    def _generate_change_explanation(self, update_result: BeliefUpdateOutput) -> str:
        """Generate human-readable explanation of changes."""
        
        parts = []
        
        if update_result.beliefs_added:
            parts.append(f"Added {len(update_result.beliefs_added)} new beliefs")
        
        if update_result.beliefs_invalidated:
            parts.append(f"Invalidated {len(update_result.beliefs_invalidated)} beliefs due to source changes")
        
        if update_result.belief_modifications:
            parts.append(f"Modified {len(update_result.belief_modifications)} beliefs")
        
        return "; ".join(parts) if parts else "No changes detected"
    
    def get_state_summary(self) -> Dict[str, Any]:
        """Get current belief state summary."""
        return {
            "state_id": self.belief_state.state_id,
            "total_beliefs": len(self.belief_state.beliefs),
            "active_beliefs": len(self.belief_state.get_active_beliefs()),
            "tracked_documents": len(self.belief_state.tracked_documents),
            "events_processed": self.belief_state.total_events_processed,
            "last_update": self.belief_state.last_update.isoformat(),
        }

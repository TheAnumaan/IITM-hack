"""
LLM Chains

Production-ready LLM chains for complex reasoning tasks.
"""

import asyncio
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional, Union

from .providers import LLMProvider, Message, LLMResponse
from .structured import JSONParser, BeliefExtractor, Belief

logger = logging.getLogger(__name__)


@dataclass
class ChainResult:
    """Result from chain execution."""
    success: bool
    output: Any
    steps: List[Dict[str, Any]] = field(default_factory=list)
    total_tokens: int = 0
    total_latency_ms: float = 0
    error: Optional[str] = None


class LLMChain(ABC):
    """Abstract base class for LLM chains."""
    
    def __init__(
        self,
        llm: LLMProvider,
        name: str = "chain",
        verbose: bool = False,
    ):
        self.llm = llm
        self.name = name
        self.verbose = verbose
    
    @abstractmethod
    async def run(self, input_data: Dict[str, Any]) -> ChainResult:
        """Run the chain."""
        pass
    
    def _log(self, message: str):
        if self.verbose:
            logger.info(f"[{self.name}] {message}")


class SimpleChain(LLMChain):
    """Simple single-step chain."""
    
    def __init__(
        self,
        llm: LLMProvider,
        prompt_template: str,
        output_parser: Optional[Any] = None,
        **kwargs,
    ):
        super().__init__(llm, **kwargs)
        self.prompt_template = prompt_template
        self.output_parser = output_parser
    
    async def run(self, input_data: Dict[str, Any]) -> ChainResult:
        """Run the chain."""
        try:
            # Format prompt
            prompt = self.prompt_template.format(**input_data)
            
            # Call LLM
            messages = [Message(role="user", content=prompt)]
            response = await self.llm.complete(messages)
            
            # Parse output
            if self.output_parser:
                parsed = self.output_parser.parse(response.content)
                output = parsed.data if parsed.success else response.content
            else:
                output = response.content
            
            return ChainResult(
                success=True,
                output=output,
                steps=[{
                    "name": "completion",
                    "input": prompt[:200] + "..." if len(prompt) > 200 else prompt,
                    "output": response.content[:200] + "..." if len(response.content) > 200 else response.content,
                }],
                total_tokens=response.usage.get("total_tokens", 0),
                total_latency_ms=response.latency_ms,
            )
        except Exception as e:
            logger.error(f"Chain execution failed: {e}")
            return ChainResult(
                success=False,
                output=None,
                error=str(e),
            )


class SequentialChain(LLMChain):
    """Chain multiple LLM calls sequentially."""
    
    def __init__(
        self,
        llm: LLMProvider,
        steps: List[Dict[str, Any]],
        **kwargs,
    ):
        super().__init__(llm, **kwargs)
        self.steps = steps
    
    async def run(self, input_data: Dict[str, Any]) -> ChainResult:
        """Run the chain sequentially."""
        context = dict(input_data)
        step_results = []
        total_tokens = 0
        total_latency = 0
        
        for i, step in enumerate(self.steps):
            step_name = step.get("name", f"step_{i}")
            prompt_template = step["prompt"]
            output_key = step.get("output_key", f"output_{i}")
            
            self._log(f"Running step: {step_name}")
            
            try:
                prompt = prompt_template.format(**context)
                messages = [Message(role="user", content=prompt)]
                response = await self.llm.complete(messages)
                
                context[output_key] = response.content
                
                step_results.append({
                    "name": step_name,
                    "output_key": output_key,
                    "tokens": response.usage.get("total_tokens", 0),
                    "latency_ms": response.latency_ms,
                })
                
                total_tokens += response.usage.get("total_tokens", 0)
                total_latency += response.latency_ms
                
            except Exception as e:
                logger.error(f"Step {step_name} failed: {e}")
                return ChainResult(
                    success=False,
                    output=context,
                    steps=step_results,
                    error=f"Step {step_name} failed: {e}",
                )
        
        return ChainResult(
            success=True,
            output=context,
            steps=step_results,
            total_tokens=total_tokens,
            total_latency_ms=total_latency,
        )


class BeliefReasoningChain(LLMChain):
    """
    Chain for belief state reasoning.
    
    Steps:
    1. Extract beliefs from input
    2. Check for contradictions
    3. Update belief state
    4. Generate reasoning
    """
    
    BELIEF_UPDATE_PROMPT = """Given the current beliefs and new information, update the belief state.

Current beliefs:
{current_beliefs}

New information:
{new_info}

Analyze:
1. Which existing beliefs are supported by new information?
2. Which existing beliefs are contradicted?
3. What new beliefs should be added?
4. What is the overall confidence adjustment?

Respond in JSON:
```json
{{
    "supported": ["belief statements that are supported"],
    "contradicted": ["belief statements that are contradicted"],
    "new_beliefs": [
        {{"statement": "...", "confidence": 0.8, "reasoning": "..."}}
    ],
    "reasoning": "Overall analysis..."
}}
```"""
    
    def __init__(
        self,
        llm: LLMProvider,
        **kwargs,
    ):
        super().__init__(llm, name="belief_reasoning", **kwargs)
        self.belief_extractor = BeliefExtractor(llm)
        self.parser = JSONParser()
    
    async def run(
        self,
        input_data: Dict[str, Any],
    ) -> ChainResult:
        """Run belief reasoning chain."""
        current_beliefs = input_data.get("current_beliefs", [])
        new_info = input_data.get("new_info", "")
        source = input_data.get("source", "unknown")
        
        steps = []
        total_tokens = 0
        total_latency = 0
        
        # Step 1: Extract beliefs from new info
        self._log("Extracting beliefs from new information...")
        extracted_beliefs = await self.belief_extractor.extract(new_info, source)
        
        steps.append({
            "name": "extract_beliefs",
            "extracted": len(extracted_beliefs),
        })
        
        # Step 2: Compare with existing beliefs
        self._log("Analyzing belief updates...")
        
        current_beliefs_str = "\n".join(
            f"- {b.get('statement', b) if isinstance(b, dict) else b}"
            for b in current_beliefs
        )
        
        prompt = self.BELIEF_UPDATE_PROMPT.format(
            current_beliefs=current_beliefs_str or "None",
            new_info=new_info,
        )
        
        messages = [Message(role="user", content=prompt)]
        response = await self.llm.complete(messages)
        
        total_tokens += response.usage.get("total_tokens", 0)
        total_latency += response.latency_ms
        
        parsed = self.parser.parse(response.content)
        
        if not parsed.success:
            return ChainResult(
                success=False,
                output=None,
                steps=steps,
                error=f"Failed to parse belief update: {parsed.errors}",
            )
        
        steps.append({
            "name": "belief_update",
            "supported": len(parsed.data.get("supported", [])),
            "contradicted": len(parsed.data.get("contradicted", [])),
            "new_beliefs": len(parsed.data.get("new_beliefs", [])),
        })
        
        # Combine results
        result = {
            "extracted_beliefs": [
                {
                    "statement": b.statement,
                    "confidence": b.confidence,
                    "source": b.source,
                    "reasoning": b.reasoning,
                    "evidence": b.evidence,
                }
                for b in extracted_beliefs
            ],
            "update_analysis": parsed.data,
        }
        
        return ChainResult(
            success=True,
            output=result,
            steps=steps,
            total_tokens=total_tokens,
            total_latency_ms=total_latency,
        )


class DocumentAnalysisChain(LLMChain):
    """
    Chain for analyzing documents.
    
    Steps:
    1. Summarize document
    2. Extract key entities
    3. Extract beliefs/claims
    4. Generate insights
    """
    
    SUMMARY_PROMPT = """Summarize the following document in 2-3 paragraphs:

{document}

Summary:"""
    
    INSIGHTS_PROMPT = """Based on this document summary and extracted information:

Summary: {summary}

Key entities: {entities}

Key claims: {claims}

Provide 3-5 key insights or takeaways from this document.

Respond in JSON:
```json
{{
    "insights": [
        {{"insight": "...", "importance": "high/medium/low", "reasoning": "..."}}
    ],
    "recommendations": ["..."],
    "questions": ["Questions that arise from this document"]
}}
```"""
    
    def __init__(
        self,
        llm: LLMProvider,
        **kwargs,
    ):
        super().__init__(llm, name="document_analysis", **kwargs)
        self.belief_extractor = BeliefExtractor(llm)
        self.parser = JSONParser()
    
    async def run(
        self,
        input_data: Dict[str, Any],
    ) -> ChainResult:
        """Run document analysis chain."""
        document = input_data.get("document", "")
        source = input_data.get("source", "unknown")
        
        steps = []
        total_tokens = 0
        total_latency = 0
        
        # Step 1: Summarize
        self._log("Generating summary...")
        
        summary_messages = [
            Message(role="user", content=self.SUMMARY_PROMPT.format(document=document[:8000])),
        ]
        summary_response = await self.llm.complete(summary_messages)
        summary = summary_response.content
        
        total_tokens += summary_response.usage.get("total_tokens", 0)
        total_latency += summary_response.latency_ms
        
        steps.append({"name": "summarize", "length": len(summary)})
        
        # Step 2: Extract beliefs
        self._log("Extracting claims...")
        beliefs = await self.belief_extractor.extract(document[:8000], source)
        
        steps.append({"name": "extract_claims", "count": len(beliefs)})
        
        # Step 3: Generate insights
        self._log("Generating insights...")
        
        entities_str = "Various entities mentioned in the document"
        claims_str = "\n".join(f"- {b.statement}" for b in beliefs[:10])
        
        insights_messages = [
            Message(
                role="user",
                content=self.INSIGHTS_PROMPT.format(
                    summary=summary,
                    entities=entities_str,
                    claims=claims_str,
                ),
            ),
        ]
        insights_response = await self.llm.complete(insights_messages)
        
        total_tokens += insights_response.usage.get("total_tokens", 0)
        total_latency += insights_response.latency_ms
        
        parsed_insights = self.parser.parse(insights_response.content)
        
        steps.append({"name": "generate_insights"})
        
        result = {
            "summary": summary,
            "claims": [
                {
                    "statement": b.statement,
                    "confidence": b.confidence,
                    "reasoning": b.reasoning,
                }
                for b in beliefs
            ],
            "insights": parsed_insights.data if parsed_insights.success else {},
        }
        
        return ChainResult(
            success=True,
            output=result,
            steps=steps,
            total_tokens=total_tokens,
            total_latency_ms=total_latency,
        )


class QueryChain(LLMChain):
    """
    Chain for answering queries with context.
    
    Steps:
    1. Analyze query intent
    2. Retrieve relevant context
    3. Generate answer
    4. Cite sources
    """
    
    ANSWER_PROMPT = """Answer the following question based on the provided context.

Question: {question}

Context:
{context}

Instructions:
1. Answer based only on the provided context
2. If the context doesn't contain the answer, say so
3. Cite specific parts of the context when possible
4. Be concise but complete

Answer:"""
    
    def __init__(
        self,
        llm: LLMProvider,
        context_retriever: Optional[Callable] = None,
        **kwargs,
    ):
        super().__init__(llm, name="query", **kwargs)
        self.context_retriever = context_retriever
    
    async def run(
        self,
        input_data: Dict[str, Any],
    ) -> ChainResult:
        """Run query chain."""
        question = input_data.get("question", "")
        context = input_data.get("context", "")
        
        steps = []
        total_tokens = 0
        total_latency = 0
        
        # Step 1: Retrieve context if retriever provided
        if self.context_retriever and not context:
            self._log("Retrieving context...")
            context = await self.context_retriever(question)
            steps.append({"name": "retrieve_context", "length": len(context)})
        
        # Step 2: Generate answer
        self._log("Generating answer...")
        
        messages = [
            Message(
                role="user",
                content=self.ANSWER_PROMPT.format(
                    question=question,
                    context=context or "No context provided.",
                ),
            ),
        ]
        
        response = await self.llm.complete(messages)
        
        total_tokens += response.usage.get("total_tokens", 0)
        total_latency += response.latency_ms
        
        steps.append({"name": "generate_answer"})
        
        return ChainResult(
            success=True,
            output={
                "question": question,
                "answer": response.content,
                "context_used": bool(context),
            },
            steps=steps,
            total_tokens=total_tokens,
            total_latency_ms=total_latency,
        )


class ParallelChain(LLMChain):
    """Run multiple chains in parallel."""
    
    def __init__(
        self,
        chains: List[LLMChain],
        **kwargs,
    ):
        super().__init__(chains[0].llm if chains else None, name="parallel", **kwargs)
        self.chains = chains
    
    async def run(
        self,
        input_data: Dict[str, Any],
    ) -> ChainResult:
        """Run chains in parallel."""
        tasks = [chain.run(input_data) for chain in self.chains]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        outputs = {}
        all_steps = []
        total_tokens = 0
        total_latency = 0
        errors = []
        
        for i, result in enumerate(results):
            chain_name = self.chains[i].name
            
            if isinstance(result, Exception):
                errors.append(f"{chain_name}: {result}")
            elif result.success:
                outputs[chain_name] = result.output
                all_steps.extend(result.steps)
                total_tokens += result.total_tokens
                total_latency = max(total_latency, result.total_latency_ms)
            else:
                errors.append(f"{chain_name}: {result.error}")
        
        return ChainResult(
            success=len(errors) == 0,
            output=outputs,
            steps=all_steps,
            total_tokens=total_tokens,
            total_latency_ms=total_latency,
            error="; ".join(errors) if errors else None,
        )

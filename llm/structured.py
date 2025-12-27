"""
Structured Output Parsing

Parse and validate LLM outputs into structured formats.
"""

import json
import logging
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Type, TypeVar, Union
from enum import Enum

logger = logging.getLogger(__name__)

T = TypeVar("T")


class OutputFormat(Enum):
    """Output format types."""
    JSON = "json"
    MARKDOWN = "markdown"
    LIST = "list"
    TABLE = "table"


@dataclass
class ParsedOutput:
    """Parsed output wrapper."""
    success: bool
    data: Any
    raw_text: str
    format: OutputFormat
    errors: List[str] = field(default_factory=list)


class StructuredOutputParser(ABC):
    """Abstract base class for structured output parsers."""
    
    @abstractmethod
    def parse(self, text: str) -> ParsedOutput:
        """Parse raw text into structured format."""
        pass
    
    @abstractmethod
    def get_format_instructions(self) -> str:
        """Get instructions for LLM to produce parseable output."""
        pass


class JSONParser(StructuredOutputParser):
    """Parse JSON from LLM output."""
    
    def __init__(self, schema: Optional[Dict[str, Any]] = None):
        self.schema = schema
    
    def parse(self, text: str) -> ParsedOutput:
        """Parse JSON from text."""
        errors = []
        
        # Try to extract JSON from text
        json_match = re.search(r'```json\s*(.*?)\s*```', text, re.DOTALL)
        if json_match:
            json_str = json_match.group(1)
        else:
            # Try to find raw JSON
            json_match = re.search(r'\{.*\}', text, re.DOTALL)
            if json_match:
                json_str = json_match.group(0)
            else:
                json_str = text.strip()
        
        try:
            data = json.loads(json_str)
            
            # Validate against schema if provided
            if self.schema:
                validation_errors = self._validate_schema(data, self.schema)
                errors.extend(validation_errors)
            
            return ParsedOutput(
                success=len(errors) == 0,
                data=data,
                raw_text=text,
                format=OutputFormat.JSON,
                errors=errors,
            )
        except json.JSONDecodeError as e:
            return ParsedOutput(
                success=False,
                data=None,
                raw_text=text,
                format=OutputFormat.JSON,
                errors=[f"JSON parse error: {e}"],
            )
    
    def _validate_schema(
        self,
        data: Any,
        schema: Dict[str, Any],
        path: str = "",
    ) -> List[str]:
        """Validate data against schema."""
        errors = []
        
        if "type" in schema:
            expected_type = schema["type"]
            
            type_map = {
                "string": str,
                "number": (int, float),
                "integer": int,
                "boolean": bool,
                "array": list,
                "object": dict,
            }
            
            if expected_type in type_map:
                if not isinstance(data, type_map[expected_type]):
                    errors.append(f"{path}: expected {expected_type}, got {type(data).__name__}")
                    return errors
        
        if "properties" in schema and isinstance(data, dict):
            for key, prop_schema in schema["properties"].items():
                if key in data:
                    errors.extend(self._validate_schema(
                        data[key],
                        prop_schema,
                        f"{path}.{key}" if path else key,
                    ))
            
            if "required" in schema:
                for key in schema["required"]:
                    if key not in data:
                        errors.append(f"{path}: missing required field '{key}'")
        
        if "items" in schema and isinstance(data, list):
            for i, item in enumerate(data):
                errors.extend(self._validate_schema(
                    item,
                    schema["items"],
                    f"{path}[{i}]",
                ))
        
        return errors
    
    def get_format_instructions(self) -> str:
        """Get JSON format instructions."""
        instructions = "Respond with valid JSON enclosed in ```json``` blocks."
        
        if self.schema:
            instructions += f"\n\nExpected schema:\n```json\n{json.dumps(self.schema, indent=2)}\n```"
        
        return instructions


class ListParser(StructuredOutputParser):
    """Parse lists from LLM output."""
    
    def __init__(
        self,
        bullet_chars: str = "-*•",
        numbered: bool = True,
    ):
        self.bullet_chars = bullet_chars
        self.numbered = numbered
    
    def parse(self, text: str) -> ParsedOutput:
        """Parse list items from text."""
        items = []
        
        # Match bullet points
        bullet_pattern = f"^[{re.escape(self.bullet_chars)}]\\s*(.+)$"
        for match in re.finditer(bullet_pattern, text, re.MULTILINE):
            items.append(match.group(1).strip())
        
        # Match numbered items
        if self.numbered:
            numbered_pattern = r"^\d+[\.\)]\s*(.+)$"
            for match in re.finditer(numbered_pattern, text, re.MULTILINE):
                item = match.group(1).strip()
                if item not in items:
                    items.append(item)
        
        return ParsedOutput(
            success=len(items) > 0,
            data=items,
            raw_text=text,
            format=OutputFormat.LIST,
            errors=[] if items else ["No list items found"],
        )
    
    def get_format_instructions(self) -> str:
        """Get list format instructions."""
        return "Respond with a list, using '-' or numbers (1., 2., etc.) for each item."


# Specialized Extractors

@dataclass
class Belief:
    """Extracted belief."""
    statement: str
    confidence: float
    source: str
    reasoning: Optional[str] = None
    evidence: List[str] = field(default_factory=list)
    contradicts: List[str] = field(default_factory=list)


class BeliefExtractor:
    """Extract beliefs from text using LLM."""
    
    EXTRACTION_PROMPT = """Analyze the following text and extract beliefs (factual claims or assertions).

For each belief, provide:
1. statement: The core belief/claim
2. confidence: How confident the text is about this (0.0-1.0)
3. reasoning: Why this is believed
4. evidence: Supporting evidence from the text

Text to analyze:
{text}

Respond in JSON format:
```json
{{
    "beliefs": [
        {{
            "statement": "...",
            "confidence": 0.8,
            "reasoning": "...",
            "evidence": ["..."]
        }}
    ]
}}
```"""
    
    def __init__(self, llm_provider):
        self.llm = llm_provider
        self.parser = JSONParser(schema={
            "type": "object",
            "properties": {
                "beliefs": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "statement": {"type": "string"},
                            "confidence": {"type": "number"},
                            "reasoning": {"type": "string"},
                            "evidence": {"type": "array", "items": {"type": "string"}},
                        },
                        "required": ["statement", "confidence"],
                    },
                },
            },
            "required": ["beliefs"],
        })
    
    async def extract(self, text: str, source: str = "unknown") -> List[Belief]:
        """Extract beliefs from text."""
        from .providers import Message
        
        messages = [
            Message(role="user", content=self.EXTRACTION_PROMPT.format(text=text)),
        ]
        
        response = await self.llm.complete(messages)
        parsed = self.parser.parse(response.content)
        
        if not parsed.success:
            logger.warning(f"Failed to parse beliefs: {parsed.errors}")
            return []
        
        beliefs = []
        for b in parsed.data.get("beliefs", []):
            beliefs.append(Belief(
                statement=b["statement"],
                confidence=b.get("confidence", 0.5),
                source=source,
                reasoning=b.get("reasoning"),
                evidence=b.get("evidence", []),
            ))
        
        return beliefs


@dataclass
class Intent:
    """Classified intent."""
    name: str
    confidence: float
    entities: Dict[str, Any] = field(default_factory=dict)
    slots: Dict[str, str] = field(default_factory=dict)


class IntentClassifier:
    """Classify user intents using LLM."""
    
    CLASSIFICATION_PROMPT = """Classify the intent of the following user message.

Available intents:
{intents}

User message: {message}

Respond in JSON format:
```json
{{
    "intent": "intent_name",
    "confidence": 0.9,
    "entities": {{}},
    "slots": {{}}
}}
```"""
    
    def __init__(
        self,
        llm_provider,
        intents: List[str],
    ):
        self.llm = llm_provider
        self.intents = intents
        self.parser = JSONParser()
    
    async def classify(self, message: str) -> Intent:
        """Classify user intent."""
        from .providers import Message
        
        intents_str = "\n".join(f"- {intent}" for intent in self.intents)
        
        messages = [
            Message(
                role="user",
                content=self.CLASSIFICATION_PROMPT.format(
                    intents=intents_str,
                    message=message,
                ),
            ),
        ]
        
        response = await self.llm.complete(messages)
        parsed = self.parser.parse(response.content)
        
        if not parsed.success:
            return Intent(name="unknown", confidence=0.0)
        
        return Intent(
            name=parsed.data.get("intent", "unknown"),
            confidence=parsed.data.get("confidence", 0.5),
            entities=parsed.data.get("entities", {}),
            slots=parsed.data.get("slots", {}),
        )


@dataclass
class Entity:
    """Extracted entity."""
    text: str
    type: str
    start: int
    end: int
    confidence: float = 1.0
    metadata: Dict[str, Any] = field(default_factory=dict)


class EntityExtractor:
    """Extract entities from text using LLM."""
    
    EXTRACTION_PROMPT = """Extract named entities from the following text.

Entity types to extract:
{entity_types}

Text: {text}

Respond in JSON format:
```json
{{
    "entities": [
        {{
            "text": "entity text",
            "type": "ENTITY_TYPE",
            "confidence": 0.9
        }}
    ]
}}
```"""
    
    DEFAULT_ENTITY_TYPES = [
        "PERSON",
        "ORGANIZATION",
        "LOCATION",
        "DATE",
        "TIME",
        "MONEY",
        "PERCENTAGE",
        "PRODUCT",
        "EVENT",
    ]
    
    def __init__(
        self,
        llm_provider,
        entity_types: Optional[List[str]] = None,
    ):
        self.llm = llm_provider
        self.entity_types = entity_types or self.DEFAULT_ENTITY_TYPES
        self.parser = JSONParser()
    
    async def extract(self, text: str) -> List[Entity]:
        """Extract entities from text."""
        from .providers import Message
        
        types_str = ", ".join(self.entity_types)
        
        messages = [
            Message(
                role="user",
                content=self.EXTRACTION_PROMPT.format(
                    entity_types=types_str,
                    text=text,
                ),
            ),
        ]
        
        response = await self.llm.complete(messages)
        parsed = self.parser.parse(response.content)
        
        if not parsed.success:
            return []
        
        entities = []
        for e in parsed.data.get("entities", []):
            # Find position in text
            entity_text = e.get("text", "")
            start = text.find(entity_text)
            end = start + len(entity_text) if start >= 0 else -1
            
            entities.append(Entity(
                text=entity_text,
                type=e.get("type", "UNKNOWN"),
                start=start,
                end=end,
                confidence=e.get("confidence", 0.8),
            ))
        
        return entities

"""
LLM Providers

Production-ready LLM provider integrations:
- OpenAI (GPT-4, GPT-3.5)
- Anthropic (Claude)
- Google (Gemini)
- Ollama (Local models)
"""

import asyncio
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, AsyncGenerator, Dict, List, Optional, Union
import json

logger = logging.getLogger(__name__)


@dataclass
class Message:
    """Chat message."""
    role: str  # system, user, assistant
    content: str
    name: Optional[str] = None
    
    def to_dict(self) -> Dict[str, str]:
        d = {"role": self.role, "content": self.content}
        if self.name:
            d["name"] = self.name
        return d


@dataclass
class LLMResponse:
    """LLM response wrapper."""
    content: str
    model: str
    usage: Dict[str, int] = field(default_factory=dict)
    finish_reason: Optional[str] = None
    latency_ms: float = 0
    raw_response: Optional[Any] = None
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "content": self.content,
            "model": self.model,
            "usage": self.usage,
            "finish_reason": self.finish_reason,
            "latency_ms": self.latency_ms,
        }


class LLMProvider(ABC):
    """Abstract base class for LLM providers."""
    
    @abstractmethod
    async def complete(
        self,
        messages: List[Message],
        **kwargs,
    ) -> LLMResponse:
        """Generate a completion."""
        pass
    
    @abstractmethod
    async def stream(
        self,
        messages: List[Message],
        **kwargs,
    ) -> AsyncGenerator[str, None]:
        """Stream a completion."""
        pass
    
    @abstractmethod
    async def embed(self, texts: List[str]) -> List[List[float]]:
        """Generate embeddings."""
        pass


class OpenAIProvider(LLMProvider):
    """
    OpenAI provider (GPT-4, GPT-3.5).
    
    Features:
    - Chat completions
    - Function calling
    - Embeddings
    - Streaming
    """
    
    def __init__(
        self,
        api_key: str,
        model: str = "gpt-4-turbo-preview",
        embedding_model: str = "text-embedding-3-small",
        temperature: float = 0.7,
        max_tokens: int = 4096,
        organization: Optional[str] = None,
    ):
        self.api_key = api_key
        self.model = model
        self.embedding_model = embedding_model
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.organization = organization
        
        self._client = None
        self._async_client = None
    
    def _get_client(self):
        if not self._client:
            from openai import OpenAI
            self._client = OpenAI(
                api_key=self.api_key,
                organization=self.organization,
            )
        return self._client
    
    def _get_async_client(self):
        if not self._async_client:
            from openai import AsyncOpenAI
            self._async_client = AsyncOpenAI(
                api_key=self.api_key,
                organization=self.organization,
            )
        return self._async_client
    
    async def complete(
        self,
        messages: List[Message],
        model: Optional[str] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        functions: Optional[List[Dict]] = None,
        function_call: Optional[str] = None,
        response_format: Optional[Dict] = None,
        **kwargs,
    ) -> LLMResponse:
        """Generate a completion."""
        import time
        start_time = time.time()
        
        client = self._get_async_client()
        
        params = {
            "model": model or self.model,
            "messages": [m.to_dict() for m in messages],
            "temperature": temperature if temperature is not None else self.temperature,
            "max_tokens": max_tokens or self.max_tokens,
        }
        
        if functions:
            params["functions"] = functions
        if function_call:
            params["function_call"] = function_call
        if response_format:
            params["response_format"] = response_format
        
        try:
            response = await client.chat.completions.create(**params)
            
            latency = (time.time() - start_time) * 1000
            
            return LLMResponse(
                content=response.choices[0].message.content or "",
                model=response.model,
                usage={
                    "prompt_tokens": response.usage.prompt_tokens,
                    "completion_tokens": response.usage.completion_tokens,
                    "total_tokens": response.usage.total_tokens,
                },
                finish_reason=response.choices[0].finish_reason,
                latency_ms=latency,
                raw_response=response,
            )
        except Exception as e:
            logger.error(f"OpenAI completion failed: {e}")
            raise
    
    async def stream(
        self,
        messages: List[Message],
        model: Optional[str] = None,
        temperature: Optional[float] = None,
        **kwargs,
    ) -> AsyncGenerator[str, None]:
        """Stream a completion."""
        client = self._get_async_client()
        
        try:
            stream = await client.chat.completions.create(
                model=model or self.model,
                messages=[m.to_dict() for m in messages],
                temperature=temperature if temperature is not None else self.temperature,
                stream=True,
            )
            
            async for chunk in stream:
                if chunk.choices[0].delta.content:
                    yield chunk.choices[0].delta.content
        except Exception as e:
            logger.error(f"OpenAI streaming failed: {e}")
            raise
    
    async def embed(
        self,
        texts: List[str],
        model: Optional[str] = None,
    ) -> List[List[float]]:
        """Generate embeddings."""
        client = self._get_async_client()
        
        try:
            response = await client.embeddings.create(
                model=model or self.embedding_model,
                input=texts,
            )
            
            return [item.embedding for item in response.data]
        except Exception as e:
            logger.error(f"OpenAI embedding failed: {e}")
            raise
    
    async def function_call(
        self,
        messages: List[Message],
        functions: List[Dict],
        function_call: str = "auto",
    ) -> Dict[str, Any]:
        """Execute function calling."""
        response = await self.complete(
            messages=messages,
            functions=functions,
            function_call=function_call,
        )
        
        if response.raw_response.choices[0].message.function_call:
            fc = response.raw_response.choices[0].message.function_call
            return {
                "name": fc.name,
                "arguments": json.loads(fc.arguments),
            }
        
        return {"content": response.content}


class AnthropicProvider(LLMProvider):
    """
    Anthropic provider (Claude).
    
    Features:
    - Chat completions
    - Tool use
    - Streaming
    """
    
    def __init__(
        self,
        api_key: str,
        model: str = "claude-3-sonnet-20240229",
        temperature: float = 0.7,
        max_tokens: int = 4096,
    ):
        self.api_key = api_key
        self.model = model
        self.temperature = temperature
        self.max_tokens = max_tokens
        
        self._client = None
    
    def _get_client(self):
        if not self._client:
            from anthropic import AsyncAnthropic
            self._client = AsyncAnthropic(api_key=self.api_key)
        return self._client
    
    async def complete(
        self,
        messages: List[Message],
        model: Optional[str] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        system: Optional[str] = None,
        **kwargs,
    ) -> LLMResponse:
        """Generate a completion."""
        import time
        start_time = time.time()
        
        client = self._get_client()
        
        # Extract system message
        system_msg = system
        chat_messages = []
        for msg in messages:
            if msg.role == "system":
                system_msg = msg.content
            else:
                chat_messages.append({"role": msg.role, "content": msg.content})
        
        try:
            response = await client.messages.create(
                model=model or self.model,
                messages=chat_messages,
                system=system_msg or "",
                temperature=temperature if temperature is not None else self.temperature,
                max_tokens=max_tokens or self.max_tokens,
            )
            
            latency = (time.time() - start_time) * 1000
            
            return LLMResponse(
                content=response.content[0].text,
                model=response.model,
                usage={
                    "input_tokens": response.usage.input_tokens,
                    "output_tokens": response.usage.output_tokens,
                },
                finish_reason=response.stop_reason,
                latency_ms=latency,
                raw_response=response,
            )
        except Exception as e:
            logger.error(f"Anthropic completion failed: {e}")
            raise
    
    async def stream(
        self,
        messages: List[Message],
        model: Optional[str] = None,
        temperature: Optional[float] = None,
        **kwargs,
    ) -> AsyncGenerator[str, None]:
        """Stream a completion."""
        client = self._get_client()
        
        # Extract system message
        system_msg = None
        chat_messages = []
        for msg in messages:
            if msg.role == "system":
                system_msg = msg.content
            else:
                chat_messages.append({"role": msg.role, "content": msg.content})
        
        try:
            async with client.messages.stream(
                model=model or self.model,
                messages=chat_messages,
                system=system_msg or "",
                temperature=temperature if temperature is not None else self.temperature,
                max_tokens=self.max_tokens,
            ) as stream:
                async for text in stream.text_stream:
                    yield text
        except Exception as e:
            logger.error(f"Anthropic streaming failed: {e}")
            raise
    
    async def embed(self, texts: List[str]) -> List[List[float]]:
        """Anthropic doesn't provide embeddings, use OpenAI or local."""
        raise NotImplementedError("Anthropic doesn't provide embedding API")


class GoogleProvider(LLMProvider):
    """
    Google provider (Gemini).
    
    Features:
    - Chat completions
    - Multimodal support
    - Embeddings
    """
    
    def __init__(
        self,
        api_key: str,
        model: str = "gemini-pro",
        embedding_model: str = "models/embedding-001",
        temperature: float = 0.7,
        max_tokens: int = 4096,
    ):
        self.api_key = api_key
        self.model = model
        self.embedding_model = embedding_model
        self.temperature = temperature
        self.max_tokens = max_tokens
        
        self._initialized = False
    
    def _initialize(self):
        if not self._initialized:
            import google.generativeai as genai
            genai.configure(api_key=self.api_key)
            self._initialized = True
    
    async def complete(
        self,
        messages: List[Message],
        model: Optional[str] = None,
        temperature: Optional[float] = None,
        **kwargs,
    ) -> LLMResponse:
        """Generate a completion."""
        import time
        import google.generativeai as genai
        
        self._initialize()
        start_time = time.time()
        
        model_obj = genai.GenerativeModel(model or self.model)
        
        # Convert messages to Gemini format
        chat = model_obj.start_chat(history=[])
        
        for msg in messages:
            if msg.role == "user":
                response = await asyncio.to_thread(
                    chat.send_message,
                    msg.content,
                    generation_config=genai.GenerationConfig(
                        temperature=temperature if temperature is not None else self.temperature,
                        max_output_tokens=self.max_tokens,
                    ),
                )
        
        latency = (time.time() - start_time) * 1000
        
        return LLMResponse(
            content=response.text,
            model=model or self.model,
            usage={},
            finish_reason="stop",
            latency_ms=latency,
            raw_response=response,
        )
    
    async def stream(
        self,
        messages: List[Message],
        **kwargs,
    ) -> AsyncGenerator[str, None]:
        """Stream a completion."""
        import google.generativeai as genai
        
        self._initialize()
        
        model = genai.GenerativeModel(self.model)
        
        # Get last user message
        last_message = messages[-1].content if messages else ""
        
        response = await asyncio.to_thread(
            model.generate_content,
            last_message,
            stream=True,
        )
        
        for chunk in response:
            if chunk.text:
                yield chunk.text
    
    async def embed(self, texts: List[str]) -> List[List[float]]:
        """Generate embeddings."""
        import google.generativeai as genai
        
        self._initialize()
        
        embeddings = []
        for text in texts:
            result = await asyncio.to_thread(
                genai.embed_content,
                model=self.embedding_model,
                content=text,
            )
            embeddings.append(result["embedding"])
        
        return embeddings


class OllamaProvider(LLMProvider):
    """
    Ollama provider for local models.
    
    Features:
    - Local inference
    - Multiple model support
    - Embeddings
    """
    
    def __init__(
        self,
        host: str = "http://localhost:11434",
        model: str = "llama2",
        embedding_model: str = "nomic-embed-text",
        temperature: float = 0.7,
    ):
        self.host = host
        self.model = model
        self.embedding_model = embedding_model
        self.temperature = temperature
    
    async def complete(
        self,
        messages: List[Message],
        model: Optional[str] = None,
        temperature: Optional[float] = None,
        **kwargs,
    ) -> LLMResponse:
        """Generate a completion."""
        import time
        import aiohttp
        
        start_time = time.time()
        
        async with aiohttp.ClientSession() as session:
            async with session.post(
                f"{self.host}/api/chat",
                json={
                    "model": model or self.model,
                    "messages": [m.to_dict() for m in messages],
                    "options": {
                        "temperature": temperature if temperature is not None else self.temperature,
                    },
                    "stream": False,
                },
            ) as response:
                data = await response.json()
        
        latency = (time.time() - start_time) * 1000
        
        return LLMResponse(
            content=data["message"]["content"],
            model=data.get("model", model or self.model),
            usage={
                "prompt_tokens": data.get("prompt_eval_count", 0),
                "completion_tokens": data.get("eval_count", 0),
            },
            finish_reason="stop",
            latency_ms=latency,
            raw_response=data,
        )
    
    async def stream(
        self,
        messages: List[Message],
        model: Optional[str] = None,
        **kwargs,
    ) -> AsyncGenerator[str, None]:
        """Stream a completion."""
        import aiohttp
        
        async with aiohttp.ClientSession() as session:
            async with session.post(
                f"{self.host}/api/chat",
                json={
                    "model": model or self.model,
                    "messages": [m.to_dict() for m in messages],
                    "stream": True,
                },
            ) as response:
                async for line in response.content:
                    if line:
                        data = json.loads(line)
                        if "message" in data and "content" in data["message"]:
                            yield data["message"]["content"]
    
    async def embed(self, texts: List[str]) -> List[List[float]]:
        """Generate embeddings."""
        import aiohttp
        
        embeddings = []
        
        async with aiohttp.ClientSession() as session:
            for text in texts:
                async with session.post(
                    f"{self.host}/api/embeddings",
                    json={
                        "model": self.embedding_model,
                        "prompt": text,
                    },
                ) as response:
                    data = await response.json()
                    embeddings.append(data["embedding"])
        
        return embeddings
    
    async def list_models(self) -> List[str]:
        """List available models."""
        import aiohttp
        
        async with aiohttp.ClientSession() as session:
            async with session.get(f"{self.host}/api/tags") as response:
                data = await response.json()
                return [m["name"] for m in data.get("models", [])]

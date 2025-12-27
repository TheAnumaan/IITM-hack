"""
Vector Store Connectors

Production-ready vector database connectors for semantic search:
- Chroma
- Pinecone
- Qdrant
- Weaviate
"""

import asyncio
import logging
import hashlib
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple, Union

logger = logging.getLogger(__name__)


@dataclass
class VectorDocument:
    """Document with vector embedding."""
    id: str
    content: str
    embedding: Optional[List[float]] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "content": self.content,
            "embedding": self.embedding,
            "metadata": self.metadata,
        }


@dataclass
class SearchResult:
    """Vector search result."""
    id: str
    content: str
    score: float
    metadata: Dict[str, Any] = field(default_factory=dict)


class VectorStoreConnector(ABC):
    """Abstract base class for vector store connectors."""
    
    @abstractmethod
    async def connect(self) -> None:
        """Connect to the vector store."""
        pass
    
    @abstractmethod
    async def disconnect(self) -> None:
        """Disconnect from the vector store."""
        pass
    
    @abstractmethod
    async def create_collection(
        self,
        name: str,
        dimension: int,
        **kwargs,
    ) -> bool:
        """Create a collection."""
        pass
    
    @abstractmethod
    async def delete_collection(self, name: str) -> bool:
        """Delete a collection."""
        pass
    
    @abstractmethod
    async def upsert(
        self,
        collection: str,
        documents: List[VectorDocument],
    ) -> bool:
        """Upsert documents."""
        pass
    
    @abstractmethod
    async def search(
        self,
        collection: str,
        query_embedding: List[float],
        top_k: int = 10,
        filter_: Optional[Dict[str, Any]] = None,
    ) -> List[SearchResult]:
        """Search by vector similarity."""
        pass
    
    @abstractmethod
    async def delete(
        self,
        collection: str,
        ids: List[str],
    ) -> bool:
        """Delete documents by IDs."""
        pass


class ChromaConnector(VectorStoreConnector):
    """
    Chroma vector database connector.
    
    Features:
    - Local or client/server mode
    - Persistent storage
    - Metadata filtering
    """
    
    def __init__(
        self,
        host: str = "localhost",
        port: int = 8000,
        persist_directory: Optional[str] = None,
        use_server: bool = False,
    ):
        self.host = host
        self.port = port
        self.persist_directory = persist_directory
        self.use_server = use_server
        
        self._client = None
    
    async def connect(self) -> None:
        """Connect to Chroma."""
        try:
            import chromadb
            from chromadb.config import Settings
            
            if self.use_server:
                self._client = chromadb.HttpClient(
                    host=self.host,
                    port=self.port,
                )
            elif self.persist_directory:
                self._client = chromadb.PersistentClient(
                    path=self.persist_directory,
                )
            else:
                self._client = chromadb.Client()
            
            logger.info("Connected to Chroma")
        
        except ImportError:
            logger.error("chromadb not installed. Install with: pip install chromadb")
            raise
        except Exception as e:
            logger.error(f"Failed to connect to Chroma: {e}")
            raise
    
    async def disconnect(self) -> None:
        """Disconnect from Chroma."""
        # Chroma doesn't require explicit disconnect
        logger.info("Disconnected from Chroma")
    
    async def create_collection(
        self,
        name: str,
        dimension: int,
        distance_metric: str = "cosine",
        **kwargs,
    ) -> bool:
        """Create a collection."""
        try:
            metadata = {"hnsw:space": distance_metric}
            self._client.get_or_create_collection(
                name=name,
                metadata=metadata,
            )
            logger.info(f"Created Chroma collection: {name}")
            return True
        except Exception as e:
            logger.error(f"Failed to create collection: {e}")
            return False
    
    async def delete_collection(self, name: str) -> bool:
        """Delete a collection."""
        try:
            self._client.delete_collection(name=name)
            logger.info(f"Deleted Chroma collection: {name}")
            return True
        except Exception as e:
            logger.error(f"Failed to delete collection: {e}")
            return False
    
    async def upsert(
        self,
        collection: str,
        documents: List[VectorDocument],
    ) -> bool:
        """Upsert documents."""
        try:
            coll = self._client.get_collection(collection)
            
            ids = [doc.id for doc in documents]
            embeddings = [doc.embedding for doc in documents if doc.embedding]
            documents_text = [doc.content for doc in documents]
            metadatas = [doc.metadata for doc in documents]
            
            if embeddings:
                coll.upsert(
                    ids=ids,
                    embeddings=embeddings,
                    documents=documents_text,
                    metadatas=metadatas,
                )
            else:
                coll.upsert(
                    ids=ids,
                    documents=documents_text,
                    metadatas=metadatas,
                )
            
            return True
        except Exception as e:
            logger.error(f"Failed to upsert: {e}")
            return False
    
    async def search(
        self,
        collection: str,
        query_embedding: List[float],
        top_k: int = 10,
        filter_: Optional[Dict[str, Any]] = None,
    ) -> List[SearchResult]:
        """Search by vector similarity."""
        try:
            coll = self._client.get_collection(collection)
            
            results = coll.query(
                query_embeddings=[query_embedding],
                n_results=top_k,
                where=filter_,
                include=["documents", "metadatas", "distances"],
            )
            
            search_results = []
            if results["ids"] and results["ids"][0]:
                for i, id_ in enumerate(results["ids"][0]):
                    # Chroma returns distances, convert to similarity
                    distance = results["distances"][0][i] if results["distances"] else 0
                    score = 1.0 / (1.0 + distance)  # Convert distance to similarity
                    
                    search_results.append(SearchResult(
                        id=id_,
                        content=results["documents"][0][i] if results["documents"] else "",
                        score=score,
                        metadata=results["metadatas"][0][i] if results["metadatas"] else {},
                    ))
            
            return search_results
        except Exception as e:
            logger.error(f"Search failed: {e}")
            return []
    
    async def delete(
        self,
        collection: str,
        ids: List[str],
    ) -> bool:
        """Delete documents by IDs."""
        try:
            coll = self._client.get_collection(collection)
            coll.delete(ids=ids)
            return True
        except Exception as e:
            logger.error(f"Delete failed: {e}")
            return False


class PineconeConnector(VectorStoreConnector):
    """
    Pinecone vector database connector.
    
    Features:
    - Serverless or pod-based
    - Namespace support
    - Metadata filtering
    """
    
    def __init__(
        self,
        api_key: str,
        environment: Optional[str] = None,
        index_name: Optional[str] = None,
    ):
        self.api_key = api_key
        self.environment = environment
        self.index_name = index_name
        
        self._client = None
        self._index = None
    
    async def connect(self) -> None:
        """Connect to Pinecone."""
        try:
            from pinecone import Pinecone
            
            self._client = Pinecone(api_key=self.api_key)
            
            if self.index_name:
                self._index = self._client.Index(self.index_name)
            
            logger.info("Connected to Pinecone")
        
        except ImportError:
            logger.error("pinecone-client not installed. Install with: pip install pinecone-client")
            raise
        except Exception as e:
            logger.error(f"Failed to connect to Pinecone: {e}")
            raise
    
    async def disconnect(self) -> None:
        """Disconnect from Pinecone."""
        logger.info("Disconnected from Pinecone")
    
    async def create_collection(
        self,
        name: str,
        dimension: int,
        metric: str = "cosine",
        cloud: str = "aws",
        region: str = "us-east-1",
        **kwargs,
    ) -> bool:
        """Create a serverless index."""
        try:
            from pinecone import ServerlessSpec
            
            self._client.create_index(
                name=name,
                dimension=dimension,
                metric=metric,
                spec=ServerlessSpec(cloud=cloud, region=region),
            )
            
            self._index = self._client.Index(name)
            logger.info(f"Created Pinecone index: {name}")
            return True
        except Exception as e:
            if "ALREADY_EXISTS" in str(e):
                self._index = self._client.Index(name)
                return True
            logger.error(f"Failed to create index: {e}")
            return False
    
    async def delete_collection(self, name: str) -> bool:
        """Delete an index."""
        try:
            self._client.delete_index(name)
            logger.info(f"Deleted Pinecone index: {name}")
            return True
        except Exception as e:
            logger.error(f"Failed to delete index: {e}")
            return False
    
    async def upsert(
        self,
        collection: str,
        documents: List[VectorDocument],
        namespace: str = "",
    ) -> bool:
        """Upsert documents."""
        try:
            index = self._client.Index(collection)
            
            vectors = [
                {
                    "id": doc.id,
                    "values": doc.embedding,
                    "metadata": {**doc.metadata, "content": doc.content},
                }
                for doc in documents
                if doc.embedding
            ]
            
            # Batch upsert in chunks of 100
            batch_size = 100
            for i in range(0, len(vectors), batch_size):
                batch = vectors[i:i + batch_size]
                index.upsert(vectors=batch, namespace=namespace)
            
            return True
        except Exception as e:
            logger.error(f"Failed to upsert: {e}")
            return False
    
    async def search(
        self,
        collection: str,
        query_embedding: List[float],
        top_k: int = 10,
        filter_: Optional[Dict[str, Any]] = None,
        namespace: str = "",
    ) -> List[SearchResult]:
        """Search by vector similarity."""
        try:
            index = self._client.Index(collection)
            
            results = index.query(
                vector=query_embedding,
                top_k=top_k,
                filter=filter_,
                namespace=namespace,
                include_metadata=True,
            )
            
            search_results = []
            for match in results.matches:
                metadata = match.metadata or {}
                content = metadata.pop("content", "")
                
                search_results.append(SearchResult(
                    id=match.id,
                    content=content,
                    score=match.score,
                    metadata=metadata,
                ))
            
            return search_results
        except Exception as e:
            logger.error(f"Search failed: {e}")
            return []
    
    async def delete(
        self,
        collection: str,
        ids: List[str],
        namespace: str = "",
    ) -> bool:
        """Delete documents by IDs."""
        try:
            index = self._client.Index(collection)
            index.delete(ids=ids, namespace=namespace)
            return True
        except Exception as e:
            logger.error(f"Delete failed: {e}")
            return False


class QdrantConnector(VectorStoreConnector):
    """
    Qdrant vector database connector.
    
    Features:
    - Local or cloud deployment
    - Advanced filtering
    - Payload storage
    """
    
    def __init__(
        self,
        host: str = "localhost",
        port: int = 6333,
        grpc_port: int = 6334,
        api_key: Optional[str] = None,
        url: Optional[str] = None,
        prefer_grpc: bool = True,
    ):
        self.host = host
        self.port = port
        self.grpc_port = grpc_port
        self.api_key = api_key
        self.url = url
        self.prefer_grpc = prefer_grpc
        
        self._client = None
    
    async def connect(self) -> None:
        """Connect to Qdrant."""
        try:
            from qdrant_client import QdrantClient
            
            if self.url:
                self._client = QdrantClient(
                    url=self.url,
                    api_key=self.api_key,
                    prefer_grpc=self.prefer_grpc,
                )
            else:
                self._client = QdrantClient(
                    host=self.host,
                    port=self.port,
                    grpc_port=self.grpc_port,
                    api_key=self.api_key,
                    prefer_grpc=self.prefer_grpc,
                )
            
            logger.info("Connected to Qdrant")
        
        except ImportError:
            logger.error("qdrant-client not installed. Install with: pip install qdrant-client")
            raise
        except Exception as e:
            logger.error(f"Failed to connect to Qdrant: {e}")
            raise
    
    async def disconnect(self) -> None:
        """Disconnect from Qdrant."""
        if self._client:
            self._client.close()
        logger.info("Disconnected from Qdrant")
    
    async def create_collection(
        self,
        name: str,
        dimension: int,
        distance: str = "Cosine",
        **kwargs,
    ) -> bool:
        """Create a collection."""
        try:
            from qdrant_client.models import Distance, VectorParams
            
            distance_map = {
                "cosine": Distance.COSINE,
                "euclid": Distance.EUCLID,
                "dot": Distance.DOT,
            }
            
            self._client.create_collection(
                collection_name=name,
                vectors_config=VectorParams(
                    size=dimension,
                    distance=distance_map.get(distance.lower(), Distance.COSINE),
                ),
            )
            
            logger.info(f"Created Qdrant collection: {name}")
            return True
        except Exception as e:
            if "already exists" in str(e).lower():
                return True
            logger.error(f"Failed to create collection: {e}")
            return False
    
    async def delete_collection(self, name: str) -> bool:
        """Delete a collection."""
        try:
            self._client.delete_collection(collection_name=name)
            logger.info(f"Deleted Qdrant collection: {name}")
            return True
        except Exception as e:
            logger.error(f"Failed to delete collection: {e}")
            return False
    
    async def upsert(
        self,
        collection: str,
        documents: List[VectorDocument],
    ) -> bool:
        """Upsert documents."""
        try:
            from qdrant_client.models import PointStruct
            
            points = [
                PointStruct(
                    id=hashlib.md5(doc.id.encode()).hexdigest()[:16],
                    vector=doc.embedding,
                    payload={**doc.metadata, "content": doc.content, "doc_id": doc.id},
                )
                for doc in documents
                if doc.embedding
            ]
            
            self._client.upsert(
                collection_name=collection,
                points=points,
            )
            
            return True
        except Exception as e:
            logger.error(f"Failed to upsert: {e}")
            return False
    
    async def search(
        self,
        collection: str,
        query_embedding: List[float],
        top_k: int = 10,
        filter_: Optional[Dict[str, Any]] = None,
    ) -> List[SearchResult]:
        """Search by vector similarity."""
        try:
            from qdrant_client.models import Filter, FieldCondition, MatchValue
            
            query_filter = None
            if filter_:
                conditions = []
                for key, value in filter_.items():
                    conditions.append(FieldCondition(
                        key=key,
                        match=MatchValue(value=value),
                    ))
                query_filter = Filter(must=conditions)
            
            results = self._client.search(
                collection_name=collection,
                query_vector=query_embedding,
                limit=top_k,
                query_filter=query_filter,
            )
            
            search_results = []
            for hit in results:
                payload = hit.payload or {}
                content = payload.pop("content", "")
                doc_id = payload.pop("doc_id", str(hit.id))
                
                search_results.append(SearchResult(
                    id=doc_id,
                    content=content,
                    score=hit.score,
                    metadata=payload,
                ))
            
            return search_results
        except Exception as e:
            logger.error(f"Search failed: {e}")
            return []
    
    async def delete(
        self,
        collection: str,
        ids: List[str],
    ) -> bool:
        """Delete documents by IDs."""
        try:
            from qdrant_client.models import PointIdsList
            
            point_ids = [
                hashlib.md5(id_.encode()).hexdigest()[:16]
                for id_ in ids
            ]
            
            self._client.delete(
                collection_name=collection,
                points_selector=PointIdsList(points=point_ids),
            )
            
            return True
        except Exception as e:
            logger.error(f"Delete failed: {e}")
            return False


# Embedding Manager

class EmbeddingManager:
    """
    Manager for generating embeddings using various providers.
    """
    
    def __init__(
        self,
        provider: str = "openai",
        model: str = "text-embedding-3-small",
        api_key: Optional[str] = None,
    ):
        self.provider = provider
        self.model = model
        self.api_key = api_key
        
        self._client = None
    
    async def initialize(self) -> None:
        """Initialize the embedding client."""
        if self.provider == "openai":
            from openai import AsyncOpenAI
            self._client = AsyncOpenAI(api_key=self.api_key)
        elif self.provider == "sentence_transformers":
            from sentence_transformers import SentenceTransformer
            self._client = SentenceTransformer(self.model)
    
    async def embed(self, texts: Union[str, List[str]]) -> List[List[float]]:
        """Generate embeddings for texts."""
        if isinstance(texts, str):
            texts = [texts]
        
        if self.provider == "openai":
            return await self._openai_embed(texts)
        elif self.provider == "sentence_transformers":
            return self._sentence_transformers_embed(texts)
        else:
            raise ValueError(f"Unknown provider: {self.provider}")
    
    async def _openai_embed(self, texts: List[str]) -> List[List[float]]:
        """Generate embeddings using OpenAI."""
        response = await self._client.embeddings.create(
            model=self.model,
            input=texts,
        )
        return [item.embedding for item in response.data]
    
    def _sentence_transformers_embed(self, texts: List[str]) -> List[List[float]]:
        """Generate embeddings using Sentence Transformers."""
        embeddings = self._client.encode(texts)
        return embeddings.tolist()


# Belief Vector Store

class BeliefVectorStore:
    """
    High-level interface for storing and searching beliefs by semantic similarity.
    """
    
    COLLECTION_NAME = "beliefs"
    DIMENSION = 1536  # OpenAI text-embedding-3-small
    
    def __init__(
        self,
        vector_store: VectorStoreConnector,
        embedding_manager: EmbeddingManager,
    ):
        self.vector_store = vector_store
        self.embedding_manager = embedding_manager
    
    async def initialize(self) -> None:
        """Initialize the vector store and embedding manager."""
        await self.vector_store.connect()
        await self.embedding_manager.initialize()
        await self.vector_store.create_collection(
            self.COLLECTION_NAME,
            dimension=self.DIMENSION,
        )
    
    async def add_belief(
        self,
        belief_id: str,
        statement: str,
        confidence: float,
        source: str,
        reasoning: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> bool:
        """Add a belief to the vector store."""
        # Generate embedding
        text_to_embed = f"{statement}\n{reasoning or ''}"
        embeddings = await self.embedding_manager.embed(text_to_embed)
        
        doc = VectorDocument(
            id=belief_id,
            content=statement,
            embedding=embeddings[0],
            metadata={
                "confidence": confidence,
                "source": source,
                "reasoning": reasoning or "",
                "created_at": datetime.now().isoformat(),
                **(metadata or {}),
            },
        )
        
        return await self.vector_store.upsert(self.COLLECTION_NAME, [doc])
    
    async def search_similar(
        self,
        query: str,
        top_k: int = 10,
        min_confidence: Optional[float] = None,
    ) -> List[SearchResult]:
        """Search for similar beliefs."""
        embeddings = await self.embedding_manager.embed(query)
        
        filter_ = None
        if min_confidence is not None:
            filter_ = {"confidence": {"$gte": min_confidence}}
        
        return await self.vector_store.search(
            self.COLLECTION_NAME,
            query_embedding=embeddings[0],
            top_k=top_k,
            filter_=filter_,
        )
    
    async def find_contradictions(
        self,
        statement: str,
        threshold: float = 0.8,
    ) -> List[SearchResult]:
        """Find potentially contradicting beliefs."""
        # Search for similar statements
        results = await self.search_similar(statement, top_k=20)
        
        # Filter by similarity threshold
        return [r for r in results if r.score >= threshold]
    
    async def remove_belief(self, belief_id: str) -> bool:
        """Remove a belief from the vector store."""
        return await self.vector_store.delete(self.COLLECTION_NAME, [belief_id])
    
    async def update_belief(
        self,
        belief_id: str,
        statement: Optional[str] = None,
        confidence: Optional[float] = None,
        reasoning: Optional[str] = None,
    ) -> bool:
        """Update a belief in the vector store."""
        # For simplicity, delete and re-add
        # In production, you might want a more sophisticated update
        await self.remove_belief(belief_id)
        
        if statement:
            return await self.add_belief(
                belief_id=belief_id,
                statement=statement,
                confidence=confidence or 0.5,
                source="update",
                reasoning=reasoning,
            )
        
        return True

"""
Elasticsearch Connector

Production-ready Elasticsearch connector for full-text search and analytics.
"""

import asyncio
import logging
from datetime import datetime
from typing import Any, Dict, List, Optional, Union

logger = logging.getLogger(__name__)


class ElasticsearchConnector:
    """
    Async Elasticsearch connector.
    
    Features:
    - Async operations
    - Index management
    - Full-text search
    - Aggregations
    - Bulk operations
    """
    
    def __init__(
        self,
        hosts: Union[str, List[str]] = "http://localhost:9200",
        username: Optional[str] = None,
        password: Optional[str] = None,
        api_key: Optional[str] = None,
        cloud_id: Optional[str] = None,
        verify_certs: bool = True,
        request_timeout: int = 30,
    ):
        if isinstance(hosts, str):
            hosts = [hosts]
        
        self.hosts = hosts
        self.username = username
        self.password = password
        self.api_key = api_key
        self.cloud_id = cloud_id
        self.verify_certs = verify_certs
        self.request_timeout = request_timeout
        
        self._client = None
    
    async def connect(self) -> None:
        """Connect to Elasticsearch."""
        try:
            from elasticsearch import AsyncElasticsearch
            
            client_config = {
                "request_timeout": self.request_timeout,
                "verify_certs": self.verify_certs,
            }
            
            if self.cloud_id:
                client_config["cloud_id"] = self.cloud_id
            else:
                client_config["hosts"] = self.hosts
            
            if self.api_key:
                client_config["api_key"] = self.api_key
            elif self.username and self.password:
                client_config["basic_auth"] = (self.username, self.password)
            
            self._client = AsyncElasticsearch(**client_config)
            
            # Test connection
            await self._client.info()
            
            logger.info(f"Connected to Elasticsearch: {self.hosts}")
        
        except ImportError:
            logger.error("elasticsearch not installed. Install with: pip install elasticsearch[async]")
            raise
        except Exception as e:
            logger.error(f"Failed to connect to Elasticsearch: {e}")
            raise
    
    async def disconnect(self) -> None:
        """Disconnect from Elasticsearch."""
        if self._client:
            await self._client.close()
            logger.info("Disconnected from Elasticsearch")
    
    async def health_check(self) -> bool:
        """Check Elasticsearch connectivity."""
        try:
            if self._client:
                health = await self._client.cluster.health()
                return health["status"] in ["green", "yellow"]
        except:
            pass
        return False
    
    # Index Management
    
    async def create_index(
        self,
        index: str,
        mappings: Optional[Dict[str, Any]] = None,
        settings: Optional[Dict[str, Any]] = None,
    ) -> bool:
        """Create an index."""
        try:
            body = {}
            if mappings:
                body["mappings"] = mappings
            if settings:
                body["settings"] = settings
            
            await self._client.indices.create(index=index, body=body)
            logger.info(f"Created index: {index}")
            return True
        except Exception as e:
            if "resource_already_exists_exception" in str(e):
                logger.debug(f"Index already exists: {index}")
                return True
            logger.error(f"Failed to create index {index}: {e}")
            return False
    
    async def delete_index(self, index: str) -> bool:
        """Delete an index."""
        try:
            await self._client.indices.delete(index=index)
            logger.info(f"Deleted index: {index}")
            return True
        except Exception as e:
            logger.error(f"Failed to delete index {index}: {e}")
            return False
    
    async def index_exists(self, index: str) -> bool:
        """Check if index exists."""
        try:
            return await self._client.indices.exists(index=index)
        except:
            return False
    
    async def refresh_index(self, index: str) -> bool:
        """Refresh an index."""
        try:
            await self._client.indices.refresh(index=index)
            return True
        except:
            return False
    
    # Document Operations
    
    async def index_document(
        self,
        index: str,
        document: Dict[str, Any],
        doc_id: Optional[str] = None,
        refresh: bool = False,
    ) -> Optional[str]:
        """Index a document."""
        try:
            result = await self._client.index(
                index=index,
                id=doc_id,
                document=document,
                refresh=refresh,
            )
            return result["_id"]
        except Exception as e:
            logger.error(f"Failed to index document: {e}")
            return None
    
    async def get_document(
        self,
        index: str,
        doc_id: str,
    ) -> Optional[Dict[str, Any]]:
        """Get a document by ID."""
        try:
            result = await self._client.get(index=index, id=doc_id)
            return result["_source"]
        except Exception as e:
            if "not_found" in str(e):
                return None
            logger.error(f"Failed to get document: {e}")
            return None
    
    async def update_document(
        self,
        index: str,
        doc_id: str,
        updates: Dict[str, Any],
        refresh: bool = False,
    ) -> bool:
        """Update a document."""
        try:
            await self._client.update(
                index=index,
                id=doc_id,
                doc=updates,
                refresh=refresh,
            )
            return True
        except Exception as e:
            logger.error(f"Failed to update document: {e}")
            return False
    
    async def delete_document(
        self,
        index: str,
        doc_id: str,
        refresh: bool = False,
    ) -> bool:
        """Delete a document."""
        try:
            await self._client.delete(
                index=index,
                id=doc_id,
                refresh=refresh,
            )
            return True
        except Exception as e:
            logger.error(f"Failed to delete document: {e}")
            return False
    
    # Bulk Operations
    
    async def bulk_index(
        self,
        index: str,
        documents: List[Dict[str, Any]],
        id_field: Optional[str] = None,
        refresh: bool = False,
    ) -> Dict[str, Any]:
        """Bulk index documents."""
        try:
            from elasticsearch.helpers import async_bulk
            
            def generate_actions():
                for doc in documents:
                    action = {
                        "_index": index,
                        "_source": doc,
                    }
                    if id_field and id_field in doc:
                        action["_id"] = doc[id_field]
                    yield action
            
            success, failed = await async_bulk(
                self._client,
                generate_actions(),
                raise_on_error=False,
            )
            
            if refresh:
                await self.refresh_index(index)
            
            return {"success": success, "failed": len(failed) if failed else 0}
        except Exception as e:
            logger.error(f"Bulk index failed: {e}")
            return {"success": 0, "failed": len(documents), "error": str(e)}
    
    async def bulk_delete(
        self,
        index: str,
        doc_ids: List[str],
        refresh: bool = False,
    ) -> Dict[str, Any]:
        """Bulk delete documents."""
        try:
            from elasticsearch.helpers import async_bulk
            
            def generate_actions():
                for doc_id in doc_ids:
                    yield {
                        "_op_type": "delete",
                        "_index": index,
                        "_id": doc_id,
                    }
            
            success, failed = await async_bulk(
                self._client,
                generate_actions(),
                raise_on_error=False,
            )
            
            if refresh:
                await self.refresh_index(index)
            
            return {"success": success, "failed": len(failed) if failed else 0}
        except Exception as e:
            logger.error(f"Bulk delete failed: {e}")
            return {"success": 0, "failed": len(doc_ids), "error": str(e)}
    
    # Search Operations
    
    async def search(
        self,
        index: str,
        query: Dict[str, Any],
        size: int = 10,
        from_: int = 0,
        sort: Optional[List[Dict]] = None,
        source: Optional[Union[bool, List[str]]] = None,
        highlight: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Search documents."""
        try:
            body = {"query": query}
            
            if sort:
                body["sort"] = sort
            if highlight:
                body["highlight"] = highlight
            
            result = await self._client.search(
                index=index,
                body=body,
                size=size,
                from_=from_,
                source=source,
            )
            
            return {
                "total": result["hits"]["total"]["value"],
                "hits": [
                    {
                        "id": hit["_id"],
                        "score": hit["_score"],
                        "source": hit["_source"],
                        "highlight": hit.get("highlight"),
                    }
                    for hit in result["hits"]["hits"]
                ],
            }
        except Exception as e:
            logger.error(f"Search failed: {e}")
            return {"total": 0, "hits": [], "error": str(e)}
    
    async def full_text_search(
        self,
        index: str,
        query_text: str,
        fields: List[str],
        size: int = 10,
        from_: int = 0,
        fuzziness: str = "AUTO",
    ) -> Dict[str, Any]:
        """Perform full-text search."""
        query = {
            "multi_match": {
                "query": query_text,
                "fields": fields,
                "fuzziness": fuzziness,
                "type": "best_fields",
            }
        }
        
        return await self.search(
            index=index,
            query=query,
            size=size,
            from_=from_,
            highlight={
                "fields": {field: {} for field in fields},
                "pre_tags": ["<mark>"],
                "post_tags": ["</mark>"],
            },
        )
    
    async def bool_search(
        self,
        index: str,
        must: Optional[List[Dict]] = None,
        should: Optional[List[Dict]] = None,
        must_not: Optional[List[Dict]] = None,
        filter_: Optional[List[Dict]] = None,
        minimum_should_match: int = 1,
        size: int = 10,
        from_: int = 0,
    ) -> Dict[str, Any]:
        """Perform boolean search."""
        bool_query = {}
        
        if must:
            bool_query["must"] = must
        if should:
            bool_query["should"] = should
            bool_query["minimum_should_match"] = minimum_should_match
        if must_not:
            bool_query["must_not"] = must_not
        if filter_:
            bool_query["filter"] = filter_
        
        return await self.search(
            index=index,
            query={"bool": bool_query},
            size=size,
            from_=from_,
        )
    
    # Aggregations
    
    async def aggregate(
        self,
        index: str,
        aggregations: Dict[str, Any],
        query: Optional[Dict[str, Any]] = None,
        size: int = 0,
    ) -> Dict[str, Any]:
        """Run aggregations."""
        try:
            body = {"aggs": aggregations}
            if query:
                body["query"] = query
            
            result = await self._client.search(
                index=index,
                body=body,
                size=size,
            )
            
            return result["aggregations"]
        except Exception as e:
            logger.error(f"Aggregation failed: {e}")
            return {}
    
    async def terms_aggregation(
        self,
        index: str,
        field: str,
        size: int = 10,
        query: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        """Get terms aggregation."""
        result = await self.aggregate(
            index=index,
            aggregations={
                "terms_agg": {
                    "terms": {
                        "field": field,
                        "size": size,
                    }
                }
            },
            query=query,
        )
        
        if "terms_agg" in result:
            return result["terms_agg"]["buckets"]
        return []
    
    async def date_histogram(
        self,
        index: str,
        field: str,
        interval: str = "day",
        query: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        """Get date histogram aggregation."""
        result = await self.aggregate(
            index=index,
            aggregations={
                "date_hist": {
                    "date_histogram": {
                        "field": field,
                        "calendar_interval": interval,
                    }
                }
            },
            query=query,
        )
        
        if "date_hist" in result:
            return result["date_hist"]["buckets"]
        return []


# Belief Search Index

class BeliefSearchIndex:
    """
    Elasticsearch index for belief states.
    """
    
    INDEX_NAME = "beliefs"
    
    MAPPINGS = {
        "properties": {
            "belief_id": {"type": "keyword"},
            "statement": {
                "type": "text",
                "analyzer": "standard",
                "fields": {
                    "keyword": {"type": "keyword"}
                }
            },
            "confidence": {"type": "float"},
            "source": {"type": "keyword"},
            "reasoning": {"type": "text"},
            "evidence": {"type": "text"},
            "created_at": {"type": "date"},
            "updated_at": {"type": "date"},
            "tags": {"type": "keyword"},
            "category": {"type": "keyword"},
            "embedding": {
                "type": "dense_vector",
                "dims": 1536,
                "index": True,
                "similarity": "cosine",
            },
        }
    }
    
    SETTINGS = {
        "number_of_shards": 1,
        "number_of_replicas": 1,
        "analysis": {
            "analyzer": {
                "belief_analyzer": {
                    "type": "custom",
                    "tokenizer": "standard",
                    "filter": ["lowercase", "stop", "snowball"],
                }
            }
        }
    }
    
    def __init__(self, connector: ElasticsearchConnector):
        self.connector = connector
    
    async def initialize(self) -> bool:
        """Initialize the beliefs index."""
        if not await self.connector.index_exists(self.INDEX_NAME):
            return await self.connector.create_index(
                self.INDEX_NAME,
                mappings=self.MAPPINGS,
                settings=self.SETTINGS,
            )
        return True
    
    async def index_belief(
        self,
        belief: Dict[str, Any],
        refresh: bool = False,
    ) -> Optional[str]:
        """Index a belief."""
        belief["updated_at"] = datetime.now().isoformat()
        if "created_at" not in belief:
            belief["created_at"] = belief["updated_at"]
        
        return await self.connector.index_document(
            self.INDEX_NAME,
            belief,
            doc_id=belief.get("belief_id"),
            refresh=refresh,
        )
    
    async def search_beliefs(
        self,
        query_text: str,
        size: int = 10,
        min_confidence: Optional[float] = None,
        source_filter: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """Search beliefs."""
        filters = []
        
        if min_confidence is not None:
            filters.append({
                "range": {"confidence": {"gte": min_confidence}}
            })
        
        if source_filter:
            filters.append({
                "terms": {"source": source_filter}
            })
        
        return await self.connector.bool_search(
            self.INDEX_NAME,
            must=[
                {
                    "multi_match": {
                        "query": query_text,
                        "fields": ["statement^3", "reasoning", "evidence"],
                        "fuzziness": "AUTO",
                    }
                }
            ],
            filter_=filters if filters else None,
            size=size,
        )
    
    async def vector_search(
        self,
        embedding: List[float],
        size: int = 10,
        min_score: float = 0.7,
    ) -> Dict[str, Any]:
        """Search beliefs by embedding similarity."""
        return await self.connector.search(
            self.INDEX_NAME,
            query={
                "script_score": {
                    "query": {"match_all": {}},
                    "script": {
                        "source": "cosineSimilarity(params.query_vector, 'embedding') + 1.0",
                        "params": {"query_vector": embedding},
                    },
                }
            },
            size=size,
        )
    
    async def get_statistics(self) -> Dict[str, Any]:
        """Get belief statistics."""
        aggs = await self.connector.aggregate(
            self.INDEX_NAME,
            aggregations={
                "avg_confidence": {"avg": {"field": "confidence"}},
                "by_source": {"terms": {"field": "source", "size": 20}},
                "by_category": {"terms": {"field": "category", "size": 20}},
                "over_time": {
                    "date_histogram": {
                        "field": "created_at",
                        "calendar_interval": "day",
                    }
                },
            },
        )
        
        return aggs

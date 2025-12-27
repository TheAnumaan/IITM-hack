"""
MongoDB Connector

Production-ready MongoDB connector with:
- Connection pooling
- Async operations
- Document CRUD
- Aggregation pipeline support
"""

import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional, Union
import json

logger = logging.getLogger(__name__)


@dataclass
class MongoResult:
    """Result of a MongoDB operation."""
    success: bool
    documents: List[Dict[str, Any]] = field(default_factory=list)
    count: int = 0
    inserted_ids: List[str] = field(default_factory=list)
    modified_count: int = 0
    deleted_count: int = 0
    execution_time_ms: float = 0
    error: Optional[str] = None
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "success": self.success,
            "documents": self.documents,
            "count": self.count,
            "inserted_ids": self.inserted_ids,
            "modified_count": self.modified_count,
            "deleted_count": self.deleted_count,
            "execution_time_ms": self.execution_time_ms,
            "error": self.error,
        }


class MongoDBConnector:
    """
    MongoDB connector with async support.
    
    Uses motor for async operations.
    """
    
    def __init__(
        self,
        host: str = "localhost",
        port: int = 27017,
        database: str = "copilot",
        username: Optional[str] = None,
        password: Optional[str] = None,
        auth_source: str = "admin",
        replica_set: Optional[str] = None,
        max_pool_size: int = 100,
        min_pool_size: int = 10,
    ):
        self.host = host
        self.port = port
        self.database = database
        self.username = username
        self.password = password
        self.auth_source = auth_source
        self.replica_set = replica_set
        self.max_pool_size = max_pool_size
        self.min_pool_size = min_pool_size
        
        self._client = None
        self._db = None
        self._connected = False
    
    def _build_uri(self) -> str:
        """Build MongoDB connection URI."""
        if self.username and self.password:
            auth = f"{self.username}:{self.password}@"
        else:
            auth = ""
        
        uri = f"mongodb://{auth}{self.host}:{self.port}/{self.database}"
        
        params = [f"authSource={self.auth_source}"]
        if self.replica_set:
            params.append(f"replicaSet={self.replica_set}")
        params.append(f"maxPoolSize={self.max_pool_size}")
        params.append(f"minPoolSize={self.min_pool_size}")
        
        return f"{uri}?{'&'.join(params)}"
    
    async def connect(self) -> None:
        """Connect to MongoDB."""
        try:
            from motor.motor_asyncio import AsyncIOMotorClient
            
            self._client = AsyncIOMotorClient(self._build_uri())
            self._db = self._client[self.database]
            
            # Test connection
            await self._client.admin.command('ping')
            
            self._connected = True
            logger.info(f"Connected to MongoDB: {self.host}:{self.port}/{self.database}")
        
        except ImportError:
            logger.error("motor not installed. Install with: pip install motor")
            raise
        except Exception as e:
            logger.error(f"Failed to connect to MongoDB: {e}")
            raise
    
    async def disconnect(self) -> None:
        """Disconnect from MongoDB."""
        if self._client:
            self._client.close()
            self._connected = False
            logger.info("Disconnected from MongoDB")
    
    async def health_check(self) -> bool:
        """Check MongoDB connectivity."""
        try:
            await self._client.admin.command('ping')
            return True
        except:
            return False
    
    # Collection operations
    
    def collection(self, name: str):
        """Get a collection reference."""
        return self._db[name]
    
    async def list_collections(self) -> List[str]:
        """List all collections in the database."""
        return await self._db.list_collection_names()
    
    async def create_collection(
        self,
        name: str,
        indexes: Optional[List[Dict]] = None,
    ) -> bool:
        """Create a collection with optional indexes."""
        try:
            await self._db.create_collection(name)
            
            if indexes:
                collection = self._db[name]
                for index in indexes:
                    keys = index.get("keys", [])
                    options = {k: v for k, v in index.items() if k != "keys"}
                    await collection.create_index(keys, **options)
            
            return True
        except Exception as e:
            logger.error(f"Failed to create collection: {e}")
            return False
    
    async def drop_collection(self, name: str) -> bool:
        """Drop a collection."""
        try:
            await self._db.drop_collection(name)
            return True
        except Exception as e:
            logger.error(f"Failed to drop collection: {e}")
            return False
    
    # Document operations
    
    async def insert_one(
        self,
        collection: str,
        document: Dict[str, Any],
    ) -> MongoResult:
        """Insert a single document."""
        import time
        start = time.monotonic()
        
        try:
            result = await self._db[collection].insert_one(document)
            
            return MongoResult(
                success=True,
                inserted_ids=[str(result.inserted_id)],
                execution_time_ms=(time.monotonic() - start) * 1000,
            )
        except Exception as e:
            logger.error(f"Insert failed: {e}")
            return MongoResult(
                success=False,
                error=str(e),
                execution_time_ms=(time.monotonic() - start) * 1000,
            )
    
    async def insert_many(
        self,
        collection: str,
        documents: List[Dict[str, Any]],
    ) -> MongoResult:
        """Insert multiple documents."""
        import time
        start = time.monotonic()
        
        try:
            result = await self._db[collection].insert_many(documents)
            
            return MongoResult(
                success=True,
                inserted_ids=[str(id) for id in result.inserted_ids],
                count=len(result.inserted_ids),
                execution_time_ms=(time.monotonic() - start) * 1000,
            )
        except Exception as e:
            logger.error(f"Insert many failed: {e}")
            return MongoResult(
                success=False,
                error=str(e),
                execution_time_ms=(time.monotonic() - start) * 1000,
            )
    
    async def find_one(
        self,
        collection: str,
        filter: Dict[str, Any],
        projection: Optional[Dict[str, int]] = None,
    ) -> MongoResult:
        """Find a single document."""
        import time
        start = time.monotonic()
        
        try:
            doc = await self._db[collection].find_one(filter, projection)
            
            if doc:
                # Convert ObjectId to string
                if "_id" in doc:
                    doc["_id"] = str(doc["_id"])
            
            return MongoResult(
                success=True,
                documents=[doc] if doc else [],
                count=1 if doc else 0,
                execution_time_ms=(time.monotonic() - start) * 1000,
            )
        except Exception as e:
            logger.error(f"Find one failed: {e}")
            return MongoResult(
                success=False,
                error=str(e),
                execution_time_ms=(time.monotonic() - start) * 1000,
            )
    
    async def find(
        self,
        collection: str,
        filter: Dict[str, Any],
        projection: Optional[Dict[str, int]] = None,
        sort: Optional[List[tuple]] = None,
        limit: int = 100,
        skip: int = 0,
    ) -> MongoResult:
        """Find documents matching a filter."""
        import time
        start = time.monotonic()
        
        try:
            cursor = self._db[collection].find(filter, projection)
            
            if sort:
                cursor = cursor.sort(sort)
            
            cursor = cursor.skip(skip).limit(limit)
            
            docs = []
            async for doc in cursor:
                if "_id" in doc:
                    doc["_id"] = str(doc["_id"])
                docs.append(doc)
            
            return MongoResult(
                success=True,
                documents=docs,
                count=len(docs),
                execution_time_ms=(time.monotonic() - start) * 1000,
            )
        except Exception as e:
            logger.error(f"Find failed: {e}")
            return MongoResult(
                success=False,
                error=str(e),
                execution_time_ms=(time.monotonic() - start) * 1000,
            )
    
    async def update_one(
        self,
        collection: str,
        filter: Dict[str, Any],
        update: Dict[str, Any],
        upsert: bool = False,
    ) -> MongoResult:
        """Update a single document."""
        import time
        start = time.monotonic()
        
        try:
            result = await self._db[collection].update_one(
                filter, update, upsert=upsert
            )
            
            return MongoResult(
                success=True,
                modified_count=result.modified_count,
                execution_time_ms=(time.monotonic() - start) * 1000,
            )
        except Exception as e:
            logger.error(f"Update one failed: {e}")
            return MongoResult(
                success=False,
                error=str(e),
                execution_time_ms=(time.monotonic() - start) * 1000,
            )
    
    async def update_many(
        self,
        collection: str,
        filter: Dict[str, Any],
        update: Dict[str, Any],
    ) -> MongoResult:
        """Update multiple documents."""
        import time
        start = time.monotonic()
        
        try:
            result = await self._db[collection].update_many(filter, update)
            
            return MongoResult(
                success=True,
                modified_count=result.modified_count,
                execution_time_ms=(time.monotonic() - start) * 1000,
            )
        except Exception as e:
            logger.error(f"Update many failed: {e}")
            return MongoResult(
                success=False,
                error=str(e),
                execution_time_ms=(time.monotonic() - start) * 1000,
            )
    
    async def delete_one(
        self,
        collection: str,
        filter: Dict[str, Any],
    ) -> MongoResult:
        """Delete a single document."""
        import time
        start = time.monotonic()
        
        try:
            result = await self._db[collection].delete_one(filter)
            
            return MongoResult(
                success=True,
                deleted_count=result.deleted_count,
                execution_time_ms=(time.monotonic() - start) * 1000,
            )
        except Exception as e:
            logger.error(f"Delete one failed: {e}")
            return MongoResult(
                success=False,
                error=str(e),
                execution_time_ms=(time.monotonic() - start) * 1000,
            )
    
    async def delete_many(
        self,
        collection: str,
        filter: Dict[str, Any],
    ) -> MongoResult:
        """Delete multiple documents."""
        import time
        start = time.monotonic()
        
        try:
            result = await self._db[collection].delete_many(filter)
            
            return MongoResult(
                success=True,
                deleted_count=result.deleted_count,
                execution_time_ms=(time.monotonic() - start) * 1000,
            )
        except Exception as e:
            logger.error(f"Delete many failed: {e}")
            return MongoResult(
                success=False,
                error=str(e),
                execution_time_ms=(time.monotonic() - start) * 1000,
            )
    
    async def aggregate(
        self,
        collection: str,
        pipeline: List[Dict[str, Any]],
    ) -> MongoResult:
        """Run an aggregation pipeline."""
        import time
        start = time.monotonic()
        
        try:
            cursor = self._db[collection].aggregate(pipeline)
            
            docs = []
            async for doc in cursor:
                if "_id" in doc:
                    doc["_id"] = str(doc["_id"])
                docs.append(doc)
            
            return MongoResult(
                success=True,
                documents=docs,
                count=len(docs),
                execution_time_ms=(time.monotonic() - start) * 1000,
            )
        except Exception as e:
            logger.error(f"Aggregation failed: {e}")
            return MongoResult(
                success=False,
                error=str(e),
                execution_time_ms=(time.monotonic() - start) * 1000,
            )
    
    async def count_documents(
        self,
        collection: str,
        filter: Optional[Dict[str, Any]] = None,
    ) -> int:
        """Count documents matching a filter."""
        try:
            return await self._db[collection].count_documents(filter or {})
        except Exception as e:
            logger.error(f"Count failed: {e}")
            return 0


class BeliefStateMongoStorage:
    """
    Store belief state in MongoDB.
    """
    
    def __init__(self, connector: MongoDBConnector):
        self.connector = connector
        self.beliefs_collection = "beliefs"
        self.documents_collection = "documents"
        self.events_collection = "events"
        self.history_collection = "change_history"
    
    async def initialize(self) -> None:
        """Create indexes."""
        # Beliefs indexes
        await self.connector.create_collection(self.beliefs_collection, [
            {"keys": [("belief_id", 1)], "unique": True},
            {"keys": [("is_active", 1)]},
            {"keys": [("confidence", 1)]},
            {"keys": [("created_at", -1)]},
        ])
        
        # Documents indexes
        await self.connector.create_collection(self.documents_collection, [
            {"keys": [("document_id", 1)], "unique": True},
            {"keys": [("last_update", -1)]},
        ])
        
        # Events indexes
        await self.connector.create_collection(self.events_collection, [
            {"keys": [("event_id", 1)], "unique": True},
            {"keys": [("document_id", 1)]},
            {"keys": [("processed", 1), ("timestamp", 1)]},
        ])
        
        logger.info("MongoDB belief state storage initialized")
    
    async def save_belief(self, belief: Dict) -> bool:
        """Save or update a belief."""
        belief["updated_at"] = datetime.now().isoformat()
        
        result = await self.connector.update_one(
            self.beliefs_collection,
            {"belief_id": belief["belief_id"]},
            {"$set": belief},
            upsert=True,
        )
        
        return result.success
    
    async def get_belief(self, belief_id: str) -> Optional[Dict]:
        """Get a belief by ID."""
        result = await self.connector.find_one(
            self.beliefs_collection,
            {"belief_id": belief_id}
        )
        
        return result.documents[0] if result.documents else None
    
    async def get_active_beliefs(self, limit: int = 100) -> List[Dict]:
        """Get active beliefs."""
        result = await self.connector.find(
            self.beliefs_collection,
            {"is_active": True},
            sort=[("created_at", -1)],
            limit=limit,
        )
        
        return result.documents
    
    async def get_beliefs_by_document(self, document_id: str) -> List[Dict]:
        """Get beliefs from a specific document."""
        result = await self.connector.find(
            self.beliefs_collection,
            {"source_documents": document_id},
        )
        
        return result.documents
    
    async def invalidate_belief(self, belief_id: str, reason: str = "") -> bool:
        """Invalidate a belief."""
        result = await self.connector.update_one(
            self.beliefs_collection,
            {"belief_id": belief_id},
            {
                "$set": {
                    "is_active": False,
                    "invalidation_reason": reason,
                    "invalidated_at": datetime.now().isoformat(),
                }
            },
        )
        
        return result.success
    
    async def save_event(self, event: Dict) -> bool:
        """Save a document event."""
        result = await self.connector.insert_one(self.events_collection, event)
        return result.success
    
    async def get_unprocessed_events(self) -> List[Dict]:
        """Get unprocessed events."""
        result = await self.connector.find(
            self.events_collection,
            {"processed": False},
            sort=[("timestamp", 1)],
        )
        
        return result.documents
    
    async def mark_event_processed(self, event_id: str) -> bool:
        """Mark event as processed."""
        result = await self.connector.update_one(
            self.events_collection,
            {"event_id": event_id},
            {"$set": {"processed": True, "processed_at": datetime.now().isoformat()}},
        )
        
        return result.success
    
    async def get_statistics(self) -> Dict[str, Any]:
        """Get storage statistics."""
        beliefs_count = await self.connector.count_documents(self.beliefs_collection)
        active_beliefs = await self.connector.count_documents(
            self.beliefs_collection, {"is_active": True}
        )
        documents_count = await self.connector.count_documents(self.documents_collection)
        events_count = await self.connector.count_documents(self.events_collection)
        unprocessed_events = await self.connector.count_documents(
            self.events_collection, {"processed": False}
        )
        
        return {
            "total_beliefs": beliefs_count,
            "active_beliefs": active_beliefs,
            "total_documents": documents_count,
            "total_events": events_count,
            "unprocessed_events": unprocessed_events,
        }

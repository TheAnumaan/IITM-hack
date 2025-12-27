"""
Data Connectors Module

Production-ready connectors for:
- PostgreSQL database
- MongoDB
- Redis cache
- Message queues (Kafka, RabbitMQ)
- Elasticsearch
"""

from .database import (
    DatabaseConnector,
    PostgreSQLConnector,
    SQLiteConnector,
)

from .mongodb import (
    MongoDBConnector,
)

from .redis import (
    RedisConnector,
    RedisCache,
    RedisPubSub,
)

from .message_queue import (
    MessageQueueConnector,
    KafkaConnector,
    RabbitMQConnector,
)

from .elasticsearch import (
    ElasticsearchConnector,
    BeliefSearchIndex,
)

from .vector_store import (
    VectorStoreConnector,
    ChromaConnector,
    PineconeConnector,
    QdrantConnector,
    VectorDocument,
    SearchResult,
    EmbeddingManager,
    BeliefVectorStore,
)

__all__ = [
    # Database
    'DatabaseConnector',
    'PostgreSQLConnector',
    'SQLiteConnector',
    
    # MongoDB
    'MongoDBConnector',
    
    # Redis
    'RedisConnector',
    'RedisCache',
    'RedisPubSub',
    
    # Message Queue
    'MessageQueueConnector',
    'KafkaConnector',
    'RabbitMQConnector',
    
    # Elasticsearch
    'ElasticsearchConnector',
    'BeliefSearchIndex',
    
    # Vector Store
    'VectorStoreConnector',
    'ChromaConnector',
    'PineconeConnector',
    'QdrantConnector',
    'VectorDocument',
    'SearchResult',
    'EmbeddingManager',
    'BeliefVectorStore',
]

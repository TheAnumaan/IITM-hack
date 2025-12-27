"""
Database Connectors

Production-ready SQL database connectors:
- PostgreSQL
- SQLite
- Connection pooling
- Query building helpers
"""

import asyncio
import logging
from abc import ABC, abstractmethod
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple, Union
import threading
import sqlite3
import json

logger = logging.getLogger(__name__)


@dataclass
class QueryResult:
    """Result of a database query."""
    success: bool
    rows: List[Dict[str, Any]] = field(default_factory=list)
    row_count: int = 0
    affected_rows: int = 0
    last_insert_id: Optional[int] = None
    execution_time_ms: float = 0
    error: Optional[str] = None
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "success": self.success,
            "rows": self.rows,
            "row_count": self.row_count,
            "affected_rows": self.affected_rows,
            "last_insert_id": self.last_insert_id,
            "execution_time_ms": self.execution_time_ms,
            "error": self.error,
        }


class DatabaseConnector(ABC):
    """Abstract base class for database connectors."""
    
    @abstractmethod
    async def connect(self) -> None:
        """Establish connection to database."""
        pass
    
    @abstractmethod
    async def disconnect(self) -> None:
        """Close database connection."""
        pass
    
    @abstractmethod
    async def execute(self, query: str, params: Optional[Tuple] = None) -> QueryResult:
        """Execute a query and return results."""
        pass
    
    @abstractmethod
    async def execute_many(self, query: str, params_list: List[Tuple]) -> QueryResult:
        """Execute a query with multiple parameter sets."""
        pass
    
    async def fetch_one(self, query: str, params: Optional[Tuple] = None) -> Optional[Dict]:
        """Fetch a single row."""
        result = await self.execute(query, params)
        return result.rows[0] if result.rows else None
    
    async def fetch_all(self, query: str, params: Optional[Tuple] = None) -> List[Dict]:
        """Fetch all rows."""
        result = await self.execute(query, params)
        return result.rows
    
    @abstractmethod
    async def table_exists(self, table_name: str) -> bool:
        """Check if a table exists."""
        pass
    
    @abstractmethod
    async def create_table(self, table_name: str, schema: Dict[str, str]) -> bool:
        """Create a table with given schema."""
        pass
    
    async def health_check(self) -> bool:
        """Check database connectivity."""
        try:
            result = await self.execute("SELECT 1")
            return result.success
        except Exception:
            return False


class PostgreSQLConnector(DatabaseConnector):
    """
    PostgreSQL connector with connection pooling.
    
    Uses asyncpg for async operations.
    """
    
    def __init__(
        self,
        host: str = "localhost",
        port: int = 5432,
        database: str = "copilot",
        user: str = "postgres",
        password: str = "",
        min_pool_size: int = 5,
        max_pool_size: int = 20,
        ssl: bool = False,
    ):
        self.host = host
        self.port = port
        self.database = database
        self.user = user
        self.password = password
        self.min_pool_size = min_pool_size
        self.max_pool_size = max_pool_size
        self.ssl = ssl
        
        self._pool = None
        self._connected = False
    
    async def connect(self) -> None:
        """Create connection pool."""
        try:
            import asyncpg
            
            self._pool = await asyncpg.create_pool(
                host=self.host,
                port=self.port,
                database=self.database,
                user=self.user,
                password=self.password,
                min_size=self.min_pool_size,
                max_size=self.max_pool_size,
                ssl=self.ssl,
            )
            self._connected = True
            logger.info(f"Connected to PostgreSQL: {self.host}:{self.port}/{self.database}")
        
        except ImportError:
            logger.error("asyncpg not installed. Install with: pip install asyncpg")
            raise
        except Exception as e:
            logger.error(f"Failed to connect to PostgreSQL: {e}")
            raise
    
    async def disconnect(self) -> None:
        """Close connection pool."""
        if self._pool:
            await self._pool.close()
            self._connected = False
            logger.info("Disconnected from PostgreSQL")
    
    async def execute(self, query: str, params: Optional[Tuple] = None) -> QueryResult:
        """Execute a query."""
        if not self._pool:
            return QueryResult(success=False, error="Not connected")
        
        import time
        start = time.monotonic()
        
        try:
            async with self._pool.acquire() as conn:
                # Determine query type
                query_lower = query.strip().lower()
                
                if query_lower.startswith("select"):
                    rows = await conn.fetch(query, *(params or ()))
                    result_rows = [dict(row) for row in rows]
                    
                    return QueryResult(
                        success=True,
                        rows=result_rows,
                        row_count=len(result_rows),
                        execution_time_ms=(time.monotonic() - start) * 1000,
                    )
                else:
                    status = await conn.execute(query, *(params or ()))
                    # Parse affected rows from status
                    affected = 0
                    if status:
                        parts = status.split()
                        if len(parts) >= 2 and parts[-1].isdigit():
                            affected = int(parts[-1])
                    
                    return QueryResult(
                        success=True,
                        affected_rows=affected,
                        execution_time_ms=(time.monotonic() - start) * 1000,
                    )
        
        except Exception as e:
            logger.error(f"Query execution failed: {e}")
            return QueryResult(
                success=False,
                error=str(e),
                execution_time_ms=(time.monotonic() - start) * 1000,
            )
    
    async def execute_many(self, query: str, params_list: List[Tuple]) -> QueryResult:
        """Execute query with multiple parameter sets."""
        if not self._pool:
            return QueryResult(success=False, error="Not connected")
        
        import time
        start = time.monotonic()
        
        try:
            async with self._pool.acquire() as conn:
                await conn.executemany(query, params_list)
                
                return QueryResult(
                    success=True,
                    affected_rows=len(params_list),
                    execution_time_ms=(time.monotonic() - start) * 1000,
                )
        
        except Exception as e:
            logger.error(f"Batch execution failed: {e}")
            return QueryResult(
                success=False,
                error=str(e),
                execution_time_ms=(time.monotonic() - start) * 1000,
            )
    
    async def table_exists(self, table_name: str) -> bool:
        """Check if table exists."""
        query = """
            SELECT EXISTS (
                SELECT FROM information_schema.tables 
                WHERE table_name = $1
            )
        """
        result = await self.execute(query, (table_name,))
        if result.rows:
            return result.rows[0].get("exists", False)
        return False
    
    async def create_table(self, table_name: str, schema: Dict[str, str]) -> bool:
        """Create a table."""
        columns = ", ".join(f"{name} {dtype}" for name, dtype in schema.items())
        query = f"CREATE TABLE IF NOT EXISTS {table_name} ({columns})"
        result = await self.execute(query)
        return result.success
    
    @asynccontextmanager
    async def transaction(self):
        """Context manager for transactions."""
        async with self._pool.acquire() as conn:
            async with conn.transaction():
                yield conn


class SQLiteConnector(DatabaseConnector):
    """
    SQLite connector for local development and testing.
    """
    
    def __init__(self, database: str = ":memory:"):
        self.database = database
        self._conn: Optional[sqlite3.Connection] = None
        self._lock = threading.Lock()
    
    async def connect(self) -> None:
        """Connect to SQLite database."""
        self._conn = sqlite3.connect(self.database, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        logger.info(f"Connected to SQLite: {self.database}")
    
    async def disconnect(self) -> None:
        """Close connection."""
        if self._conn:
            self._conn.close()
            self._conn = None
            logger.info("Disconnected from SQLite")
    
    async def execute(self, query: str, params: Optional[Tuple] = None) -> QueryResult:
        """Execute a query."""
        if not self._conn:
            return QueryResult(success=False, error="Not connected")
        
        import time
        start = time.monotonic()
        
        try:
            with self._lock:
                cursor = self._conn.cursor()
                
                if params:
                    cursor.execute(query, params)
                else:
                    cursor.execute(query)
                
                # Check if it's a SELECT
                if query.strip().lower().startswith("select"):
                    rows = cursor.fetchall()
                    result_rows = [dict(row) for row in rows]
                    
                    return QueryResult(
                        success=True,
                        rows=result_rows,
                        row_count=len(result_rows),
                        execution_time_ms=(time.monotonic() - start) * 1000,
                    )
                else:
                    self._conn.commit()
                    
                    return QueryResult(
                        success=True,
                        affected_rows=cursor.rowcount,
                        last_insert_id=cursor.lastrowid,
                        execution_time_ms=(time.monotonic() - start) * 1000,
                    )
        
        except Exception as e:
            logger.error(f"Query execution failed: {e}")
            return QueryResult(
                success=False,
                error=str(e),
                execution_time_ms=(time.monotonic() - start) * 1000,
            )
    
    async def execute_many(self, query: str, params_list: List[Tuple]) -> QueryResult:
        """Execute query with multiple parameter sets."""
        if not self._conn:
            return QueryResult(success=False, error="Not connected")
        
        import time
        start = time.monotonic()
        
        try:
            with self._lock:
                cursor = self._conn.cursor()
                cursor.executemany(query, params_list)
                self._conn.commit()
                
                return QueryResult(
                    success=True,
                    affected_rows=len(params_list),
                    execution_time_ms=(time.monotonic() - start) * 1000,
                )
        
        except Exception as e:
            logger.error(f"Batch execution failed: {e}")
            return QueryResult(
                success=False,
                error=str(e),
                execution_time_ms=(time.monotonic() - start) * 1000,
            )
    
    async def table_exists(self, table_name: str) -> bool:
        """Check if table exists."""
        query = "SELECT name FROM sqlite_master WHERE type='table' AND name=?"
        result = await self.execute(query, (table_name,))
        return len(result.rows) > 0
    
    async def create_table(self, table_name: str, schema: Dict[str, str]) -> bool:
        """Create a table."""
        columns = ", ".join(f"{name} {dtype}" for name, dtype in schema.items())
        query = f"CREATE TABLE IF NOT EXISTS {table_name} ({columns})"
        result = await self.execute(query)
        return result.success


# Belief state storage helpers

class BeliefStateStorage:
    """
    Storage for belief state using SQL database.
    """
    
    def __init__(self, connector: DatabaseConnector):
        self.connector = connector
    
    async def initialize(self) -> None:
        """Create required tables."""
        # Beliefs table
        await self.connector.create_table("beliefs", {
            "belief_id": "TEXT PRIMARY KEY",
            "statement": "TEXT NOT NULL",
            "confidence": "TEXT NOT NULL",
            "source_documents": "TEXT",
            "created_at": "TIMESTAMP DEFAULT CURRENT_TIMESTAMP",
            "updated_at": "TIMESTAMP DEFAULT CURRENT_TIMESTAMP",
            "reasoning_chain": "TEXT",
            "contradictions": "TEXT",
            "is_active": "BOOLEAN DEFAULT TRUE",
        })
        
        # Documents table
        await self.connector.create_table("documents", {
            "document_id": "TEXT PRIMARY KEY",
            "name": "TEXT NOT NULL",
            "content_hash": "TEXT",
            "last_event_type": "TEXT",
            "last_update": "TIMESTAMP DEFAULT CURRENT_TIMESTAMP",
            "metadata": "TEXT",
        })
        
        # Events table
        await self.connector.create_table("document_events", {
            "event_id": "TEXT PRIMARY KEY",
            "document_id": "TEXT NOT NULL",
            "event_type": "TEXT NOT NULL",
            "content": "TEXT",
            "timestamp": "TIMESTAMP DEFAULT CURRENT_TIMESTAMP",
            "processed": "BOOLEAN DEFAULT FALSE",
        })
        
        # Change history
        await self.connector.create_table("change_history", {
            "change_id": "TEXT PRIMARY KEY",
            "timestamp": "TIMESTAMP DEFAULT CURRENT_TIMESTAMP",
            "event_id": "TEXT",
            "beliefs_added": "INTEGER DEFAULT 0",
            "beliefs_invalidated": "INTEGER DEFAULT 0",
            "explanation": "TEXT",
        })
        
        logger.info("Belief state storage initialized")
    
    async def save_belief(self, belief: Dict) -> bool:
        """Save or update a belief."""
        query = """
            INSERT INTO beliefs (belief_id, statement, confidence, source_documents, 
                               reasoning_chain, contradictions, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(belief_id) DO UPDATE SET
                statement = excluded.statement,
                confidence = excluded.confidence,
                source_documents = excluded.source_documents,
                reasoning_chain = excluded.reasoning_chain,
                contradictions = excluded.contradictions,
                updated_at = excluded.updated_at
        """
        
        result = await self.connector.execute(query, (
            belief["belief_id"],
            belief["statement"],
            belief["confidence"],
            json.dumps(belief.get("source_documents", [])),
            json.dumps(belief.get("reasoning_chain", [])),
            json.dumps(belief.get("contradictions", [])),
            datetime.now().isoformat(),
        ))
        
        return result.success
    
    async def get_belief(self, belief_id: str) -> Optional[Dict]:
        """Get a belief by ID."""
        result = await self.connector.execute(
            "SELECT * FROM beliefs WHERE belief_id = ?",
            (belief_id,)
        )
        
        if result.rows:
            row = result.rows[0]
            return {
                **row,
                "source_documents": json.loads(row.get("source_documents", "[]")),
                "reasoning_chain": json.loads(row.get("reasoning_chain", "[]")),
                "contradictions": json.loads(row.get("contradictions", "[]")),
            }
        return None
    
    async def get_active_beliefs(self) -> List[Dict]:
        """Get all active beliefs."""
        result = await self.connector.execute(
            "SELECT * FROM beliefs WHERE is_active = 1"
        )
        
        return [
            {
                **row,
                "source_documents": json.loads(row.get("source_documents", "[]")),
                "reasoning_chain": json.loads(row.get("reasoning_chain", "[]")),
                "contradictions": json.loads(row.get("contradictions", "[]")),
            }
            for row in result.rows
        ]
    
    async def invalidate_belief(self, belief_id: str, reason: str = "") -> bool:
        """Mark a belief as invalidated."""
        result = await self.connector.execute(
            "UPDATE beliefs SET is_active = 0, confidence = 'contradicted' WHERE belief_id = ?",
            (belief_id,)
        )
        return result.success
    
    async def save_event(self, event: Dict) -> bool:
        """Save a document event."""
        query = """
            INSERT INTO document_events (event_id, document_id, event_type, content, timestamp)
            VALUES (?, ?, ?, ?, ?)
        """
        
        result = await self.connector.execute(query, (
            event["event_id"],
            event["document_id"],
            event["event_type"],
            event.get("content", ""),
            event.get("timestamp", datetime.now().isoformat()),
        ))
        
        return result.success
    
    async def get_unprocessed_events(self) -> List[Dict]:
        """Get unprocessed events."""
        result = await self.connector.execute(
            "SELECT * FROM document_events WHERE processed = 0 ORDER BY timestamp"
        )
        return result.rows
    
    async def mark_event_processed(self, event_id: str) -> bool:
        """Mark an event as processed."""
        result = await self.connector.execute(
            "UPDATE document_events SET processed = 1 WHERE event_id = ?",
            (event_id,)
        )
        return result.success

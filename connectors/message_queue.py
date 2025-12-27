"""
Message Queue Connectors

Production-ready message queue connectors:
- Kafka
- RabbitMQ
"""

import asyncio
import json
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional, Union
import threading

logger = logging.getLogger(__name__)


@dataclass
class Message:
    """Message wrapper for queue operations."""
    payload: Any
    topic: Optional[str] = None
    key: Optional[str] = None
    headers: Dict[str, str] = field(default_factory=dict)
    timestamp: datetime = field(default_factory=datetime.now)
    partition: Optional[int] = None
    offset: Optional[int] = None
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "payload": self.payload,
            "topic": self.topic,
            "key": self.key,
            "headers": self.headers,
            "timestamp": self.timestamp.isoformat(),
            "partition": self.partition,
            "offset": self.offset,
        }
    
    def to_json(self) -> str:
        return json.dumps(self.to_dict(), default=str)


class MessageQueueConnector(ABC):
    """Abstract base class for message queue connectors."""
    
    @abstractmethod
    async def connect(self) -> None:
        """Connect to the message queue."""
        pass
    
    @abstractmethod
    async def disconnect(self) -> None:
        """Disconnect from the message queue."""
        pass
    
    @abstractmethod
    async def publish(
        self,
        topic: str,
        message: Union[Message, Dict, str],
        key: Optional[str] = None,
    ) -> bool:
        """Publish a message to a topic."""
        pass
    
    @abstractmethod
    async def subscribe(
        self,
        topic: str,
        handler: Callable[[Message], None],
        group_id: Optional[str] = None,
    ) -> None:
        """Subscribe to a topic with a handler."""
        pass
    
    @abstractmethod
    async def unsubscribe(self, topic: str) -> None:
        """Unsubscribe from a topic."""
        pass
    
    @abstractmethod
    async def health_check(self) -> bool:
        """Check queue connectivity."""
        pass


class KafkaConnector(MessageQueueConnector):
    """
    Kafka connector using aiokafka.
    
    Features:
    - Producer and consumer in one connector
    - Async operations
    - Consumer groups
    - Partition management
    """
    
    def __init__(
        self,
        bootstrap_servers: Union[str, List[str]] = "localhost:9092",
        client_id: str = "agentic-copilot",
        security_protocol: str = "PLAINTEXT",
        sasl_mechanism: Optional[str] = None,
        sasl_username: Optional[str] = None,
        sasl_password: Optional[str] = None,
    ):
        if isinstance(bootstrap_servers, str):
            bootstrap_servers = bootstrap_servers.split(",")
        
        self.bootstrap_servers = bootstrap_servers
        self.client_id = client_id
        self.security_protocol = security_protocol
        self.sasl_mechanism = sasl_mechanism
        self.sasl_username = sasl_username
        self.sasl_password = sasl_password
        
        self._producer = None
        self._consumers: Dict[str, Any] = {}
        self._handlers: Dict[str, Callable] = {}
        self._consumer_tasks: Dict[str, asyncio.Task] = {}
        self._running = False
    
    async def connect(self) -> None:
        """Connect to Kafka."""
        try:
            from aiokafka import AIOKafkaProducer
            
            producer_config = {
                "bootstrap_servers": self.bootstrap_servers,
                "client_id": self.client_id,
                "value_serializer": lambda v: json.dumps(v).encode() if isinstance(v, (dict, list)) else str(v).encode(),
                "key_serializer": lambda k: k.encode() if k else None,
            }
            
            if self.security_protocol != "PLAINTEXT":
                producer_config["security_protocol"] = self.security_protocol
            
            if self.sasl_mechanism:
                producer_config["sasl_mechanism"] = self.sasl_mechanism
                producer_config["sasl_plain_username"] = self.sasl_username
                producer_config["sasl_plain_password"] = self.sasl_password
            
            self._producer = AIOKafkaProducer(**producer_config)
            await self._producer.start()
            
            self._running = True
            logger.info(f"Connected to Kafka: {self.bootstrap_servers}")
        
        except ImportError:
            logger.error("aiokafka not installed. Install with: pip install aiokafka")
            raise
        except Exception as e:
            logger.error(f"Failed to connect to Kafka: {e}")
            raise
    
    async def disconnect(self) -> None:
        """Disconnect from Kafka."""
        self._running = False
        
        # Stop consumers
        for task in self._consumer_tasks.values():
            task.cancel()
        
        for consumer in self._consumers.values():
            await consumer.stop()
        
        # Stop producer
        if self._producer:
            await self._producer.stop()
        
        logger.info("Disconnected from Kafka")
    
    async def publish(
        self,
        topic: str,
        message: Union[Message, Dict, str],
        key: Optional[str] = None,
    ) -> bool:
        """Publish a message to a topic."""
        if not self._producer:
            logger.error("Not connected to Kafka")
            return False
        
        try:
            if isinstance(message, Message):
                payload = message.payload
                key = message.key or key
                headers = [(k, v.encode()) for k, v in message.headers.items()]
            elif isinstance(message, dict):
                payload = message
                headers = None
            else:
                payload = str(message)
                headers = None
            
            await self._producer.send_and_wait(
                topic,
                value=payload,
                key=key,
                headers=headers,
            )
            
            logger.debug(f"Published message to {topic}")
            return True
        
        except Exception as e:
            logger.error(f"Failed to publish to {topic}: {e}")
            return False
    
    async def subscribe(
        self,
        topic: str,
        handler: Callable[[Message], None],
        group_id: Optional[str] = None,
    ) -> None:
        """Subscribe to a topic with a handler."""
        try:
            from aiokafka import AIOKafkaConsumer
            
            consumer_config = {
                "bootstrap_servers": self.bootstrap_servers,
                "group_id": group_id or f"{self.client_id}-{topic}",
                "auto_offset_reset": "latest",
                "value_deserializer": lambda v: json.loads(v.decode()) if v else None,
                "key_deserializer": lambda k: k.decode() if k else None,
            }
            
            if self.security_protocol != "PLAINTEXT":
                consumer_config["security_protocol"] = self.security_protocol
            
            if self.sasl_mechanism:
                consumer_config["sasl_mechanism"] = self.sasl_mechanism
                consumer_config["sasl_plain_username"] = self.sasl_username
                consumer_config["sasl_plain_password"] = self.sasl_password
            
            consumer = AIOKafkaConsumer(topic, **consumer_config)
            await consumer.start()
            
            self._consumers[topic] = consumer
            self._handlers[topic] = handler
            
            # Start consumer task
            task = asyncio.create_task(self._consume(topic))
            self._consumer_tasks[topic] = task
            
            logger.info(f"Subscribed to Kafka topic: {topic}")
        
        except Exception as e:
            logger.error(f"Failed to subscribe to {topic}: {e}")
            raise
    
    async def _consume(self, topic: str) -> None:
        """Consume messages from a topic."""
        consumer = self._consumers.get(topic)
        handler = self._handlers.get(topic)
        
        if not consumer or not handler:
            return
        
        try:
            async for msg in consumer:
                if not self._running:
                    break
                
                message = Message(
                    payload=msg.value,
                    topic=msg.topic,
                    key=msg.key,
                    headers={k: v.decode() for k, v in (msg.headers or [])},
                    timestamp=datetime.fromtimestamp(msg.timestamp / 1000),
                    partition=msg.partition,
                    offset=msg.offset,
                )
                
                try:
                    if asyncio.iscoroutinefunction(handler):
                        await handler(message)
                    else:
                        handler(message)
                except Exception as e:
                    logger.error(f"Handler error for {topic}: {e}")
        
        except asyncio.CancelledError:
            pass
        except Exception as e:
            logger.error(f"Consumer error for {topic}: {e}")
    
    async def unsubscribe(self, topic: str) -> None:
        """Unsubscribe from a topic."""
        if topic in self._consumer_tasks:
            self._consumer_tasks[topic].cancel()
            del self._consumer_tasks[topic]
        
        if topic in self._consumers:
            await self._consumers[topic].stop()
            del self._consumers[topic]
        
        self._handlers.pop(topic, None)
        
        logger.info(f"Unsubscribed from Kafka topic: {topic}")
    
    async def health_check(self) -> bool:
        """Check Kafka connectivity."""
        try:
            if self._producer:
                # Try to get metadata
                await asyncio.wait_for(
                    self._producer.client.force_metadata_update(),
                    timeout=5.0,
                )
                return True
        except:
            pass
        return False
    
    async def list_topics(self) -> List[str]:
        """List available topics."""
        if self._producer:
            await self._producer.client.force_metadata_update()
            return list(self._producer.client.cluster.topics())
        return []


class RabbitMQConnector(MessageQueueConnector):
    """
    RabbitMQ connector using aio-pika.
    
    Features:
    - Async operations
    - Exchange and queue management
    - Message acknowledgment
    - Durable queues
    """
    
    def __init__(
        self,
        host: str = "localhost",
        port: int = 5672,
        virtual_host: str = "/",
        username: str = "guest",
        password: str = "guest",
        ssl: bool = False,
    ):
        self.host = host
        self.port = port
        self.virtual_host = virtual_host
        self.username = username
        self.password = password
        self.ssl = ssl
        
        self._connection = None
        self._channel = None
        self._consumers: Dict[str, Any] = {}
        self._handlers: Dict[str, Callable] = {}
        self._running = False
    
    def _build_url(self) -> str:
        """Build AMQP URL."""
        protocol = "amqps" if self.ssl else "amqp"
        return f"{protocol}://{self.username}:{self.password}@{self.host}:{self.port}{self.virtual_host}"
    
    async def connect(self) -> None:
        """Connect to RabbitMQ."""
        try:
            import aio_pika
            
            self._connection = await aio_pika.connect_robust(self._build_url())
            self._channel = await self._connection.channel()
            
            self._running = True
            logger.info(f"Connected to RabbitMQ: {self.host}:{self.port}")
        
        except ImportError:
            logger.error("aio-pika not installed. Install with: pip install aio-pika")
            raise
        except Exception as e:
            logger.error(f"Failed to connect to RabbitMQ: {e}")
            raise
    
    async def disconnect(self) -> None:
        """Disconnect from RabbitMQ."""
        self._running = False
        
        # Cancel consumers
        for queue_name, consumer_tag in self._consumers.items():
            try:
                queue = await self._channel.get_queue(queue_name)
                await queue.cancel(consumer_tag)
            except:
                pass
        
        if self._channel:
            await self._channel.close()
        
        if self._connection:
            await self._connection.close()
        
        logger.info("Disconnected from RabbitMQ")
    
    async def publish(
        self,
        topic: str,
        message: Union[Message, Dict, str],
        key: Optional[str] = None,
        exchange: str = "",
    ) -> bool:
        """Publish a message to a queue or exchange."""
        if not self._channel:
            logger.error("Not connected to RabbitMQ")
            return False
        
        try:
            import aio_pika
            
            if isinstance(message, Message):
                body = json.dumps(message.payload).encode()
                headers = message.headers
            elif isinstance(message, dict):
                body = json.dumps(message).encode()
                headers = {}
            else:
                body = str(message).encode()
                headers = {}
            
            amqp_message = aio_pika.Message(
                body=body,
                headers=headers,
                delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
            )
            
            if exchange:
                # Publish to exchange with routing key
                ex = await self._channel.get_exchange(exchange)
                await ex.publish(amqp_message, routing_key=key or topic)
            else:
                # Publish directly to queue
                await self._channel.default_exchange.publish(
                    amqp_message,
                    routing_key=topic,
                )
            
            logger.debug(f"Published message to {topic}")
            return True
        
        except Exception as e:
            logger.error(f"Failed to publish to {topic}: {e}")
            return False
    
    async def subscribe(
        self,
        topic: str,
        handler: Callable[[Message], None],
        group_id: Optional[str] = None,
        durable: bool = True,
    ) -> None:
        """Subscribe to a queue with a handler."""
        if not self._channel:
            logger.error("Not connected to RabbitMQ")
            return
        
        try:
            import aio_pika
            
            # Declare queue
            queue = await self._channel.declare_queue(
                topic,
                durable=durable,
                auto_delete=False,
            )
            
            async def on_message(msg: aio_pika.IncomingMessage) -> None:
                async with msg.process():
                    try:
                        payload = json.loads(msg.body.decode())
                    except:
                        payload = msg.body.decode()
                    
                    message = Message(
                        payload=payload,
                        topic=topic,
                        headers=dict(msg.headers) if msg.headers else {},
                        timestamp=msg.timestamp or datetime.now(),
                    )
                    
                    try:
                        if asyncio.iscoroutinefunction(handler):
                            await handler(message)
                        else:
                            handler(message)
                    except Exception as e:
                        logger.error(f"Handler error for {topic}: {e}")
            
            consumer_tag = await queue.consume(on_message)
            self._consumers[topic] = consumer_tag
            self._handlers[topic] = handler
            
            logger.info(f"Subscribed to RabbitMQ queue: {topic}")
        
        except Exception as e:
            logger.error(f"Failed to subscribe to {topic}: {e}")
            raise
    
    async def unsubscribe(self, topic: str) -> None:
        """Unsubscribe from a queue."""
        if topic in self._consumers:
            try:
                queue = await self._channel.get_queue(topic)
                await queue.cancel(self._consumers[topic])
            except:
                pass
            
            del self._consumers[topic]
        
        self._handlers.pop(topic, None)
        
        logger.info(f"Unsubscribed from RabbitMQ queue: {topic}")
    
    async def health_check(self) -> bool:
        """Check RabbitMQ connectivity."""
        try:
            if self._connection and not self._connection.is_closed:
                return True
        except:
            pass
        return False
    
    async def declare_exchange(
        self,
        name: str,
        exchange_type: str = "topic",
        durable: bool = True,
    ) -> None:
        """Declare an exchange."""
        import aio_pika
        
        exchange_types = {
            "direct": aio_pika.ExchangeType.DIRECT,
            "topic": aio_pika.ExchangeType.TOPIC,
            "fanout": aio_pika.ExchangeType.FANOUT,
            "headers": aio_pika.ExchangeType.HEADERS,
        }
        
        await self._channel.declare_exchange(
            name,
            type=exchange_types.get(exchange_type, aio_pika.ExchangeType.TOPIC),
            durable=durable,
        )
    
    async def bind_queue(
        self,
        queue: str,
        exchange: str,
        routing_key: str,
    ) -> None:
        """Bind a queue to an exchange."""
        q = await self._channel.get_queue(queue)
        ex = await self._channel.get_exchange(exchange)
        await q.bind(ex, routing_key=routing_key)


# Event streaming for belief state updates

class BeliefEventStream:
    """
    Stream belief state events through message queue.
    """
    
    def __init__(
        self,
        connector: MessageQueueConnector,
        topic_prefix: str = "beliefs",
    ):
        self.connector = connector
        self.topic_prefix = topic_prefix
    
    async def publish_belief_created(self, belief: Dict) -> bool:
        """Publish belief creation event."""
        return await self.connector.publish(
            f"{self.topic_prefix}.created",
            Message(
                payload=belief,
                key=belief.get("belief_id"),
                headers={"event_type": "belief_created"},
            ),
        )
    
    async def publish_belief_updated(
        self,
        belief_id: str,
        changes: Dict,
    ) -> bool:
        """Publish belief update event."""
        return await self.connector.publish(
            f"{self.topic_prefix}.updated",
            Message(
                payload={"belief_id": belief_id, "changes": changes},
                key=belief_id,
                headers={"event_type": "belief_updated"},
            ),
        )
    
    async def publish_belief_invalidated(
        self,
        belief_id: str,
        reason: str,
    ) -> bool:
        """Publish belief invalidation event."""
        return await self.connector.publish(
            f"{self.topic_prefix}.invalidated",
            Message(
                payload={"belief_id": belief_id, "reason": reason},
                key=belief_id,
                headers={"event_type": "belief_invalidated"},
            ),
        )
    
    async def publish_document_event(
        self,
        document_id: str,
        event_type: str,
        content: Optional[str] = None,
    ) -> bool:
        """Publish document event."""
        return await self.connector.publish(
            f"{self.topic_prefix}.documents",
            Message(
                payload={
                    "document_id": document_id,
                    "event_type": event_type,
                    "content": content,
                    "timestamp": datetime.now().isoformat(),
                },
                key=document_id,
                headers={"event_type": f"document_{event_type}"},
            ),
        )
    
    async def subscribe_to_beliefs(
        self,
        handler: Callable[[Message], None],
        event_types: Optional[List[str]] = None,
    ) -> None:
        """Subscribe to belief events."""
        topics = event_types or ["created", "updated", "invalidated"]
        
        for event_type in topics:
            await self.connector.subscribe(
                f"{self.topic_prefix}.{event_type}",
                handler,
            )
    
    async def subscribe_to_documents(
        self,
        handler: Callable[[Message], None],
    ) -> None:
        """Subscribe to document events."""
        await self.connector.subscribe(
            f"{self.topic_prefix}.documents",
            handler,
        )

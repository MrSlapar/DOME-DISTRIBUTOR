"""Base network adapter for blockchain integration."""

import asyncio
from abc import ABC, abstractmethod
from datetime import datetime
from typing import Dict, Any, List, Optional, Callable
from dataclasses import dataclass

from dome_ied.models.event import Event
from dome_ied.models.network import NetworkPublicationResult
from dome_ied.utils.logging import get_network_logger

logger = get_network_logger()


class NetworkAdapterError(Exception):
    """Base exception for network adapter errors."""
    pass


class ConnectionError(NetworkAdapterError):
    """Connection related errors."""
    pass


class PublicationError(NetworkAdapterError):
    """Event publication errors."""
    pass


class RateLimitError(NetworkAdapterError):
    """Rate limit exceeded errors."""
    pass


@dataclass
class NetworkConfig:
    """Network configuration container."""
    
    name: str
    endpoint: str
    api_key: str
    max_connections: int = 5
    rate_limit: int = 1000  # requests per second
    timeout: int = 30
    retry_attempts: int = 3
    retry_delay: float = 1.0
    connection_pool_size: int = 10


class BaseNetworkAdapter(ABC):
    """Abstract base class for blockchain network adapters."""
    
    def __init__(self, config: NetworkConfig):
        self.config = config
        self.is_connected = False
        self.connection_pool: List[Any] = []
        self.rate_limiter = asyncio.Semaphore(config.rate_limit)
        self._connection_lock = asyncio.Lock()
        self._stats = {
            "connections_created": 0,
            "events_published": 0,
            "events_failed": 0,
            "last_connected": None,
            "errors": []
        }
    
    @abstractmethod
    async def connect(self) -> None:
        """Establish connection to the blockchain network."""
        pass
    
    @abstractmethod
    async def disconnect(self) -> None:
        """Close connection to the blockchain network."""
        pass
    
    @abstractmethod
    async def publish_event(self, event: Event) -> NetworkPublicationResult:
        """Publish event to the blockchain network."""
        pass
    
    @abstractmethod
    async def subscribe_to_events(self, 
                                  callback: Callable[[Event], None],
                                  filters: Optional[Dict[str, Any]] = None) -> str:
        """Subscribe to events from the blockchain network."""
        pass
    
    @abstractmethod
    async def unsubscribe_from_events(self, subscription_id: str) -> None:
        """Unsubscribe from blockchain events."""
        pass
    
    @abstractmethod
    async def health_check(self) -> bool:
        """Check if the network connection is healthy."""
        pass
    
    async def get_connection(self) -> Any:
        """Get connection from pool or create new one."""
        async with self._connection_lock:
            if not self.connection_pool:
                await self._create_connection()
            
            if self.connection_pool:
                return self.connection_pool.pop()
            
            raise ConnectionError(f"Unable to create connection to {self.config.name}")
    
    async def return_connection(self, connection: Any) -> None:
        """Return connection to pool."""
        async with self._connection_lock:
            if len(self.connection_pool) < self.config.connection_pool_size:
                self.connection_pool.append(connection)
            else:
                # Pool is full, close the connection
                await self._close_connection(connection)
    
    @abstractmethod
    async def _create_connection(self) -> Any:
        """Create a new connection instance."""
        pass
    
    @abstractmethod
    async def _close_connection(self, connection: Any) -> None:
        """Close a connection instance."""
        pass
    
    async def _with_rate_limit(self, func, *args, **kwargs):
        """Execute function with rate limiting."""
        async with self.rate_limiter:
            return await func(*args, **kwargs)
    
    async def _retry_on_failure(self, func, *args, **kwargs):
        """Retry function on failure with exponential backoff."""
        last_exception = None
        
        for attempt in range(self.config.retry_attempts):
            try:
                return await func(*args, **kwargs)
            except Exception as e:
                last_exception = e
                self._stats["errors"].append({
                    "timestamp": datetime.utcnow().isoformat(),
                    "error": str(e),
                    "attempt": attempt + 1
                })
                
                if attempt < self.config.retry_attempts - 1:
                    delay = self.config.retry_delay * (2 ** attempt)
                    logger.warning(
                        "Operation failed, retrying",
                        network=self.config.name,
                        attempt=attempt + 1,
                        delay=delay,
                        error=str(e)
                    )
                    await asyncio.sleep(delay)
                else:
                    logger.error(
                        "Operation failed after all retries",
                        network=self.config.name,
                        attempts=self.config.retry_attempts,
                        error=str(e)
                    )
        
        raise last_exception
    
    def get_stats(self) -> Dict[str, Any]:
        """Get adapter statistics."""
        return {
            "network": self.config.name,
            "is_connected": self.is_connected,
            "connection_pool_size": len(self.connection_pool),
            "max_connections": self.config.max_connections,
            "rate_limit": self.config.rate_limit,
            **self._stats
        }
    
    def _update_stats(self, operation: str, success: bool = True) -> None:
        """Update adapter statistics."""
        if operation == "publish_event":
            if success:
                self._stats["events_published"] += 1
            else:
                self._stats["events_failed"] += 1
        elif operation == "connect":
            if success:
                self._stats["connections_created"] += 1
                self._stats["last_connected"] = datetime.utcnow().isoformat()
    
    async def __aenter__(self):
        """Async context manager entry."""
        await self.connect()
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        await self.disconnect()
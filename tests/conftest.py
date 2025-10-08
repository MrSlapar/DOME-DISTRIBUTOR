"""Pytest configuration and fixtures for DOME IED tests."""

import asyncio
import pytest
from typing import AsyncGenerator, Generator
from unittest.mock import AsyncMock, MagicMock

from fastapi.testclient import TestClient
from httpx import AsyncClient

from dome_ied.api.main import create_app
from dome_ied.config.settings import Settings
from dome_ied.cache.redis_client import RedisClient
from dome_ied.cache.manager import CacheManager


@pytest.fixture(scope="session")
def event_loop() -> Generator[asyncio.AbstractEventLoop, None, None]:
    """Create an instance of the default event loop for the test session."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest.fixture
def test_settings() -> Settings:
    """Create test settings with safe defaults."""
    return Settings(
        environment="test",
        debug=True,
        jwt_secret_key="test_jwt_secret_key_at_least_32_characters_long",
        admin_api_key="test_admin_api_key",
        redis_host_1="localhost",
        redis_host_2="localhost", 
        redis_host_3="localhost",
        redis_password="test_password",
        tolar_endpoint="ws://localhost:8545",
        tolar_api_key="test_tolar_key",
        alastria_endpoint="http://localhost:8546",
        alastria_api_key="test_alastria_key"
    )


@pytest.fixture
def mock_redis_client() -> AsyncMock:
    """Create a mock Redis client for testing."""
    mock_client = AsyncMock(spec=RedisClient)
    mock_cluster = AsyncMock()
    
    # Setup common Redis operations
    mock_cluster.ping.return_value = True
    mock_cluster.sismember.return_value = False
    mock_cluster.sadd.return_value = 1
    mock_cluster.expire.return_value = True
    mock_cluster.hgetall.return_value = {}
    mock_cluster.hset.return_value = True
    mock_cluster.hdel.return_value = 1
    mock_cluster.keys.return_value = []
    mock_cluster.delete.return_value = 0
    mock_cluster.flushall.return_value = True
    
    mock_client.get_client.return_value = mock_cluster
    mock_client.health_check.return_value = True
    mock_client.get_cluster_info.return_value = {
        "cluster_state": "ok",
        "cluster_size": 3,
        "cluster_known_nodes": 3,
        "used_memory_human": "256MB",
        "connected_clients": 10,
        "operations_per_sec": 100,
        "keyspace_hits": 1000,
        "keyspace_misses": 50
    }
    
    return mock_client


@pytest.fixture
def mock_cache_manager(mock_redis_client: AsyncMock) -> CacheManager:
    """Create a cache manager with mocked Redis client."""
    return CacheManager(mock_redis_client)


@pytest.fixture
def test_app(test_settings: Settings) -> Generator[TestClient, None, None]:
    """Create a test FastAPI application."""
    app = create_app()
    
    # Override settings for testing
    app.dependency_overrides = {}
    
    with TestClient(app) as client:
        yield client


@pytest.fixture
async def async_test_client(test_settings: Settings) -> AsyncGenerator[AsyncClient, None]:
    """Create an async test client for FastAPI application."""
    app = create_app()
    
    async with AsyncClient(app=app, base_url="http://test") as client:
        yield client


@pytest.fixture
def sample_event_data() -> dict:
    """Create sample event data for testing."""
    return {
        "eventType": "dome_event",
        "payload": {
            "message": "Test event message",
            "data": {"key1": "value1", "key2": "value2"}
        },
        "metadata": {
            "source": "test_source",
            "timestamp": "2024-01-01T00:00:00Z",
            "version": "1.0",
            "correlationId": "test-correlation-123"
        },
        "env": "test"
    }


@pytest.fixture
def sample_subscription_data() -> dict:
    """Create sample subscription data for testing."""
    return {
        "filters": {
            "eventTypes": ["dome_event"],
            "sources": ["test_source"],
            "networks": ["tolar_hashnet", "alastria"]
        },
        "deliveryMethod": "websocket",
        "metadata": {"description": "Test subscription"}
    }


@pytest.fixture
def jwt_token() -> str:
    """Create a sample JWT token for testing."""
    # This would normally be generated with proper JWT library
    # For testing, we use a mock token
    return "Bearer test.jwt.token"


@pytest.fixture
def auth_headers(jwt_token: str) -> dict:
    """Create authentication headers for testing."""
    return {"Authorization": jwt_token}


class AsyncIteratorMock:
    """Mock for async iterators."""
    
    def __init__(self, items):
        self.items = iter(items)
    
    def __aiter__(self):
        return self
    
    async def __anext__(self):
        try:
            return next(self.items)
        except StopIteration:
            raise StopAsyncIteration


@pytest.fixture
def async_iterator_mock():
    """Factory for creating async iterator mocks."""
    return AsyncIteratorMock


# Test markers
pytestmark = [
    pytest.mark.asyncio
]
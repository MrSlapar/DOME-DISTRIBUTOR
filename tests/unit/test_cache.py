"""Unit tests for cache manager."""

from datetime import datetime
from unittest.mock import AsyncMock
import pytest

from dome_ied.cache.manager import CacheManager
from dome_ied.models.subscription import Subscription, SubscriptionFilters, SubscriptionStatus


class TestCacheManager:
    """Test CacheManager functionality."""
    
    @pytest.fixture
    def cache_manager(self, mock_redis_client):
        """Create CacheManager with mocked Redis client."""
        return CacheManager(mock_redis_client, event_ttl=3600)
    
    async def test_is_event_published_not_published(self, cache_manager, mock_redis_client):
        """Test checking if event is published when it's not."""
        # Setup mock
        redis_mock = await mock_redis_client.get_client()
        redis_mock.sismember.return_value = False
        
        # Test
        result = await cache_manager.is_event_published("test-event-id", "tolar_hashnet")
        
        # Assert
        assert result is False
        redis_mock.sismember.assert_called_once_with("events:published:tolar_hashnet", "test-event-id")
    
    async def test_is_event_published_already_published(self, cache_manager, mock_redis_client):
        """Test checking if event is published when it is."""
        # Setup mock
        redis_mock = await mock_redis_client.get_client()
        redis_mock.sismember.return_value = True
        
        # Test
        result = await cache_manager.is_event_published("test-event-id", "tolar_hashnet")
        
        # Assert
        assert result is True
        redis_mock.sismember.assert_called_once_with("events:published:tolar_hashnet", "test-event-id")
    
    async def test_mark_event_published(self, cache_manager, mock_redis_client):
        """Test marking event as published."""
        # Setup mock
        redis_mock = await mock_redis_client.get_client()
        redis_mock.hgetall.return_value = {"networks": "[]"}
        
        # Test
        await cache_manager.mark_event_published("test-event-id", "tolar_hashnet")
        
        # Assert
        redis_mock.sadd.assert_called_once_with("events:published:tolar_hashnet", "test-event-id")
        redis_mock.expire.assert_called()
        redis_mock.hset.assert_called()
    
    async def test_is_event_notified(self, cache_manager, mock_redis_client):
        """Test checking if event has been notified."""
        # Setup mock
        redis_mock = await mock_redis_client.get_client()
        redis_mock.sismember.return_value = False
        
        # Test
        result = await cache_manager.is_event_notified("test-event-id")
        
        # Assert
        assert result is False
        redis_mock.sismember.assert_called_once_with("events:notified", "test-event-id")
    
    async def test_mark_event_notified(self, cache_manager, mock_redis_client):
        """Test marking event as notified."""
        # Setup mock
        redis_mock = await mock_redis_client.get_client()
        
        # Test
        await cache_manager.mark_event_notified("test-event-id")
        
        # Assert
        redis_mock.sadd.assert_called_once_with("events:notified", "test-event-id")
        redis_mock.expire.assert_called_once_with("events:notified", 3600)
    
    async def test_get_unpublished_networks(self, cache_manager, mock_redis_client):
        """Test getting unpublished networks for an event."""
        # Setup mock - event is published to tolar_hashnet but not alastria
        redis_mock = await mock_redis_client.get_client()
        
        def mock_sismember(key, member):
            if key == "events:published:tolar_hashnet":
                return True
            elif key == "events:published:alastria":
                return False
            return False
        
        redis_mock.sismember.side_effect = mock_sismember
        
        # Test
        unpublished = await cache_manager.get_unpublished_networks(
            "test-event-id", 
            ["tolar_hashnet", "alastria"]
        )
        
        # Assert
        assert unpublished == ["alastria"]
    
    async def test_add_subscription(self, cache_manager, mock_redis_client):
        """Test adding subscription to cache."""
        # Setup
        redis_mock = await mock_redis_client.get_client()
        
        filters = SubscriptionFilters(event_types=["dome_event"])
        subscription = Subscription(
            subscription_id="sub-123",
            user_id="user-456",
            filters=filters,
            delivery_method="websocket",
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow()
        )
        
        # Test
        await cache_manager.add_subscription(subscription)
        
        # Assert
        redis_mock.hset.assert_called_once()
        call_args = redis_mock.hset.call_args
        assert call_args[0][0] == "subscriptions:active"
        assert call_args[0][1] == "sub-123"
    
    async def test_remove_subscription(self, cache_manager, mock_redis_client):
        """Test removing subscription from cache."""
        # Setup
        redis_mock = await mock_redis_client.get_client()
        
        # Test
        await cache_manager.remove_subscription("sub-123")
        
        # Assert
        redis_mock.hdel.assert_called_once_with("subscriptions:active", "sub-123")
    
    async def test_get_active_subscriptions(self, cache_manager, mock_redis_client):
        """Test getting active subscriptions."""
        # Setup mock
        redis_mock = await mock_redis_client.get_client()
        
        # Create valid subscription JSON
        filters = SubscriptionFilters(event_types=["dome_event"])
        subscription = Subscription(
            subscription_id="sub-123",
            user_id="user-456",
            filters=filters,
            delivery_method="websocket",
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow()
        )
        
        redis_mock.hgetall.return_value = {
            "sub-123": subscription.model_dump_json()
        }
        
        # Test
        subscriptions = await cache_manager.get_active_subscriptions()
        
        # Assert
        assert len(subscriptions) == 1
        assert subscriptions[0].subscription_id == "sub-123"
        assert subscriptions[0].user_id == "user-456"
    
    async def test_get_cache_stats(self, cache_manager, mock_redis_client):
        """Test getting cache statistics."""
        # Test
        stats = await cache_manager.get_cache_stats()
        
        # Assert
        assert "connected_clients" in stats
        assert "used_memory" in stats
        assert "hit_rate_percent" in stats
        assert "operations_per_sec" in stats
        
        # Check hit rate calculation
        expected_hit_rate = (1000 / (1000 + 50)) * 100  # hits / (hits + misses) * 100
        assert stats["hit_rate_percent"] == round(expected_hit_rate, 2)
    
    async def test_update_network_config(self, cache_manager, mock_redis_client):
        """Test updating network configuration."""
        # Setup
        redis_mock = await mock_redis_client.get_client()
        
        config = {
            "endpoint": "wss://test.example.com",
            "max_connections": 10,
            "rate_limit": 1000,
            "status": "active"
        }
        
        # Test
        await cache_manager.update_network_config("tolar_hashnet", config)
        
        # Assert
        redis_mock.hset.assert_called_once()
        call_args = redis_mock.hset.call_args
        assert call_args[0][0] == "network:config:tolar_hashnet"
        
        config_data = call_args[1]["mapping"]
        assert config_data["endpoint"] == "wss://test.example.com"
        assert config_data["max_connections"] == "10"
    
    async def test_get_network_config(self, cache_manager, mock_redis_client):
        """Test getting network configuration."""
        # Setup mock
        redis_mock = await mock_redis_client.get_client()
        redis_mock.hgetall.return_value = {
            "endpoint": "wss://test.example.com",
            "max_connections": "10",
            "rate_limit": "1000",
            "status": "active"
        }
        
        # Test
        config = await cache_manager.get_network_config("tolar_hashnet")
        
        # Assert
        assert config is not None
        assert config["endpoint"] == "wss://test.example.com"
        assert config["max_connections"] == 10  # Should be converted to int
        assert config["rate_limit"] == 1000     # Should be converted to int
        assert config["status"] == "active"
    
    async def test_flush_cache_with_pattern(self, cache_manager, mock_redis_client):
        """Test flushing cache with pattern."""
        # Setup mock
        redis_mock = await mock_redis_client.get_client()
        redis_mock.keys.return_value = ["events:published:network1", "events:published:network2"]
        redis_mock.delete.return_value = 2
        
        # Test
        deleted_count = await cache_manager.flush_cache("events:published:*")
        
        # Assert
        assert deleted_count == 2
        redis_mock.keys.assert_called_once_with("events:published:*")
        redis_mock.delete.assert_called_once()
    
    async def test_flush_cache_full(self, cache_manager, mock_redis_client):
        """Test full cache flush."""
        # Setup mock
        redis_mock = await mock_redis_client.get_client()
        
        # Test
        result = await cache_manager.flush_cache()
        
        # Assert
        assert result == -1  # Indicates full flush
        redis_mock.flushall.assert_called_once()


class TestCacheManagerErrorHandling:
    """Test error handling in CacheManager."""
    
    @pytest.fixture
    def failing_redis_client(self):
        """Create a Redis client that always fails."""
        mock_client = AsyncMock()
        mock_cluster = AsyncMock()
        
        # Make all operations raise exceptions
        mock_cluster.sismember.side_effect = Exception("Redis connection error")
        mock_cluster.sadd.side_effect = Exception("Redis connection error")
        mock_cluster.hgetall.side_effect = Exception("Redis connection error")
        
        mock_client.get_client.return_value = mock_cluster
        return mock_client
    
    async def test_is_event_published_with_redis_error(self, failing_redis_client):
        """Test is_event_published when Redis fails."""
        cache_manager = CacheManager(failing_redis_client)
        
        # Should return False when Redis fails (fail-safe)
        result = await cache_manager.is_event_published("test-event-id", "tolar_hashnet")
        assert result is False
    
    async def test_get_active_subscriptions_with_redis_error(self, failing_redis_client):
        """Test get_active_subscriptions when Redis fails."""
        cache_manager = CacheManager(failing_redis_client)
        
        # Should return empty list when Redis fails
        subscriptions = await cache_manager.get_active_subscriptions()
        assert subscriptions == []
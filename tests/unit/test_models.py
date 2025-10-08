"""Unit tests for DOME IED data models."""

from datetime import datetime
import pytest

from dome_ied.models.event import Event, EventType, EventStatus, EventMetadata
from dome_ied.models.network import NetworkPublicationResult, PublicationResult
from dome_ied.models.subscription import Subscription, SubscriptionFilters, SubscriptionStatus


class TestEventModels:
    """Test event-related models."""
    
    def test_event_metadata_creation(self):
        """Test EventMetadata model creation."""
        metadata = EventMetadata(
            source="test_source",
            timestamp=datetime.utcnow(),
            version="1.0",
            correlation_id="test-123"
        )
        
        assert metadata.source == "test_source"
        assert metadata.version == "1.0"
        assert metadata.correlation_id == "test-123"
    
    def test_event_creation(self):
        """Test Event model creation."""
        metadata = EventMetadata(
            source="test_source",
            timestamp=datetime.utcnow()
        )
        
        event = Event(
            global_id="test-global-id",
            event_type=EventType.DOME_EVENT,
            payload={"key": "value"},
            metadata=metadata,
            env="test"
        )
        
        assert event.global_id == "test-global-id"
        assert event.event_type == EventType.DOME_EVENT
        assert event.payload == {"key": "value"}
        assert event.env == "test"
    
    def test_event_serialization(self):
        """Test Event model JSON serialization."""
        metadata = EventMetadata(
            source="test_source",
            timestamp=datetime.utcnow()
        )
        
        event = Event(
            global_id="test-global-id",
            event_type=EventType.DOME_EVENT,
            payload={"key": "value"},
            metadata=metadata,
            env="test"
        )
        
        json_data = event.model_dump_json()
        assert "global_id" in json_data
        assert "event_type" in json_data
        assert "payload" in json_data


class TestNetworkModels:
    """Test network-related models."""
    
    def test_network_publication_result(self):
        """Test NetworkPublicationResult model."""
        result = NetworkPublicationResult(
            network="tolar_hashnet",
            status=EventStatus.PUBLISHED,
            transaction_id="0x123abc",
            block_number=12345,
            timestamp=datetime.utcnow(),
            latency=150.5
        )
        
        assert result.network == "tolar_hashnet"
        assert result.status == EventStatus.PUBLISHED
        assert result.transaction_id == "0x123abc"
        assert result.block_number == 12345
        assert result.latency == 150.5
    
    def test_publication_result(self):
        """Test PublicationResult model."""
        network_result = NetworkPublicationResult(
            network="tolar_hashnet",
            status=EventStatus.PUBLISHED,
            timestamp=datetime.utcnow(),
            latency=150.5
        )
        
        result = PublicationResult(
            success=True,
            global_id="test-global-id",
            results=[network_result],
            published_at=datetime.utcnow(),
            total_latency=150.5
        )
        
        assert result.success is True
        assert result.global_id == "test-global-id"
        assert len(result.results) == 1
        assert result.total_latency == 150.5


class TestSubscriptionModels:
    """Test subscription-related models."""
    
    def test_subscription_filters(self):
        """Test SubscriptionFilters model."""
        filters = SubscriptionFilters(
            event_types=["dome_event"],
            sources=["test_source"],
            networks=["tolar_hashnet", "alastria"],
            custom_filters={"key": "value"}
        )
        
        assert filters.event_types == ["dome_event"]
        assert filters.sources == ["test_source"]
        assert filters.networks == ["tolar_hashnet", "alastria"]
        assert filters.custom_filters == {"key": "value"}
    
    def test_subscription_creation(self):
        """Test Subscription model creation."""
        filters = SubscriptionFilters(
            event_types=["dome_event"],
            sources=["test_source"]
        )
        
        subscription = Subscription(
            subscription_id="sub-123",
            user_id="user-456",
            filters=filters,
            delivery_method="websocket",
            status=SubscriptionStatus.ACTIVE,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow()
        )
        
        assert subscription.subscription_id == "sub-123"
        assert subscription.user_id == "user-456"
        assert subscription.delivery_method == "websocket"
        assert subscription.status == SubscriptionStatus.ACTIVE
        assert subscription.events_delivered == 0  # default value
    
    def test_subscription_serialization(self):
        """Test Subscription JSON serialization."""
        filters = SubscriptionFilters(event_types=["dome_event"])
        
        subscription = Subscription(
            subscription_id="sub-123",
            user_id="user-456",
            filters=filters,
            delivery_method="websocket",
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow()
        )
        
        json_data = subscription.model_dump_json()
        assert "subscription_id" in json_data
        assert "filters" in json_data
        assert "delivery_method" in json_data


class TestModelValidation:
    """Test model validation and error handling."""
    
    def test_event_missing_required_fields(self):
        """Test Event model validation with missing fields."""
        with pytest.raises(Exception):  # Pydantic validation error
            Event(
                # Missing required fields
                event_type=EventType.DOME_EVENT,
                payload={}
            )
    
    def test_invalid_event_type(self):
        """Test Event model with invalid event type."""
        with pytest.raises(Exception):  # Pydantic validation error
            Event(
                global_id="test-id",
                event_type="invalid_type",  # Not a valid EventType enum
                payload={},
                metadata=EventMetadata(
                    source="test",
                    timestamp=datetime.utcnow()
                ),
                env="test"
            )
    
    def test_invalid_subscription_status(self):
        """Test Subscription model with invalid status."""
        filters = SubscriptionFilters()
        
        with pytest.raises(Exception):  # Pydantic validation error
            Subscription(
                subscription_id="sub-123",
                user_id="user-456",
                filters=filters,
                delivery_method="websocket",
                status="invalid_status",  # Not a valid SubscriptionStatus enum
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow()
            )
"""Unit tests for API endpoints."""

import json
from unittest.mock import patch, AsyncMock
import pytest
from fastapi.testclient import TestClient


class TestHealthEndpoints:
    """Test health check endpoints."""
    
    def test_health_check(self, test_app: TestClient):
        """Test basic health check endpoint."""
        response = test_app.get("/api/v1/health")
        
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert "timestamp" in data
        assert data["service"] == "dome-ied"
        assert data["version"] == "1.0.0"
    
    def test_detailed_health_check(self, test_app: TestClient):
        """Test detailed health check endpoint."""
        response = test_app.get("/api/v1/health/detailed")
        
        assert response.status_code == 200
        data = response.json()
        assert data["status"] in ["healthy", "degraded", "unhealthy"]
        assert "components" in data
        assert "metrics" in data
        assert "environment" in data
    
    def test_readiness_check(self, test_app: TestClient):
        """Test readiness probe endpoint."""
        response = test_app.get("/api/v1/health/readiness")
        
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ready"
    
    def test_liveness_check(self, test_app: TestClient):
        """Test liveness probe endpoint."""
        response = test_app.get("/api/v1/health/liveness")
        
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "alive"


class TestEventEndpoints:
    """Test event-related endpoints."""
    
    def test_publish_event_success(self, test_app: TestClient, sample_event_data: dict, auth_headers: dict):
        """Test successful event publication."""
        response = test_app.post(
            "/api/v1/events/publish",
            json=sample_event_data,
            headers=auth_headers
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert "globalId" in data
        assert "results" in data
        assert len(data["results"]) == 2  # Two networks: Tolar and Alastria
        assert "publishedAt" in data
        assert "totalLatency" in data
    
    def test_publish_event_without_auth(self, test_app: TestClient, sample_event_data: dict):
        """Test event publication without authentication."""
        response = test_app.post(
            "/api/v1/events/publish",
            json=sample_event_data
        )
        
        # Should require authentication
        assert response.status_code == 403
    
    def test_publish_event_invalid_data(self, test_app: TestClient, auth_headers: dict):
        """Test event publication with invalid data."""
        invalid_data = {"invalid": "data"}
        
        response = test_app.post(
            "/api/v1/events/publish",
            json=invalid_data,
            headers=auth_headers
        )
        
        # Should return error for invalid data structure
        assert response.status_code in [400, 422, 500]
    
    def test_replicate_event(self, test_app: TestClient, sample_event_data: dict, auth_headers: dict):
        """Test event replication endpoint."""
        response = test_app.post(
            "/api/v1/events/replicate",
            json=sample_event_data,
            headers=auth_headers
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert "target_networks" in data
        assert "timestamp" in data
    
    def test_get_event_status(self, test_app: TestClient, auth_headers: dict):
        """Test getting event status."""
        global_id = "test-global-id-123"
        
        response = test_app.get(
            f"/api/v1/events/{global_id}/status",
            headers=auth_headers
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["global_id"] == global_id
        assert "status" in data
        assert "networks" in data
        assert "replication_count" in data


class TestSubscriptionEndpoints:
    """Test subscription-related endpoints."""
    
    def test_create_websocket_subscription(self, test_app: TestClient, auth_headers: dict):
        """Test creating a WebSocket subscription."""
        subscription_data = {
            "filters": {
                "eventTypes": ["dome_event"],
                "sources": ["test_source"]
            },
            "deliveryMethod": "websocket"
        }
        
        response = test_app.post(
            "/api/v1/subscriptions",
            json=subscription_data,
            headers=auth_headers
        )
        
        assert response.status_code == 200
        data = response.json()
        assert "subscriptionId" in data
        assert data["status"] == "active"
        assert "websocketUrl" in data
        assert "createdAt" in data
    
    def test_create_webhook_subscription(self, test_app: TestClient, auth_headers: dict):
        """Test creating a webhook subscription."""
        subscription_data = {
            "filters": {
                "eventTypes": ["dome_event"]
            },
            "deliveryMethod": "webhook",
            "webhookUrl": "https://example.com/webhook"
        }
        
        response = test_app.post(
            "/api/v1/subscriptions",
            json=subscription_data,
            headers=auth_headers
        )
        
        assert response.status_code == 200
        data = response.json()
        assert "subscriptionId" in data
        assert data["status"] == "active"
        # WebSocket URL should not be present for webhook subscriptions
        assert data.get("websocketUrl") is None
    
    def test_get_subscription(self, test_app: TestClient, auth_headers: dict):
        """Test getting subscription details."""
        subscription_id = "test-subscription-123"
        
        response = test_app.get(
            f"/api/v1/subscriptions/{subscription_id}",
            headers=auth_headers
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["subscriptionId"] == subscription_id
        assert "status" in data
        assert "filters" in data
        assert "statistics" in data
    
    def test_cancel_subscription(self, test_app: TestClient, auth_headers: dict):
        """Test cancelling a subscription."""
        subscription_id = "test-subscription-123"
        
        response = test_app.delete(
            f"/api/v1/subscriptions/{subscription_id}",
            headers=auth_headers
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["subscriptionId"] == subscription_id
        assert "cancelledAt" in data
    
    def test_list_subscriptions(self, test_app: TestClient, auth_headers: dict):
        """Test listing user subscriptions."""
        response = test_app.get(
            "/api/v1/subscriptions",
            headers=auth_headers
        )
        
        assert response.status_code == 200
        data = response.json()
        assert "subscriptions" in data
        assert "total" in data
        assert "limit" in data
        assert "offset" in data
    
    def test_list_subscriptions_with_filters(self, test_app: TestClient, auth_headers: dict):
        """Test listing subscriptions with status filter."""
        response = test_app.get(
            "/api/v1/subscriptions?status=active&limit=10",
            headers=auth_headers
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["limit"] == 10


class TestAdminEndpoints:
    """Test administrative endpoints."""
    
    def test_get_networks_status(self, test_app: TestClient, auth_headers: dict):
        """Test getting networks status."""
        response = test_app.get(
            "/api/v1/admin/networks/status",
            headers=auth_headers
        )
        
        assert response.status_code == 200
        data = response.json()
        assert "networks" in data
        assert "timestamp" in data
        
        # Check network data structure
        networks = data["networks"]
        assert len(networks) == 2  # Tolar and Alastria
        
        for network in networks:
            assert "name" in network
            assert "status" in network
            assert "lastBlockNumber" in network
            assert "currentTPS" in network
            assert "connections" in network
    
    def test_get_cache_stats(self, test_app: TestClient, auth_headers: dict):
        """Test getting cache statistics."""
        response = test_app.get(
            "/api/v1/admin/cache/stats",
            headers=auth_headers
        )
        
        assert response.status_code == 200
        data = response.json()
        assert "connected_clients" in data
        assert "used_memory" in data
        assert "hit_rate" in data
        assert "cluster_nodes" in data
    
    def test_get_performance_metrics(self, test_app: TestClient, auth_headers: dict):
        """Test getting performance metrics."""
        response = test_app.get(
            "/api/v1/admin/metrics/performance",
            headers=auth_headers
        )
        
        assert response.status_code == 200
        data = response.json()
        assert "events" in data
        assert "performance" in data
        assert "networks" in data
        assert "duration" in data
    
    def test_restart_network_adapter(self, test_app: TestClient, auth_headers: dict):
        """Test restarting a network adapter."""
        response = test_app.post(
            "/api/v1/admin/networks/tolar_hashnet/restart",
            headers=auth_headers
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["network"] == "tolar_hashnet"
        assert "restartedAt" in data
    
    def test_restart_invalid_network(self, test_app: TestClient, auth_headers: dict):
        """Test restarting an invalid network adapter."""
        response = test_app.post(
            "/api/v1/admin/networks/invalid_network/restart",
            headers=auth_headers
        )
        
        assert response.status_code == 404
        data = response.json()
        assert "Unknown network" in data["detail"]
    
    def test_flush_cache(self, test_app: TestClient, auth_headers: dict):
        """Test flushing cache."""
        response = test_app.post(
            "/api/v1/admin/cache/flush",
            headers=auth_headers
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert "keys_deleted" in data
        assert "flushedAt" in data
    
    def test_get_subscriptions_overview(self, test_app: TestClient, auth_headers: dict):
        """Test getting subscriptions overview."""
        response = test_app.get(
            "/api/v1/admin/subscriptions/overview",
            headers=auth_headers
        )
        
        assert response.status_code == 200
        data = response.json()
        assert "total_subscriptions" in data
        assert "active_subscriptions" in data
        assert "websocket_connections" in data
        assert "webhook_subscriptions" in data
        assert "top_users" in data


class TestMetricsAndRoot:
    """Test metrics and root endpoints."""
    
    def test_metrics_endpoint(self, test_app: TestClient):
        """Test Prometheus metrics endpoint."""
        response = test_app.get("/metrics")
        
        assert response.status_code == 200
        # Prometheus metrics should be in plain text format
        assert "text/plain" in response.headers.get("content-type", "")
    
    def test_root_endpoint(self, test_app: TestClient):
        """Test root endpoint."""
        response = test_app.get("/")
        
        assert response.status_code == 200
        data = response.json()
        assert data["name"] == "DOME Interchain Event Distributor"
        assert data["version"] == "1.0.0"
        assert data["status"] == "running"
        assert "environment" in data


class TestErrorHandling:
    """Test error handling in API endpoints."""
    
    def test_404_endpoint(self, test_app: TestClient):
        """Test non-existent endpoint returns 404."""
        response = test_app.get("/api/v1/nonexistent")
        
        assert response.status_code == 404
    
    def test_method_not_allowed(self, test_app: TestClient):
        """Test method not allowed returns 405."""
        response = test_app.put("/api/v1/health")  # PUT not allowed on health endpoint
        
        assert response.status_code == 405
    
    @patch('dome_ied.api.routes.events.logger')
    def test_internal_server_error_handling(self, mock_logger, test_app: TestClient, auth_headers: dict):
        """Test internal server error handling."""
        # This test would require mocking internal services to raise exceptions
        # For now, we just test that the endpoint exists and handles auth
        response = test_app.post(
            "/api/v1/events/publish",
            json={"invalid": "data"},
            headers=auth_headers
        )
        
        # Should handle the error gracefully (not crash)
        assert response.status_code in [400, 422, 500]
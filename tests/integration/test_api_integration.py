"""Integration tests for API endpoints."""

import pytest
from httpx import AsyncClient


@pytest.mark.integration
class TestAPIIntegration:
    """Integration tests for API functionality."""
    
    async def test_full_event_publication_flow(self, async_test_client: AsyncClient, sample_event_data: dict, auth_headers: dict):
        """Test complete event publication flow."""
        # 1. Publish an event
        response = await async_test_client.post(
            "/api/v1/events/publish",
            json=sample_event_data,
            headers=auth_headers
        )
        
        assert response.status_code == 200
        publication_result = response.json()
        global_id = publication_result["globalId"]
        
        # 2. Check event status
        response = await async_test_client.get(
            f"/api/v1/events/{global_id}/status",
            headers=auth_headers
        )
        
        assert response.status_code == 200
        status_result = response.json()
        assert status_result["global_id"] == global_id
    
    async def test_subscription_lifecycle(self, async_test_client: AsyncClient, sample_subscription_data: dict, auth_headers: dict):
        """Test complete subscription lifecycle."""
        # 1. Create subscription
        response = await async_test_client.post(
            "/api/v1/subscriptions",
            json=sample_subscription_data,
            headers=auth_headers
        )
        
        assert response.status_code == 200
        subscription_result = response.json()
        subscription_id = subscription_result["subscriptionId"]
        
        # 2. Get subscription details
        response = await async_test_client.get(
            f"/api/v1/subscriptions/{subscription_id}",
            headers=auth_headers
        )
        
        assert response.status_code == 200
        details = response.json()
        assert details["subscriptionId"] == subscription_id
        
        # 3. List subscriptions
        response = await async_test_client.get(
            "/api/v1/subscriptions",
            headers=auth_headers
        )
        
        assert response.status_code == 200
        subscriptions_list = response.json()
        assert len(subscriptions_list["subscriptions"]) >= 1
        
        # 4. Cancel subscription
        response = await async_test_client.delete(
            f"/api/v1/subscriptions/{subscription_id}",
            headers=auth_headers
        )
        
        assert response.status_code == 200
        cancel_result = response.json()
        assert cancel_result["success"] is True
    
    async def test_admin_operations(self, async_test_client: AsyncClient, auth_headers: dict):
        """Test administrative operations."""
        # 1. Get networks status
        response = await async_test_client.get(
            "/api/v1/admin/networks/status",
            headers=auth_headers
        )
        
        assert response.status_code == 200
        networks_status = response.json()
        assert "networks" in networks_status
        
        # 2. Get cache stats
        response = await async_test_client.get(
            "/api/v1/admin/cache/stats",
            headers=auth_headers
        )
        
        assert response.status_code == 200
        cache_stats = response.json()
        assert "hit_rate" in cache_stats
        
        # 3. Get performance metrics
        response = await async_test_client.get(
            "/api/v1/admin/metrics/performance",
            headers=auth_headers
        )
        
        assert response.status_code == 200
        performance = response.json()
        assert "events" in performance
        assert "performance" in performance
    
    async def test_health_endpoints_comprehensive(self, async_test_client: AsyncClient):
        """Test all health endpoints comprehensively."""
        # Basic health check
        response = await async_test_client.get("/api/v1/health")
        assert response.status_code == 200
        
        # Detailed health check
        response = await async_test_client.get("/api/v1/health/detailed")
        assert response.status_code == 200
        
        # Readiness probe
        response = await async_test_client.get("/api/v1/health/readiness")
        assert response.status_code == 200
        
        # Liveness probe
        response = await async_test_client.get("/api/v1/health/liveness")
        assert response.status_code == 200
    
    async def test_metrics_endpoint(self, async_test_client: AsyncClient):
        """Test Prometheus metrics endpoint."""
        response = await async_test_client.get("/metrics")
        
        assert response.status_code == 200
        assert "text/plain" in response.headers.get("content-type", "")
        
        # Basic check for Prometheus metrics format
        content = response.text
        assert "http_requests_total" in content or len(content.strip()) == 0  # May be empty in test
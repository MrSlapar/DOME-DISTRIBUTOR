"""Event router for intelligent cross-chain event distribution."""

import asyncio
from datetime import datetime
from typing import Dict, List, Set, Any, Optional
from dataclasses import dataclass

from dome_ied.network_adapters.base import BaseNetworkAdapter
from dome_ied.cache.manager import CacheManager
from dome_ied.config.settings import Settings
from dome_ied.models.event import Event
from dome_ied.models.network import NetworkPublicationResult
from dome_ied.utils.logging import get_event_logger

logger = get_event_logger()


@dataclass
class RoutingStats:
    """Statistics for event routing."""
    events_routed: int = 0
    successful_publications: int = 0
    failed_publications: int = 0
    duplicate_events: int = 0
    network_failures: Dict[str, int] = None
    average_latency: float = 0.0
    last_reset: datetime = None
    
    def __post_init__(self):
        if self.network_failures is None:
            self.network_failures = {}
        if self.last_reset is None:
            self.last_reset = datetime.utcnow()


class EventRouter:
    """Intelligent event router for cross-chain distribution."""
    
    def __init__(self, adapters: Dict[str, BaseNetworkAdapter], 
                 cache_manager: CacheManager, settings: Settings):
        self.adapters = adapters
        self.cache_manager = cache_manager
        self.settings = settings
        self.stats = RoutingStats()
        self.routing_rules: Dict[str, Any] = self._load_routing_rules()
        self._circuit_breakers: Dict[str, "CircuitBreaker"] = {}
        
        # Initialize circuit breakers for each network
        for network_name in adapters.keys():
            self._circuit_breakers[network_name] = CircuitBreaker(
                failure_threshold=5,
                recovery_timeout=60,
                half_open_max_calls=3
            )
    
    def _load_routing_rules(self) -> Dict[str, Any]:
        """Load routing rules configuration."""
        return {
            "default_networks": list(self.adapters.keys()),
            "priority_networks": {
                "dome_event": ["tolar_hashnet", "alastria"],
                "system_event": ["alastria"],
                "custom_event": list(self.adapters.keys())
            },
            "network_fallbacks": {
                "tolar_hashnet": ["alastria"],
                "alastria": ["tolar_hashnet"]
            },
            "environment_routing": {
                "development": list(self.adapters.keys()),
                "staging": list(self.adapters.keys()),
                "production": list(self.adapters.keys())
            }
        }
    
    async def route_event(self, event: Event) -> List[NetworkPublicationResult]:
        """Route event to appropriate networks based on rules and network health."""
        start_time = datetime.utcnow()
        
        try:
            # Determine target networks
            target_networks = self._determine_target_networks(event)
            
            # Filter out unhealthy networks
            healthy_networks = await self._filter_healthy_networks(target_networks)
            
            if not healthy_networks:
                logger.error(
                    "No healthy networks available for routing",
                    global_id=event.global_id,
                    target_networks=target_networks
                )
                return []
            
            # Route to networks
            results = await self.route_event_to_networks(event, healthy_networks)
            
            # Update statistics
            self._update_routing_stats(results, start_time)
            
            logger.info(
                "Event routing completed",
                global_id=event.global_id,
                target_networks=healthy_networks,
                successful=sum(1 for r in results if r.success),
                failed=sum(1 for r in results if not r.success)
            )
            
            return results
            
        except Exception as e:
            logger.error("Failed to route event", global_id=event.global_id, error=str(e))
            return []
    
    async def route_event_to_networks(self, event: Event, networks: List[str]) -> List[NetworkPublicationResult]:
        """Route event to specific networks with concurrent execution."""
        tasks = []
        
        for network_name in networks:
            if network_name in self.adapters:
                task = asyncio.create_task(
                    self._publish_to_network_with_circuit_breaker(event, network_name)
                )
                tasks.append(task)
        
        if not tasks:
            return []
        
        # Execute all publications concurrently
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Process results and handle exceptions
        publication_results = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                logger.error(
                    "Network publication task failed",
                    network=networks[i],
                    global_id=event.global_id,
                    error=str(result)
                )
                # Create failed result
                publication_results.append(
                    NetworkPublicationResult(
                        network=networks[i],
                        success=False,
                        transaction_hash=None,
                        block_number=None,
                        timestamp=datetime.utcnow(),
                        latency=0,
                        gas_used=None,
                        error=str(result)
                    )
                )
            else:
                publication_results.append(result)
        
        return publication_results
    
    def _determine_target_networks(self, event: Event) -> List[str]:
        """Determine target networks based on event and routing rules."""
        # Check environment-specific routing
        env_networks = self.routing_rules["environment_routing"].get(
            event.env, 
            self.routing_rules["default_networks"]
        )
        
        # Check event type priority
        priority_networks = self.routing_rules["priority_networks"].get(
            event.event_type.value,
            self.routing_rules["default_networks"]
        )
        
        # Intersect environment and priority networks
        target_networks = list(set(env_networks) & set(priority_networks))
        
        # Ensure we have at least one network
        if not target_networks:
            target_networks = self.routing_rules["default_networks"]
        
        logger.debug(
            "Determined target networks",
            global_id=event.global_id,
            event_type=event.event_type,
            env=event.env,
            target_networks=target_networks
        )
        
        return target_networks
    
    async def _filter_healthy_networks(self, networks: List[str]) -> List[str]:
        """Filter networks based on health and circuit breaker status."""
        healthy_networks = []
        
        for network_name in networks:
            if network_name not in self.adapters:
                continue
            
            # Check circuit breaker
            circuit_breaker = self._circuit_breakers.get(network_name)
            if circuit_breaker and circuit_breaker.is_open():
                logger.warning(
                    "Network circuit breaker is open, skipping",
                    network=network_name
                )
                continue
            
            # Check adapter health
            adapter = self.adapters[network_name]
            try:
                is_healthy = await adapter.health_check()
                if is_healthy:
                    healthy_networks.append(network_name)
                else:
                    logger.warning("Network health check failed", network=network_name)
                    # Record failure in circuit breaker
                    if circuit_breaker:
                        circuit_breaker.record_failure()
            except Exception as e:
                logger.error("Network health check error", network=network_name, error=str(e))
                if circuit_breaker:
                    circuit_breaker.record_failure()
        
        return healthy_networks
    
    async def _publish_to_network_with_circuit_breaker(self, event: Event, network_name: str) -> NetworkPublicationResult:
        """Publish event to network with circuit breaker pattern."""
        circuit_breaker = self._circuit_breakers.get(network_name)
        
        if circuit_breaker and circuit_breaker.is_open():
            return NetworkPublicationResult(
                network=network_name,
                success=False,
                transaction_hash=None,
                block_number=None,
                timestamp=datetime.utcnow(),
                latency=0,
                gas_used=None,
                error="Circuit breaker is open"
            )
        
        try:
            adapter = self.adapters[network_name]
            result = await adapter.publish_event(event)
            
            # Record success/failure in circuit breaker
            if circuit_breaker:
                if result.success:
                    circuit_breaker.record_success()
                else:
                    circuit_breaker.record_failure()
            
            return result
            
        except Exception as e:
            logger.error(
                "Failed to publish to network",
                network=network_name,
                global_id=event.global_id,
                error=str(e)
            )
            
            # Record failure in circuit breaker
            if circuit_breaker:
                circuit_breaker.record_failure()
            
            return NetworkPublicationResult(
                network=network_name,
                success=False,
                transaction_hash=None,
                block_number=None,
                timestamp=datetime.utcnow(),
                latency=0,
                gas_used=None,
                error=str(e)
            )
    
    def _update_routing_stats(self, results: List[NetworkPublicationResult], start_time: datetime) -> None:
        """Update routing statistics."""
        self.stats.events_routed += 1
        
        successful = sum(1 for r in results if r.success)
        failed = len(results) - successful
        
        self.stats.successful_publications += successful
        self.stats.failed_publications += failed
        
        # Update network-specific failure counts
        for result in results:
            if not result.success:
                network = result.network
                self.stats.network_failures[network] = (
                    self.stats.network_failures.get(network, 0) + 1
                )
        
        # Update average latency
        if results:
            total_latency = sum(r.latency for r in results if r.latency)
            if total_latency > 0:
                current_avg = self.stats.average_latency
                count = self.stats.events_routed
                self.stats.average_latency = (
                    (current_avg * (count - 1) + total_latency / len(results)) / count
                )
    
    def get_stats(self) -> Dict[str, Any]:
        """Get routing statistics."""
        return {
            "events_routed": self.stats.events_routed,
            "successful_publications": self.stats.successful_publications,
            "failed_publications": self.stats.failed_publications,
            "duplicate_events": self.stats.duplicate_events,
            "success_rate": (
                self.stats.successful_publications / max(1, self.stats.successful_publications + self.stats.failed_publications)
            ) * 100,
            "average_latency_ms": self.stats.average_latency,
            "network_failures": self.stats.network_failures,
            "circuit_breakers": {
                name: cb.get_status() for name, cb in self._circuit_breakers.items()
            },
            "last_reset": self.stats.last_reset.isoformat()
        }
    
    def reset_stats(self) -> None:
        """Reset routing statistics."""
        self.stats = RoutingStats()
        logger.info("Routing statistics reset")
    
    async def update_routing_rules(self, new_rules: Dict[str, Any]) -> None:
        """Update routing rules dynamically."""
        try:
            # Validate new rules
            self._validate_routing_rules(new_rules)
            
            # Update rules
            self.routing_rules.update(new_rules)
            
            logger.info("Routing rules updated", new_rules=new_rules)
            
        except Exception as e:
            logger.error("Failed to update routing rules", error=str(e))
            raise
    
    def _validate_routing_rules(self, rules: Dict[str, Any]) -> None:
        """Validate routing rules configuration."""
        required_keys = ["default_networks", "priority_networks", "environment_routing"]
        
        for key in required_keys:
            if key in rules:
                # Validate that networks exist
                for network_list in rules[key].values() if isinstance(rules[key], dict) else [rules[key]]:
                    if isinstance(network_list, list):
                        for network in network_list:
                            if network not in self.adapters:
                                raise ValueError(f"Unknown network in routing rules: {network}")


class CircuitBreaker:
    """Circuit breaker pattern implementation for network resilience."""
    
    def __init__(self, failure_threshold: int = 5, recovery_timeout: int = 60, half_open_max_calls: int = 3):
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.half_open_max_calls = half_open_max_calls
        
        self.failure_count = 0
        self.last_failure_time: Optional[datetime] = None
        self.state = "CLOSED"  # CLOSED, OPEN, HALF_OPEN
        self.half_open_calls = 0
    
    def is_open(self) -> bool:
        """Check if circuit breaker is open."""
        if self.state == "OPEN":
            # Check if recovery timeout has passed
            if (self.last_failure_time and 
                (datetime.utcnow() - self.last_failure_time).total_seconds() >= self.recovery_timeout):
                self.state = "HALF_OPEN"
                self.half_open_calls = 0
                logger.info("Circuit breaker transitioning to HALF_OPEN")
                return False
            return True
        
        return False
    
    def record_success(self) -> None:
        """Record successful operation."""
        if self.state == "HALF_OPEN":
            self.half_open_calls += 1
            if self.half_open_calls >= self.half_open_max_calls:
                # Transition to CLOSED
                self.state = "CLOSED"
                self.failure_count = 0
                self.last_failure_time = None
                logger.info("Circuit breaker transitioned to CLOSED")
        elif self.state == "CLOSED":
            # Reset failure count on success
            self.failure_count = 0
    
    def record_failure(self) -> None:
        """Record failed operation."""
        self.failure_count += 1
        self.last_failure_time = datetime.utcnow()
        
        if self.state == "CLOSED" and self.failure_count >= self.failure_threshold:
            # Transition to OPEN
            self.state = "OPEN"
            logger.warning(
                "Circuit breaker transitioned to OPEN",
                failure_count=self.failure_count,
                threshold=self.failure_threshold
            )
        elif self.state == "HALF_OPEN":
            # Return to OPEN
            self.state = "OPEN"
            logger.warning("Circuit breaker returned to OPEN from HALF_OPEN")
    
    def get_status(self) -> Dict[str, Any]:
        """Get circuit breaker status."""
        return {
            "state": self.state,
            "failure_count": self.failure_count,
            "failure_threshold": self.failure_threshold,
            "last_failure_time": self.last_failure_time.isoformat() if self.last_failure_time else None,
            "recovery_timeout": self.recovery_timeout,
            "half_open_calls": self.half_open_calls if self.state == "HALF_OPEN" else None
        }
"""Main EventDistributor class for DOME IED."""

import asyncio
from datetime import datetime
from typing import Dict, List, Optional, Any
from contextlib import asynccontextmanager

from dome_ied.config.settings import Settings
from dome_ied.network_adapters import NetworkAdapterFactory, BaseNetworkAdapter
from dome_ied.cache.manager import CacheManager
from dome_ied.cache.redis_client import get_redis_client
from dome_ied.models.event import Event
from dome_ied.models.network import PublicationResult
from dome_ied.models.subscription import Subscription
from dome_ied.core.router import EventRouter
from dome_ied.core.jwt_handler import JWTHandler
from dome_ied.utils.logging import get_event_logger

logger = get_event_logger()


class EventDistributor:
    """Main event distributor for cross-chain event publication and replication."""
    
    def __init__(self, settings: Optional[Settings] = None):
        self.settings = settings or Settings()
        self.adapters: Dict[str, BaseNetworkAdapter] = {}
        self.cache_manager: Optional[CacheManager] = None
        self.event_router: Optional[EventRouter] = None
        self.jwt_handler = JWTHandler(self.settings.jwt_secret_key)
        self.is_running = False
        self._background_tasks: List[asyncio.Task] = []
    
    async def initialize(self) -> None:
        """Initialize all components."""
        try:
            logger.info("Initializing DOME Event Distributor")
            
            # Initialize cache manager
            redis_client = await get_redis_client(self.settings)
            self.cache_manager = CacheManager(redis_client)
            
            # Initialize network adapters
            self.adapters = NetworkAdapterFactory.create_all_adapters(self.settings)
            
            # Connect to all networks
            for network_name, adapter in self.adapters.items():
                try:
                    await adapter.connect()
                    logger.info("Connected to network", network=network_name)
                except Exception as e:
                    logger.error(
                        "Failed to connect to network",
                        network=network_name,
                        error=str(e)
                    )
            
            # Initialize event router
            self.event_router = EventRouter(
                adapters=self.adapters,
                cache_manager=self.cache_manager,
                settings=self.settings
            )
            
            self.is_running = True
            
            # Start background tasks
            await self._start_background_tasks()
            
            logger.info(
                "DOME Event Distributor initialized successfully",
                connected_networks=list(self.adapters.keys()),
                settings_env=self.settings.environment
            )
            
        except Exception as e:
            logger.error("Failed to initialize EventDistributor", error=str(e))
            await self.shutdown()
            raise
    
    async def shutdown(self) -> None:
        """Shutdown all components gracefully."""
        try:
            logger.info("Shutting down DOME Event Distributor")
            
            self.is_running = False
            
            # Cancel background tasks
            for task in self._background_tasks:
                task.cancel()
            
            # Wait for tasks to complete
            if self._background_tasks:
                await asyncio.gather(*self._background_tasks, return_exceptions=True)
            
            # Disconnect from all networks
            for network_name, adapter in self.adapters.items():
                try:
                    await adapter.disconnect()
                    logger.info("Disconnected from network", network=network_name)
                except Exception as e:
                    logger.warning(
                        "Error disconnecting from network",
                        network=network_name,
                        error=str(e)
                    )
            
            # Close cache connections
            if self.cache_manager:
                try:
                    from dome_ied.cache.redis_client import close_redis_client
                    await close_redis_client()
                except Exception as e:
                    logger.warning("Error closing cache connections", error=str(e))
            
            logger.info("DOME Event Distributor shutdown complete")
            
        except Exception as e:
            logger.error("Error during shutdown", error=str(e))
    
    async def publish_event(self, event: Event, jwt_token: Optional[str] = None) -> PublicationResult:
        """Publish event to all configured networks."""
        if not self.is_running:
            raise RuntimeError("EventDistributor is not running")
        
        start_time = datetime.utcnow()
        
        try:
            # Extract or generate global ID
            if jwt_token:
                event.global_id = self.jwt_handler.extract_global_id(jwt_token)
            elif not event.global_id:
                event.global_id = event.extract_global_id_from_jwt("")
            
            logger.info(
                "Publishing event",
                global_id=event.global_id,
                event_type=event.event_type,
                networks=list(self.adapters.keys())
            )
            
            # Check for deduplication
            if await self._is_duplicate_event(event):
                logger.info("Duplicate event detected, skipping", global_id=event.global_id)
                return PublicationResult(
                    global_id=event.global_id,
                    success=False,
                    published_at=datetime.utcnow(),
                    results=[],
                    total_networks=len(self.adapters),
                    successful_networks=0,
                    failed_networks=0,
                    error="Duplicate event"
                )
            
            # Route event to appropriate networks
            results = await self.event_router.route_event(event)
            
            # Update cache with publication status
            await self._update_event_cache(event, results)
            
            # Calculate summary
            successful = sum(1 for r in results if r.success)
            failed = len(results) - successful
            
            end_time = datetime.utcnow()
            total_latency = (end_time - start_time).total_seconds() * 1000
            
            publication_result = PublicationResult(
                global_id=event.global_id,
                success=successful > 0,
                published_at=end_time,
                results=results,
                total_networks=len(self.adapters),
                successful_networks=successful,
                failed_networks=failed,
                total_latency=total_latency
            )
            
            logger.info(
                "Event publication completed",
                global_id=event.global_id,
                successful_networks=successful,
                failed_networks=failed,
                total_latency=total_latency
            )
            
            return publication_result
            
        except Exception as e:
            logger.error("Failed to publish event", global_id=event.global_id, error=str(e))
            
            return PublicationResult(
                global_id=event.global_id,
                success=False,
                published_at=datetime.utcnow(),
                results=[],
                total_networks=len(self.adapters),
                successful_networks=0,
                failed_networks=len(self.adapters),
                error=str(e)
            )
    
    async def replicate_event(self, event: Event, source_network: str) -> PublicationResult:
        """Replicate event from one network to others."""
        if not self.is_running:
            raise RuntimeError("EventDistributor is not running")
        
        try:
            logger.info(
                "Replicating event",
                global_id=event.global_id,
                source_network=source_network,
                target_networks=[n for n in self.adapters.keys() if n != source_network]
            )
            
            # Get unpublished networks
            unpublished_networks = await self.cache_manager.get_unpublished_networks(
                event.global_id,
                [n for n in self.adapters.keys() if n != source_network]
            )
            
            if not unpublished_networks:
                logger.info("Event already replicated to all networks", global_id=event.global_id)
                return PublicationResult(
                    global_id=event.global_id,
                    success=True,
                    published_at=datetime.utcnow(),
                    results=[],
                    total_networks=0,
                    successful_networks=0,
                    failed_networks=0
                )
            
            # Replicate to unpublished networks
            results = await self.event_router.route_event_to_networks(event, unpublished_networks)
            
            # Update cache
            await self._update_event_cache(event, results)
            
            successful = sum(1 for r in results if r.success)
            failed = len(results) - successful
            
            return PublicationResult(
                global_id=event.global_id,
                success=successful > 0,
                published_at=datetime.utcnow(),
                results=results,
                total_networks=len(unpublished_networks),
                successful_networks=successful,
                failed_networks=failed
            )
            
        except Exception as e:
            logger.error("Failed to replicate event", global_id=event.global_id, error=str(e))
            raise
    
    async def add_subscription(self, subscription: Subscription) -> None:
        """Add event subscription."""
        try:
            # Store subscription in cache
            await self.cache_manager.add_subscription(subscription)
            
            # Subscribe to relevant networks
            for network_name, adapter in self.adapters.items():
                if self._should_subscribe_to_network(subscription, network_name):
                    try:
                        subscription_id = await adapter.subscribe_to_events(
                            callback=lambda event, net=network_name: self._handle_incoming_event(event, net),
                            filters=self._build_network_filters(subscription)
                        )
                        
                        logger.info(
                            "Subscribed to network events",
                            subscription_id=subscription.subscription_id,
                            network=network_name,
                            network_subscription_id=subscription_id
                        )
                    except Exception as e:
                        logger.error(
                            "Failed to subscribe to network",
                            subscription_id=subscription.subscription_id,
                            network=network_name,
                            error=str(e)
                        )
            
        except Exception as e:
            logger.error("Failed to add subscription", subscription_id=subscription.subscription_id, error=str(e))
            raise
    
    async def remove_subscription(self, subscription_id: str) -> None:
        """Remove event subscription."""
        try:
            await self.cache_manager.remove_subscription(subscription_id)
            
            # Note: Network subscriptions would need to be tracked to unsubscribe properly
            # This is a simplified implementation
            
            logger.info("Removed subscription", subscription_id=subscription_id)
            
        except Exception as e:
            logger.error("Failed to remove subscription", subscription_id=subscription_id, error=str(e))
            raise
    
    async def get_event_status(self, global_id: str) -> Optional[Dict[str, Any]]:
        """Get event status and metadata."""
        try:
            return await self.cache_manager.get_event_metadata(global_id)
        except Exception as e:
            logger.error("Failed to get event status", global_id=global_id, error=str(e))
            return None
    
    async def get_system_stats(self) -> Dict[str, Any]:
        """Get system statistics."""
        try:
            stats = {
                "is_running": self.is_running,
                "connected_networks": {},
                "cache_stats": {},
                "event_router_stats": {}
            }
            
            # Network adapter stats
            for network_name, adapter in self.adapters.items():
                stats["connected_networks"][network_name] = adapter.get_stats()
            
            # Cache stats
            if self.cache_manager:
                stats["cache_stats"] = await self.cache_manager.get_cache_stats()
            
            # Event router stats
            if self.event_router:
                stats["event_router_stats"] = self.event_router.get_stats()
            
            return stats
            
        except Exception as e:
            logger.error("Failed to get system stats", error=str(e))
            return {"error": str(e)}
    
    async def health_check(self) -> Dict[str, Any]:
        """Perform comprehensive health check."""
        health = {
            "status": "healthy",
            "timestamp": datetime.utcnow().isoformat(),
            "components": {},
            "networks": {}
        }
        
        try:
            # Check networks
            for network_name, adapter in self.adapters.items():
                is_healthy = await adapter.health_check()
                health["networks"][network_name] = {
                    "healthy": is_healthy,
                    "connected": adapter.is_connected
                }
                if not is_healthy:
                    health["status"] = "degraded"
            
            # Check cache
            if self.cache_manager:
                try:
                    cache_stats = await self.cache_manager.get_cache_stats()
                    health["components"]["cache"] = {
                        "healthy": "error" not in cache_stats,
                        "stats": cache_stats
                    }
                except Exception as e:
                    health["components"]["cache"] = {
                        "healthy": False,
                        "error": str(e)
                    }
                    health["status"] = "degraded"
            
            # Overall status
            if not self.is_running:
                health["status"] = "down"
            
        except Exception as e:
            health["status"] = "error"
            health["error"] = str(e)
        
        return health
    
    async def _is_duplicate_event(self, event: Event) -> bool:
        """Check if event is a duplicate."""
        if not self.cache_manager:
            return False
        
        # Check if event was already published to any network
        for network_name in self.adapters.keys():
            if await self.cache_manager.is_event_published(event.global_id, network_name):
                return True
        
        return False
    
    async def _update_event_cache(self, event: Event, results: List[Any]) -> None:
        """Update cache with event publication results."""
        if not self.cache_manager:
            return
        
        for result in results:
            if result.success:
                await self.cache_manager.mark_event_published(event.global_id, result.network)
    
    def _should_subscribe_to_network(self, subscription: Subscription, network_name: str) -> bool:
        """Check if subscription should include this network."""
        if subscription.filters.networks:
            return network_name in subscription.filters.networks
        return True
    
    def _build_network_filters(self, subscription: Subscription) -> Dict[str, Any]:
        """Build network-specific filters from subscription."""
        return {
            "event_types": subscription.filters.event_types,
            "sources": subscription.filters.sources,
            "custom": subscription.filters.custom_filters
        }
    
    async def _handle_incoming_event(self, event: Event, source_network: str) -> None:
        """Handle incoming event from blockchain networks."""
        try:
            logger.info(
                "Received event from network",
                global_id=event.global_id,
                source_network=source_network,
                event_type=event.event_type
            )
            
            # Replicate to other networks
            await self.replicate_event(event, source_network)
            
            # Notify subscribers
            await self._notify_subscribers(event, source_network)
            
        except Exception as e:
            logger.error(
                "Failed to handle incoming event",
                global_id=event.global_id,
                source_network=source_network,
                error=str(e)
            )
    
    async def _notify_subscribers(self, event: Event, source_network: str) -> None:
        """Notify subscribers about incoming event."""
        if not self.cache_manager:
            return
        
        try:
            subscriptions = await self.cache_manager.get_active_subscriptions()
            
            for subscription in subscriptions:
                if self._event_matches_subscription(event, subscription):
                    # Send webhook notification
                    await self._send_webhook_notification(subscription, event, source_network)
            
        except Exception as e:
            logger.error("Failed to notify subscribers", error=str(e))
    
    def _event_matches_subscription(self, event: Event, subscription: Subscription) -> bool:
        """Check if event matches subscription filters."""
        filters = subscription.filters
        
        # Check event types
        if filters.event_types and event.event_type.value not in filters.event_types:
            return False
        
        # Check sources
        if filters.sources and event.metadata.source not in filters.sources:
            return False
        
        # Check custom filters
        if filters.custom_filters:
            # Implement custom filter logic here
            pass
        
        return True
    
    async def _send_webhook_notification(self, subscription: Subscription, event: Event, source_network: str) -> None:
        """Send webhook notification to subscriber."""
        if subscription.delivery_method != "webhook" or not subscription.webhook_url:
            return
        
        try:
            import aiohttp
            
            payload = {
                "subscription_id": subscription.subscription_id,
                "event": event.model_dump(),
                "source_network": source_network,
                "timestamp": datetime.utcnow().isoformat()
            }
            
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    subscription.webhook_url,
                    json=payload,
                    timeout=aiohttp.ClientTimeout(total=10)
                ) as response:
                    if response.status == 200:
                        logger.debug(
                            "Webhook notification sent",
                            subscription_id=subscription.subscription_id,
                            webhook_url=subscription.webhook_url
                        )
                    else:
                        logger.warning(
                            "Webhook notification failed",
                            subscription_id=subscription.subscription_id,
                            status=response.status
                        )
            
        except Exception as e:
            logger.error(
                "Failed to send webhook notification",
                subscription_id=subscription.subscription_id,
                error=str(e)
            )
    
    async def _start_background_tasks(self) -> None:
        """Start background maintenance tasks."""
        # Health monitoring task
        self._background_tasks.append(
            asyncio.create_task(self._health_monitoring_loop())
        )
        
        # Cache cleanup task
        self._background_tasks.append(
            asyncio.create_task(self._cache_cleanup_loop())
        )
    
    async def _health_monitoring_loop(self) -> None:
        """Background health monitoring."""
        while self.is_running:
            try:
                await asyncio.sleep(60)  # Check every minute
                
                # Check network health
                for network_name, adapter in self.adapters.items():
                    if not await adapter.health_check():
                        logger.warning("Network health check failed", network=network_name)
                        
                        # Attempt reconnection
                        try:
                            await adapter.disconnect()
                            await adapter.connect()
                            logger.info("Network reconnected", network=network_name)
                        except Exception as e:
                            logger.error("Network reconnection failed", network=network_name, error=str(e))
                
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error("Error in health monitoring", error=str(e))
    
    async def _cache_cleanup_loop(self) -> None:
        """Background cache cleanup."""
        while self.is_running:
            try:
                await asyncio.sleep(3600)  # Cleanup every hour
                
                # Implement cache cleanup logic here
                # For example, remove old event metadata
                
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error("Error in cache cleanup", error=str(e))
    
    @asynccontextmanager
    async def managed_lifecycle(self):
        """Context manager for automatic initialization and shutdown."""
        await self.initialize()
        try:
            yield self
        finally:
            await self.shutdown()
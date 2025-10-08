"""Network adapter factory for creating blockchain adapters."""

from typing import Dict, Type, Optional
from .base import BaseNetworkAdapter, NetworkConfig
from .tolar import TolarHashNetAdapter
from .alastria import AlastriaAdapter
from dome_ied.config.settings import Settings
from dome_ied.utils.logging import get_network_logger

logger = get_network_logger()


class NetworkAdapterFactory:
    """Factory for creating network adapters."""
    
    _adapters: Dict[str, Type[BaseNetworkAdapter]] = {
        "tolar_hashnet": TolarHashNetAdapter,
        "alastria": AlastriaAdapter
    }
    
    @classmethod
    def create_adapter(cls, network_name: str, settings: Settings) -> BaseNetworkAdapter:
        """Create network adapter instance."""
        
        if network_name not in cls._adapters:
            raise ValueError(f"Unknown network: {network_name}. Available: {list(cls._adapters.keys())}")
        
        # Get network configuration from settings
        network_config = settings.get_network_config(network_name)
        if not network_config:
            raise ValueError(f"No configuration found for network: {network_name}")
        
        # Create NetworkConfig object
        config = NetworkConfig(
            name=network_name,
            endpoint=network_config["endpoint"],
            api_key=network_config["api_key"],
            max_connections=network_config.get("max_connections", 5),
            rate_limit=network_config.get("rate_limit", 1000),
            timeout=network_config.get("timeout", 30),
            retry_attempts=3,
            retry_delay=1.0,
            connection_pool_size=network_config.get("max_connections", 5)
        )
        
        # Create adapter instance
        adapter_class = cls._adapters[network_name]
        adapter = adapter_class(config)
        
        logger.info(
            "Created network adapter",
            network=network_name,
            adapter_class=adapter_class.__name__,
            endpoint=config.endpoint,
            max_connections=config.max_connections
        )
        
        return adapter
    
    @classmethod
    def get_available_networks(cls) -> list[str]:
        """Get list of available network names."""
        return list(cls._adapters.keys())
    
    @classmethod
    def register_adapter(cls, network_name: str, adapter_class: Type[BaseNetworkAdapter]) -> None:
        """Register new network adapter."""
        cls._adapters[network_name] = adapter_class
        logger.info("Registered network adapter", network=network_name, adapter_class=adapter_class.__name__)
    
    @classmethod
    def create_all_adapters(cls, settings: Settings) -> Dict[str, BaseNetworkAdapter]:
        """Create adapters for all configured networks."""
        adapters = {}
        
        for network_name in cls.get_available_networks():
            try:
                adapter = cls.create_adapter(network_name, settings)
                adapters[network_name] = adapter
            except Exception as e:
                logger.error(
                    "Failed to create adapter for network",
                    network=network_name,
                    error=str(e)
                )
                # Continue with other networks even if one fails
        
        logger.info("Created network adapters", networks=list(adapters.keys()))
        return adapters
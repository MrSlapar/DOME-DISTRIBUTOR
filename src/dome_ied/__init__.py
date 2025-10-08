"""
DOME Interchain Event Distributor

A high-performance middleware for distributing events across multiple blockchain networks.
Supports Tolar HashNET and Alastria networks with intelligent caching and deduplication.
"""

__version__ = "1.0.0"
__author__ = "DOME Team"
__email__ = "team@dome.eu"

from dome_ied.models.event import Event, EventType, EventStatus
from dome_ied.config.settings import Settings
from dome_ied.core.distributor import EventDistributor

__all__ = [
    "Event", 
    "EventType",
    "EventStatus",
    "Settings",
    "EventDistributor",
]
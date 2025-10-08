"""Network-related data models for DOME IED."""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field

from dome_ied.models.event import EventStatus


class NetworkPublicationResult(BaseModel):
    """Result of publishing an event to a specific network."""
    
    network: str = Field(..., description="Network name")
    success: bool = Field(..., description="Publication success status")
    transaction_hash: Optional[str] = Field(None, description="Blockchain transaction hash")
    block_number: Optional[int] = Field(None, description="Block number")
    timestamp: datetime = Field(..., description="Publication timestamp")
    latency: float = Field(..., description="Publication latency in milliseconds")
    gas_used: Optional[int] = Field(None, description="Gas used for transaction")
    error: Optional[str] = Field(None, description="Error message if failed")
    
    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }


class PublicationResult(BaseModel):
    """Overall result of publishing an event across multiple networks."""
    
    global_id: str = Field(..., description="Event global ID")
    success: bool = Field(..., description="Overall success status")
    published_at: datetime = Field(..., description="Publication timestamp")
    results: List[NetworkPublicationResult] = Field(..., description="Per-network results")
    total_networks: int = Field(..., description="Total number of networks")
    successful_networks: int = Field(..., description="Number of successful publications")
    failed_networks: int = Field(..., description="Number of failed publications")
    total_latency: Optional[float] = Field(None, description="Total publication latency")
    error: Optional[str] = Field(None, description="Error message if failed")
    
    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }


class NetworkHealth(BaseModel):
    """Network health status information."""
    
    status: str = Field(..., description="healthy, degraded, or unhealthy")
    last_block_number: int = Field(..., description="Latest block number")
    current_tps: float = Field(..., description="Current transactions per second")
    avg_latency: float = Field(..., description="Average response latency")
    error_rate: float = Field(..., description="Error rate percentage")
    connection_count: int = Field(..., description="Active connections")


class NetworkConfig(BaseModel):
    """Configuration for a blockchain network."""
    
    name: str = Field(..., description="Network name")
    type: str = Field(..., description="Connection type (websocket, json_rpc)")
    endpoint: str = Field(..., description="Network endpoint URL")
    api_key: str = Field(..., description="API key for authentication")
    max_connections: int = Field(default=10, description="Maximum connections")
    rate_limit: int = Field(default=1000, description="Rate limit in TPS")
    timeout: int = Field(default=30, description="Request timeout in seconds")
    enabled: bool = Field(default=True, description="Whether network is enabled")
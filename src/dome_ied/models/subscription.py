"""Subscription data models for DOME IED."""

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class SubscriptionStatus(str, Enum):
    """Subscription status enumeration."""
    
    ACTIVE = "active"
    PAUSED = "paused"
    CANCELLED = "cancelled"
    ERROR = "error"


class SubscriptionFilters(BaseModel):
    """Filters for event subscriptions."""
    
    event_types: Optional[List[str]] = Field(None, description="Event types to filter")
    sources: Optional[List[str]] = Field(None, description="Event sources to filter")
    networks: Optional[List[str]] = Field(None, description="Specific networks to monitor")
    custom_filters: Optional[Dict[str, Any]] = Field(None, description="Custom filter criteria")


class Subscription(BaseModel):
    """Event subscription model."""
    
    subscription_id: str = Field(..., description="Unique subscription identifier")
    user_id: str = Field(..., description="User/client identifier")
    filters: SubscriptionFilters = Field(..., description="Subscription filters")
    delivery_method: str = Field(..., description="webhook or websocket")
    webhook_url: Optional[str] = Field(None, description="Webhook URL if applicable")
    status: SubscriptionStatus = Field(default=SubscriptionStatus.ACTIVE)
    created_at: datetime = Field(..., description="Creation timestamp")
    updated_at: datetime = Field(..., description="Last update timestamp")
    last_event_at: Optional[datetime] = Field(None, description="Last event delivery timestamp")
    events_delivered: int = Field(default=0, description="Total events delivered")
    
    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }
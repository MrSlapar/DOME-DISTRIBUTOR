"""Event data models for DOME IED."""

from datetime import datetime
from enum import Enum
from typing import Any, Dict, Optional

from pydantic import BaseModel, Field


class EventType(str, Enum):
    """Event type enumeration."""
    
    DOME_EVENT = "dome_event"
    SYSTEM_EVENT = "system_event"
    CUSTOM_EVENT = "custom_event"


class EventStatus(str, Enum):
    """Event processing status."""
    
    PENDING = "pending"
    PUBLISHED = "published"
    FAILED = "failed"
    REPLICATED = "replicated"


class EventMetadata(BaseModel):
    """Event metadata container."""
    
    source: str = Field(..., description="Event source identifier")
    timestamp: datetime = Field(..., description="Original event timestamp")
    version: str = Field(default="1.0", description="Event schema version")
    correlation_id: Optional[str] = Field(None, description="Correlation ID for tracing")
    
    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }


class Event(BaseModel):
    """Core event model for DOME IED."""
    
    global_id: str = Field(..., description="Global unique identifier")
    event_type: EventType = Field(..., description="Type of event")
    payload: Dict[str, Any] = Field(..., description="Event payload data")
    metadata: EventMetadata = Field(..., description="Event metadata")
    env: str = Field(..., description="Environment parameter")
    
    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }
    
    def extract_global_id_from_jwt(self, jwt_token: str) -> str:
        """Extract global ID from JWT dataLocation claim."""
        import hashlib
        import json
        
        try:
            # For now, use event content hash as global ID
            # TODO: Implement proper JWT dataLocation claim extraction
            content = f"{self.event_type}_{self.metadata.source}_{self.metadata.timestamp}"
            return hashlib.sha256(content.encode()).hexdigest()[:16]
        except Exception:
            # Fallback to simple hash
            content = json.dumps(self.payload, sort_keys=True)
            return hashlib.sha256(content.encode()).hexdigest()[:16]
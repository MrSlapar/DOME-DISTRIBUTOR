"""Event publication API routes."""

from datetime import datetime
from typing import Dict, Any

from fastapi import APIRouter, HTTPException, status, Depends, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

from dome_ied.models.event import Event, EventType, EventMetadata
from dome_ied.models.network import PublicationResult, NetworkPublicationResult
from dome_ied.models.event import EventStatus
from dome_ied.core.distributor import EventDistributor
from dome_ied.utils.logging import get_logger

logger = get_logger(__name__)
router = APIRouter()
security = HTTPBearer()


async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    """Get current authenticated user from JWT token."""
    # TODO: Implement proper JWT token validation with EventDistributor's JWT handler
    token = credentials.credentials
    return {"user_id": "demo_user", "permissions": ["events:publish"], "jwt_token": token}


@router.post("/events/publish", response_model=PublicationResult)
async def publish_event(
    event_data: Dict[str, Any],
    request: Request,
    current_user: Dict[str, Any] = Depends(get_current_user)
) -> PublicationResult:
    """
    Publish an event to all configured blockchain networks.
    
    This endpoint receives an event and distributes it across all configured
    blockchain networks (Tolar HashNET and Alastria) while maintaining
    backward compatibility with existing DLT Adapter APIs.
    """
    try:
        logger.info("Received event publication request", 
                   user_id=current_user["user_id"],
                   event_type=event_data.get("eventType"))
        
        # Get EventDistributor from app state
        distributor: EventDistributor = request.app.state.distributor
        
        # Create Event object from request data
        event = Event(
            global_id=event_data.get("globalId", ""),  # Will be extracted from JWT if empty
            event_type=EventType(event_data.get("eventType", "dome_event")),
            payload=event_data.get("payload", {}),
            metadata=EventMetadata(
                source=event_data.get("metadata", {}).get("source", current_user["user_id"]),
                timestamp=datetime.fromisoformat(
                    event_data.get("metadata", {}).get("timestamp", datetime.utcnow().isoformat())
                ),
                version=event_data.get("metadata", {}).get("version", "1.0"),
                correlation_id=event_data.get("metadata", {}).get("correlationId")
            ),
            env=event_data.get("env", "production")
        )
        
        # Publish event using EventDistributor
        result = await distributor.publish_event(event, current_user.get("jwt_token"))
        
        logger.info("Event published successfully",
                   global_id=result.global_id,
                   successful_networks=result.successful_networks,
                   failed_networks=result.failed_networks)
        
        return result
        
    except Exception as e:
        logger.error("Event publication failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Event publication failed: {str(e)}"
        )


@router.post("/events/replicate")
async def replicate_event(
    event_data: Dict[str, Any],
    request: Request,
    current_user: Dict[str, Any] = Depends(get_current_user)
) -> PublicationResult:
    """
    Internal endpoint for cross-network event replication.
    
    This endpoint is used internally by the IED for replicating events
    received from one network to other networks.
    """
    try:
        logger.info("Received event replication request",
                   user_id=current_user["user_id"])
        
        # Get EventDistributor from app state
        distributor: EventDistributor = request.app.state.distributor
        
        # Create Event object from request data
        event = Event(
            global_id=event_data.get("globalId", ""),
            event_type=EventType(event_data.get("eventType", "dome_event")),
            payload=event_data.get("payload", {}),
            metadata=EventMetadata(
                source=event_data.get("metadata", {}).get("source", "replication"),
                timestamp=datetime.fromisoformat(
                    event_data.get("metadata", {}).get("timestamp", datetime.utcnow().isoformat())
                ),
                version=event_data.get("metadata", {}).get("version", "1.0"),
                correlation_id=event_data.get("metadata", {}).get("correlationId")
            ),
            env=event_data.get("env", "production")
        )
        
        # Get source network from request
        source_network = event_data.get("sourceNetwork", "unknown")
        
        # Replicate event using EventDistributor
        result = await distributor.replicate_event(event, source_network)
        
        logger.info("Event replication completed",
                   global_id=result.global_id,
                   source_network=source_network,
                   successful_networks=result.successful_networks)
        
        return result
        
    except Exception as e:
        logger.error("Event replication failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Event replication failed: {str(e)}"
        )


@router.get("/events/{global_id}/status")
async def get_event_status(
    global_id: str,
    request: Request,
    current_user: Dict[str, Any] = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get the publication status of an event across all networks.
    """
    try:
        logger.info("Fetching event status", global_id=global_id)
        
        # Get EventDistributor from app state
        distributor: EventDistributor = request.app.state.distributor
        
        # Get event status from EventDistributor
        event_metadata = await distributor.get_event_status(global_id)
        
        if not event_metadata:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Event not found: {global_id}"
            )
        
        logger.info("Event status retrieved", global_id=global_id)
        
        return {
            "global_id": global_id,
            "metadata": event_metadata,
            "timestamp": datetime.utcnow().isoformat()
        }
        
    except Exception as e:
        logger.error("Failed to fetch event status", 
                    global_id=global_id, error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to fetch event status: {str(e)}"
        )
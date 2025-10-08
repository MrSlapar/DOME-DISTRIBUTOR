"""JWT token handler for global ID extraction and validation."""

import jwt
import hashlib
import json
from datetime import datetime, timedelta
from typing import Dict, Any, Optional, Union

from dome_ied.utils.logging import get_event_logger

logger = get_event_logger()


class JWTHandler:
    """Handler for JWT token operations and global ID extraction."""
    
    def __init__(self, secret_key: str, algorithm: str = "HS256"):
        self.secret_key = secret_key
        self.algorithm = algorithm
    
    def extract_global_id(self, jwt_token: str) -> str:
        """Extract global ID from JWT dataLocation claim."""
        try:
            # Decode JWT without verification first to inspect structure
            unverified_payload = jwt.decode(jwt_token, options={"verify_signature": False})
            
            # Look for dataLocation claim (DOME specification)
            data_location = unverified_payload.get("dataLocation")
            if data_location:
                # Extract global ID from dataLocation
                global_id = self._extract_id_from_data_location(data_location)
                if global_id:
                    logger.debug("Extracted global ID from dataLocation", global_id=global_id)
                    return global_id
            
            # Fallback: Look for other standard claims
            global_id = (
                unverified_payload.get("globalId") or
                unverified_payload.get("global_id") or
                unverified_payload.get("id") or
                unverified_payload.get("jti")  # JWT ID claim
            )
            
            if global_id:
                logger.debug("Extracted global ID from standard claims", global_id=global_id)
                return str(global_id)
            
            # Last fallback: Generate from token content
            return self._generate_global_id_from_token(unverified_payload)
            
        except jwt.InvalidTokenError as e:
            logger.warning("Invalid JWT token for global ID extraction", error=str(e))
            # Generate fallback ID from token string
            return self._generate_fallback_id(jwt_token)
        except Exception as e:
            logger.error("Failed to extract global ID from JWT", error=str(e))
            return self._generate_fallback_id(jwt_token)
    
    def _extract_id_from_data_location(self, data_location: Union[str, Dict[str, Any]]) -> Optional[str]:
        """Extract ID from DOME dataLocation claim."""
        try:
            if isinstance(data_location, str):
                # Parse JSON string
                data_location = json.loads(data_location)
            
            if isinstance(data_location, dict):
                # Look for various ID fields in dataLocation
                return (
                    data_location.get("globalId") or
                    data_location.get("global_id") or
                    data_location.get("id") or
                    data_location.get("eventId") or
                    data_location.get("identifier")
                )
        except (json.JSONDecodeError, TypeError) as e:
            logger.warning("Failed to parse dataLocation", error=str(e))
        
        return None
    
    def _generate_global_id_from_token(self, payload: Dict[str, Any]) -> str:
        """Generate global ID from token payload."""
        # Create deterministic ID from payload content
        content_keys = ["sub", "iss", "iat", "exp", "aud"]
        content_parts = []
        
        for key in content_keys:
            if key in payload:
                content_parts.append(f"{key}:{payload[key]}")
        
        if not content_parts:
            # Use entire payload if no standard claims
            content_parts = [json.dumps(payload, sort_keys=True)]
        
        content = "|".join(content_parts)
        global_id = hashlib.sha256(content.encode()).hexdigest()[:16]
        
        logger.debug("Generated global ID from token payload", global_id=global_id)
        return f"jwt_{global_id}"
    
    def _generate_fallback_id(self, token: str) -> str:
        """Generate fallback ID from token string."""
        # Hash the token string itself
        token_hash = hashlib.sha256(token.encode()).hexdigest()[:16]
        fallback_id = f"fallback_{token_hash}"
        
        logger.debug("Generated fallback global ID", global_id=fallback_id)
        return fallback_id
    
    def validate_token(self, jwt_token: str, verify_expiration: bool = True) -> Dict[str, Any]:
        """Validate JWT token and return payload."""
        try:
            options = {"verify_exp": verify_expiration}
            payload = jwt.decode(jwt_token, self.secret_key, algorithms=[self.algorithm], options=options)
            
            logger.debug("JWT token validated successfully")
            return payload
            
        except jwt.ExpiredSignatureError:
            logger.warning("JWT token has expired")
            raise
        except jwt.InvalidTokenError as e:
            logger.warning("Invalid JWT token", error=str(e))
            raise
    
    def create_token(self, payload: Dict[str, Any], expires_in: int = 3600) -> str:
        """Create JWT token with given payload."""
        try:
            # Add standard claims
            now = datetime.utcnow()
            token_payload = {
                "iat": now,
                "exp": now + timedelta(seconds=expires_in),
                "iss": "dome-ied",
                **payload
            }
            
            token = jwt.encode(token_payload, self.secret_key, algorithm=self.algorithm)
            
            logger.debug("JWT token created", expires_in=expires_in)
            return token
            
        except Exception as e:
            logger.error("Failed to create JWT token", error=str(e))
            raise
    
    def create_event_token(self, global_id: str, event_data: Dict[str, Any], expires_in: int = 3600) -> str:
        """Create JWT token for event with DOME dataLocation claim."""
        try:
            data_location = {
                "globalId": global_id,
                "eventType": event_data.get("event_type", "dome_event"),
                "source": event_data.get("source", "dome-ied"),
                "timestamp": datetime.utcnow().isoformat(),
                "metadata": event_data.get("metadata", {})
            }
            
            payload = {
                "sub": global_id,
                "dataLocation": json.dumps(data_location),
                "eventData": event_data
            }
            
            return self.create_token(payload, expires_in)
            
        except Exception as e:
            logger.error("Failed to create event token", global_id=global_id, error=str(e))
            raise
    
    def extract_event_data(self, jwt_token: str) -> Optional[Dict[str, Any]]:
        """Extract event data from JWT token."""
        try:
            payload = jwt.decode(jwt_token, options={"verify_signature": False})
            
            # Look for event data in various claims
            event_data = (
                payload.get("eventData") or
                payload.get("event_data") or
                payload.get("data")
            )
            
            if event_data:
                return event_data
            
            # Try to reconstruct from dataLocation
            data_location = payload.get("dataLocation")
            if data_location:
                if isinstance(data_location, str):
                    data_location = json.loads(data_location)
                
                return {
                    "event_type": data_location.get("eventType"),
                    "source": data_location.get("source"),
                    "metadata": data_location.get("metadata", {})
                }
            
            return None
            
        except Exception as e:
            logger.error("Failed to extract event data from JWT", error=str(e))
            return None
    
    def is_token_expired(self, jwt_token: str) -> bool:
        """Check if JWT token is expired."""
        try:
            payload = jwt.decode(jwt_token, options={"verify_signature": False})
            exp = payload.get("exp")
            
            if exp:
                return datetime.utcnow().timestamp() > exp
            
            return False  # No expiration claim
            
        except Exception:
            return True  # Consider invalid tokens as expired
    
    def get_token_info(self, jwt_token: str) -> Dict[str, Any]:
        """Get comprehensive token information."""
        try:
            # Decode without verification to get all claims
            payload = jwt.decode(jwt_token, options={"verify_signature": False})
            
            # Extract header information
            header = jwt.get_unverified_header(jwt_token)
            
            # Get basic info
            issued_at = payload.get("iat")
            expires_at = payload.get("exp")
            
            token_info = {
                "header": header,
                "payload_keys": list(payload.keys()),
                "global_id": self.extract_global_id(jwt_token),
                "issued_at": datetime.fromtimestamp(issued_at).isoformat() if issued_at else None,
                "expires_at": datetime.fromtimestamp(expires_at).isoformat() if expires_at else None,
                "is_expired": self.is_token_expired(jwt_token),
                "issuer": payload.get("iss"),
                "subject": payload.get("sub"),
                "audience": payload.get("aud"),
                "has_data_location": "dataLocation" in payload,
                "has_event_data": any(key in payload for key in ["eventData", "event_data", "data"])
            }
            
            return token_info
            
        except Exception as e:
            return {
                "error": str(e),
                "global_id": self._generate_fallback_id(jwt_token),
                "is_expired": True
            }
    
    def refresh_token(self, jwt_token: str, new_expires_in: int = 3600) -> str:
        """Refresh JWT token with new expiration."""
        try:
            # Validate current token (without expiration check)
            payload = self.validate_token(jwt_token, verify_expiration=False)
            
            # Remove old timestamps
            payload.pop("iat", None)
            payload.pop("exp", None)
            
            # Create new token
            return self.create_token(payload, new_expires_in)
            
        except Exception as e:
            logger.error("Failed to refresh JWT token", error=str(e))
            raise
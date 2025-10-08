"""Application settings and configuration management."""

from functools import lru_cache
from typing import List, Optional

from pydantic import Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application configuration settings."""
    
    # Application
    environment: str = Field(default="development", env="ENVIRONMENT")
    debug: bool = Field(default=False, env="DEBUG")
    host: str = Field(default="0.0.0.0", env="HOST")
    port: int = Field(default=8000, env="PORT")
    workers: int = Field(default=4, env="WORKERS")
    
    # Security
    jwt_secret_key: str = Field(..., env="JWT_SECRET_KEY")
    admin_api_key: str = Field(..., env="ADMIN_API_KEY")
    service_api_key: Optional[str] = Field(None, env="SERVICE_API_KEY")
    
    # Redis Configuration
    redis_host_1: str = Field(..., env="REDIS_HOST_1")
    redis_host_2: str = Field(..., env="REDIS_HOST_2")
    redis_host_3: str = Field(..., env="REDIS_HOST_3")
    redis_password: Optional[str] = Field(None, env="REDIS_PASSWORD")
    redis_db: int = Field(default=0, env="REDIS_DB")
    
    # Blockchain Networks
    tolar_endpoint: str = Field(..., env="TOLAR_ENDPOINT")
    tolar_api_key: str = Field(..., env="TOLAR_API_KEY")
    alastria_endpoint: str = Field(..., env="ALASTRIA_ENDPOINT")
    alastria_api_key: str = Field(..., env="ALASTRIA_API_KEY")
    
    # Monitoring
    alert_webhook_url: Optional[str] = Field(None, env="ALERT_WEBHOOK_URL")
    log_level: str = Field(default="INFO", env="LOG_LEVEL")
    log_format: str = Field(default="json", env="LOG_FORMAT")
    
    # Performance
    max_concurrent_publications: int = Field(default=50, env="MAX_CONCURRENT_PUBLICATIONS")
    max_concurrent_replications: int = Field(default=20, env="MAX_CONCURRENT_REPLICATIONS")
    batch_size: int = Field(default=100, env="BATCH_SIZE")
    batch_timeout: int = Field(default=1000, env="BATCH_TIMEOUT")
    
    class Config:
        env_file = ".env"
        case_sensitive = False
        extra = "ignore"
    
    @property
    def redis_cluster_nodes(self) -> List[dict]:
        """Get Redis cluster node configuration."""
        return [
            {"host": self.redis_host_1, "port": 6379},
            {"host": self.redis_host_2, "port": 6379},
            {"host": self.redis_host_3, "port": 6379}
        ]
    
    @property
    def is_production(self) -> bool:
        """Check if running in production environment."""
        return self.environment.lower() == "production"
    
    @property
    def is_development(self) -> bool:
        """Check if running in development environment."""
        return self.environment.lower() == "development"
    
    def get_network_config(self, network_name: str) -> Optional[dict]:
        """Get configuration for specific network."""
        configs = {
            "tolar_hashnet": {
                "type": "websocket",
                "endpoint": self.tolar_endpoint,
                "api_key": self.tolar_api_key,
                "max_connections": 20,
                "rate_limit": 200000,
                "timeout": 30
            },
            "alastria": {
                "type": "json_rpc",
                "endpoint": self.alastria_endpoint,
                "api_key": self.alastria_api_key,
                "max_connections": 5,
                "rate_limit": 1000,
                "timeout": 30
            }
        }
        return configs.get(network_name)
    
    def validate_configuration(self) -> List[str]:
        """Validate configuration and return list of errors."""
        errors = []
        
        # Validate required fields
        if not self.jwt_secret_key or len(self.jwt_secret_key) < 32:
            errors.append("JWT_SECRET_KEY must be at least 32 characters")
        
        if not self.tolar_endpoint:
            errors.append("TOLAR_ENDPOINT is required")
        
        if not self.alastria_endpoint:
            errors.append("ALASTRIA_ENDPOINT is required")
        
        if not self.tolar_api_key:
            errors.append("TOLAR_API_KEY is required")
        
        if not self.alastria_api_key:
            errors.append("ALASTRIA_API_KEY is required")
        
        # Validate Redis configuration
        if not all([self.redis_host_1, self.redis_host_2, self.redis_host_3]):
            errors.append("All three Redis hosts must be configured")
        
        return errors


@lru_cache()
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()
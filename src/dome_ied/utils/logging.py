"""Structured logging configuration for DOME IED."""

import sys
import logging
import structlog
from typing import Any, Dict


def setup_logging(level: str = "INFO", format_type: str = "json") -> None:
    """Configure structured logging for the application."""
    
    # Configure standard logging first
    logging.basicConfig(
        level=getattr(logging, level.upper()),
        format="%(message)s",
    )
    
    processors = [
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="ISO"),
        structlog.processors.StackInfoRenderer(),
    ]
    
    if format_type == "json":
        processors.append(structlog.processors.JSONRenderer())
    else:
        processors.append(structlog.dev.ConsoleRenderer())
    
    structlog.configure(
        processors=processors,
        wrapper_class=structlog.make_filtering_bound_logger(
            getattr(logging, level.upper())
        ),
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=True,
    )


def get_logger(name: str):
    """Get a logger instance for the specified module."""
    return structlog.get_logger(name)


class ContextualLogger:
    """Logger with automatic context injection."""
    
    def __init__(self, component: str):
        self.logger = structlog.get_logger()
        self.component = component
    
    def info(self, message: str, **kwargs):
        self.logger.info(message, component=self.component, **kwargs)
    
    def error(self, message: str, **kwargs):
        self.logger.error(message, component=self.component, **kwargs)
    
    def warning(self, message: str, **kwargs):
        self.logger.warning(message, component=self.component, **kwargs)
    
    def debug(self, message: str, **kwargs):
        self.logger.debug(message, component=self.component, **kwargs)


# Component-specific loggers
def get_api_logger() -> ContextualLogger:
    return ContextualLogger("api")


def get_cache_logger() -> ContextualLogger:
    return ContextualLogger("cache")


def get_network_logger() -> ContextualLogger:
    return ContextualLogger("network_adapters")


def get_event_logger() -> ContextualLogger:
    return ContextualLogger("event_processing")
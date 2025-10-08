# Multi-stage build for DOME IED
FROM python:3.11-slim as base

# Set environment variables
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# Install system dependencies
RUN apt-get update && apt-get install -y \
    gcc \
    g++ \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Create application user
RUN groupadd -r dome && useradd -r -g dome dome

# Set work directory
WORKDIR /app

# Copy dependency files
COPY pyproject.toml ./
COPY README.md ./

# Install dependencies
RUN pip install -e .

# Development stage
FROM base as development

# Install development dependencies
RUN pip install -e ".[dev,performance]"

# Copy source code
COPY src/ ./src/
COPY tests/ ./tests/
COPY config/ ./config/

# Change ownership to dome user
RUN chown -R dome:dome /app

USER dome

# Expose development port
EXPOSE 8000

# Development command
CMD ["uvicorn", "dome_ied.api.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]

# Production stage
FROM base as production

# Copy only necessary files
COPY src/ ./src/
COPY config/production/ ./config/

# Change ownership to dome user
RUN chown -R dome:dome /app

USER dome

# Expose production port
EXPOSE 8000

# Health check
HEALTHCHECK --interval=30s --timeout=30s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:8000/api/v1/health || exit 1

# Production command
CMD ["uvicorn", "dome_ied.api.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "4"]
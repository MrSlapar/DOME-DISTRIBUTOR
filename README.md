# DOME Interchain Event Distributor

## Key Features

- **Multi-Network Distribution**: Publish events simultaneously to Tolar HashNET and Alastria networks
- **Event Deduplication**: Redis cluster-based caching prevents duplicate event propagation (>95% cache hit rate)
- **Circuit Breakers**: Built-in fault tolerance and network resilience mechanisms
- **Cross-Chain Replication**: Automatic event replication across blockchain networks
- **Subscription Management**: Unified webhook-based event subscription system
- **JWT Authentication**: Secure API access with token-based authentication
- **Real-time Monitoring**: Prometheus metrics and health check endpoints

## Architecture

The IED acts as a middleware layer between Desmos and multiple blockchain networks:

```
┌─────────────────────────────────────────────────────────┐
│                    Desmos / Client                      │
└────────────────────┬────────────────────────────────────┘
                     │ JWT Auth
                     ▼
┌─────────────────────────────────────────────────────────┐
│              DOME Interchain Event Distributor          │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐  │
│  │ EventRouter  │  │ CacheManager │  │ JWTHandler   │  │
│  └──────────────┘  └──────────────┘  └──────────────┘  │
│                          │                               │
│  ┌──────────────────────┴──────────────────────┐        │
│  │        Network Adapters (Circuit Breakers)  │        │
│  └──────────────────────────────────────────────┘       │
└───────────────┬─────────────────────┬───────────────────┘
                │                     │
       ┌────────▼─────────┐  ┌────────▼─────────┐
       │  Tolar HashNET   │  │    Alastria      │
       │  (200k TPS)      │  │  (Enterprise)    │
       └──────────────────┘  └──────────────────┘
```

### Core Components

- **EventDistributor**: Main orchestration class managing event lifecycle
- **EventRouter**: Intelligent routing with failure handling and network fallbacks
- **NetworkAdapters**: Blockchain-specific integrations with connection pooling
  - `TolarHashNetAdapter`: HTTP JSON-RPC adapter for Tolar HashNET
  - `AlastriaAdapter`: JSON-RPC adapter for Alastria (Ethereum-compatible)
- **CacheManager**: Redis cluster for event deduplication and state management
- **JWTHandler**: Token generation and validation for API authentication


## Quick Start

### Prerequisites

- Python 3.11+
- Redis cluster (3 nodes minimum)
- Access to Tolar HashNET and Alastria network endpoints
- Docker and Docker Compose (optional, for containerized deployment)

### Installation

```bash
# Clone the repository
git clone https://github.com/your-org/dome-interchain-event-distributor.git
cd dome-interchain-event-distributor

# Install development dependencies
make install-dev

# Create and configure environment
cp .env.example .env
# Edit .env with your configuration (API keys, endpoints, etc.)

# Start Redis cluster and application
make docker-compose-up
```

### Basic Usage

```bash
# Run application in development mode (with hot reload)
make run

# Run in production mode (4 workers)
make run-prod

# Check application health
curl http://localhost:8000/api/v1/health
```

### Publishing Events

```python
import requests

# Obtain JWT token (replace with your authentication method)
token = "your-jwt-token"

# Publish event to all networks
response = requests.post(
    "http://localhost:8000/api/v1/events",
    headers={"Authorization": f"Bearer {token}"},
    json={
        "event_type": "dome_event",
        "payload": {
            "data": "your event data"
        },
        "metadata": {
            "source": "desmos"
        }
    }
)

print(response.json())
```

## Configuration

Key environment variables (see `.env.example` for complete list):

```bash
# Security
JWT_SECRET_KEY=<32+ character secret key>
ADMIN_API_KEY=<admin access key>

# Redis Cluster (3 nodes required)
REDIS_HOST_1=localhost
REDIS_HOST_2=localhost
REDIS_HOST_3=localhost
REDIS_PASSWORD=<optional>

# Blockchain Networks
TOLAR_ENDPOINT=https://jsongw.testnet.tolar.io/jsonrpc
TOLAR_API_KEY=<your-tolar-api-key>
ALASTRIA_ENDPOINT=<alastria-rpc-endpoint>
ALASTRIA_API_KEY=<your-alastria-api-key>
```

## 🧪 Testing

```bash
# Run all tests
make test

# Run unit tests with coverage
make test-unit

# Run integration tests
make test-integration

# Run performance tests
make test-performance
```

## 🔧 Development

```bash
# Format code
make format

# Run linting
make lint

# Type checking
make type-check

# Security checks
make security-check
```

## Docker Deployment

```bash
# Start all services (app + Redis cluster + monitoring)
make docker-compose-up

# View logs
make docker-compose-logs

# Stop all services
make docker-compose-down
```

## Monitoring

- **Health Check**: `GET /api/v1/health`
- **Metrics**: `GET /metrics` (Prometheus format)
- **Grafana Dashboard**: http://localhost:3000 (when using docker-compose)

**Note**: This is an MVP implementation developed for the DOME project. 

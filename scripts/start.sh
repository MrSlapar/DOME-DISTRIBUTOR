#!/bin/bash
# DOME IED Startup Script

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

echo -e "${GREEN}🏢 DOME Interchain Event Distributor${NC}"
echo -e "${GREEN}====================================${NC}"

# Check if .env file exists
if [ ! -f .env ]; then
    echo -e "${YELLOW}⚠️  .env file not found. Creating from template...${NC}"
    cp .env.example .env
    echo -e "${RED}❌ Please edit .env file with your configuration before starting!${NC}"
    exit 1
fi

# Check if Docker is running
if ! docker info > /dev/null 2>&1; then
    echo -e "${RED}❌ Docker is not running. Please start Docker first.${NC}"
    exit 1
fi

# Load environment variables
source .env

echo -e "${YELLOW}🔧 Starting DOME IED services...${NC}"

# Start Redis cluster and wait for it to be ready
echo -e "${YELLOW}📊 Starting Redis cluster...${NC}"
docker-compose up -d redis-1 redis-2 redis-3

# Wait for Redis to be ready
echo -e "${YELLOW}⏳ Waiting for Redis cluster to be ready...${NC}"
sleep 10

# Initialize Redis cluster if needed
echo -e "${YELLOW}🔧 Initializing Redis cluster...${NC}"
docker-compose up redis-cluster-init

# Start monitoring services
echo -e "${YELLOW}📈 Starting monitoring services...${NC}"
docker-compose up -d prometheus grafana

# Start the main application
echo -e "${YELLOW}🚀 Starting DOME IED application...${NC}"
docker-compose up -d dome-ied

# Wait a moment for services to start
sleep 5

# Check service health
echo -e "${YELLOW}🩺 Checking service health...${NC}"

# Check Redis
if docker-compose exec -T redis-1 redis-cli -a "${REDIS_PASSWORD}" ping > /dev/null 2>&1; then
    echo -e "${GREEN}✅ Redis cluster is healthy${NC}"
else
    echo -e "${RED}❌ Redis cluster is not responding${NC}"
fi

# Check application
if curl -s http://localhost:8000/api/v1/health > /dev/null; then
    echo -e "${GREEN}✅ DOME IED application is healthy${NC}"
else
    echo -e "${RED}❌ DOME IED application is not responding${NC}"
fi

# Check Prometheus
if curl -s http://localhost:9090 > /dev/null; then
    echo -e "${GREEN}✅ Prometheus is healthy${NC}"
else
    echo -e "${YELLOW}⚠️  Prometheus is not responding${NC}"
fi

# Check Grafana
if curl -s http://localhost:3000 > /dev/null; then
    echo -e "${GREEN}✅ Grafana is healthy${NC}"
else
    echo -e "${YELLOW}⚠️  Grafana is not responding${NC}"
fi

echo -e "${GREEN}🎉 DOME IED startup complete!${NC}"
echo ""
echo -e "${GREEN}📋 Service URLs:${NC}"
echo -e "  🌐 API:        http://localhost:8000"
echo -e "  📖 API Docs:   http://localhost:8000/docs"
echo -e "  📊 Prometheus: http://localhost:9090"
echo -e "  📈 Grafana:    http://localhost:3000 (admin/admin)"
echo ""
echo -e "${GREEN}📝 Useful commands:${NC}"
echo -e "  View logs:     ${YELLOW}docker-compose logs -f${NC}"
echo -e "  Stop services: ${YELLOW}docker-compose down${NC}"
echo -e "  Check health:  ${YELLOW}curl http://localhost:8000/api/v1/health${NC}"
echo ""
echo -e "${GREEN}🔧 Development:${NC}"
echo -e "  Redis CLI:     ${YELLOW}make redis-cli${NC}"
echo -e "  Application logs: ${YELLOW}make logs${NC}"
echo -e "  Run tests:     ${YELLOW}make test${NC}"
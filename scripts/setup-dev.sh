#!/bin/bash
# Development Environment Setup Script

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

echo -e "${BLUE}🛠️  DOME IED Development Environment Setup${NC}"
echo -e "${BLUE}==========================================${NC}"

# Check Python version
echo -e "${YELLOW}🐍 Checking Python version...${NC}"
python_version=$(python3 --version 2>&1 | cut -d' ' -f2 | cut -d'.' -f1,2)
required_version="3.11"

if ! python3 -c "import sys; exit(0 if sys.version_info >= (3, 11) else 1)"; then
    echo -e "${RED}❌ Python 3.11+ is required. Found: Python ${python_version}${NC}"
    echo -e "${YELLOW}💡 Please install Python 3.11 or higher.${NC}"
    exit 1
else
    echo -e "${GREEN}✅ Python ${python_version} is compatible${NC}"
fi

# Check if virtual environment exists
if [ ! -d "venv" ]; then
    echo -e "${YELLOW}📦 Creating virtual environment...${NC}"
    python3 -m venv venv
fi

# Activate virtual environment
echo -e "${YELLOW}🔄 Activating virtual environment...${NC}"
source venv/bin/activate

# Upgrade pip
echo -e "${YELLOW}⬆️  Upgrading pip...${NC}"
pip install --upgrade pip

# Install dependencies
echo -e "${YELLOW}📦 Installing dependencies...${NC}"
pip install -e ".[dev,performance]"

# Setup pre-commit hooks
echo -e "${YELLOW}🪝 Setting up pre-commit hooks...${NC}"
pre-commit install

# Create .env file if it doesn't exist
if [ ! -f .env ]; then
    echo -e "${YELLOW}📝 Creating .env file from template...${NC}"
    cp .env.example .env
    echo -e "${GREEN}✅ .env file created. Please edit it with your configuration.${NC}"
else
    echo -e "${GREEN}✅ .env file already exists${NC}"
fi

# Check Docker
echo -e "${YELLOW}🐳 Checking Docker...${NC}"
if command -v docker &> /dev/null; then
    if docker info > /dev/null 2>&1; then
        echo -e "${GREEN}✅ Docker is running${NC}"
    else
        echo -e "${YELLOW}⚠️  Docker is installed but not running${NC}"
        echo -e "${YELLOW}💡 Please start Docker to use containerized services${NC}"
    fi
else
    echo -e "${YELLOW}⚠️  Docker is not installed${NC}"
    echo -e "${YELLOW}💡 Install Docker to use containerized services${NC}"
fi

# Check Docker Compose
if command -v docker-compose &> /dev/null; then
    echo -e "${GREEN}✅ Docker Compose is available${NC}"
else
    echo -e "${YELLOW}⚠️  Docker Compose is not available${NC}"
fi

# Run initial tests to verify setup
echo -e "${YELLOW}🧪 Running initial tests...${NC}"
if pytest tests/unit/test_models.py -v; then
    echo -e "${GREEN}✅ Initial tests passed${NC}"
else
    echo -e "${RED}❌ Initial tests failed${NC}"
    echo -e "${YELLOW}💡 Check the error output above${NC}"
fi

# Create necessary directories
echo -e "${YELLOW}📁 Creating necessary directories...${NC}"
mkdir -p logs
mkdir -p data
mkdir -p tmp

echo -e "${GREEN}🎉 Development environment setup complete!${NC}"
echo ""
echo -e "${GREEN}📋 Next steps:${NC}"
echo -e "  1. Edit ${YELLOW}.env${NC} file with your blockchain API keys"
echo -e "  2. Start services: ${YELLOW}./scripts/start.sh${NC}"
echo -e "  3. Run tests: ${YELLOW}make test${NC}"
echo -e "  4. Start development: ${YELLOW}make run${NC}"
echo ""
echo -e "${GREEN}🔧 Development commands:${NC}"
echo -e "  Start app:     ${YELLOW}make run${NC}"
echo -e "  Run tests:     ${YELLOW}make test${NC}"
echo -e "  Format code:   ${YELLOW}make format${NC}"
echo -e "  Type check:    ${YELLOW}make type-check${NC}"
echo -e "  Lint code:     ${YELLOW}make lint${NC}"
echo ""
echo -e "${GREEN}🐳 Docker commands:${NC}"
echo -e "  Start all:     ${YELLOW}make docker-compose-up${NC}"
echo -e "  Stop all:      ${YELLOW}make docker-compose-down${NC}"
echo -e "  View logs:     ${YELLOW}make logs${NC}"
echo ""
echo -e "${BLUE}💡 Remember to activate the virtual environment:${NC}"
echo -e "   ${YELLOW}source venv/bin/activate${NC}"
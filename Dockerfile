# AIO Agent — Production Dockerfile
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PIP_NO_CACHE_DIR=1

WORKDIR /app

# Install system dependencies (lxml needs build tools)
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    libxml2-dev \
    libxslt1-dev \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies
COPY pyproject.toml ./
RUN pip install --upgrade pip && \
    pip install -e ".[dev]"

# Copy source code
COPY src/ ./src/

# Expose FastAPI port
EXPOSE 8000

# Default command: run the API
CMD ["uvicorn", "aio_agent.api:app", "--host", "0.0.0.0", "--port", "8000"]

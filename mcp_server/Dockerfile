# Build stage
FROM python:3.12-slim

# Install uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

# Set working directory
WORKDIR /app

# Copy and install dependencies
COPY pyproject.toml .
RUN uv sync

# Copy application code
COPY app/ ./app/

# Expose port
EXPOSE 8000

# Use 'uv run' to ensure the environment is used
CMD ["uv", "run", "app/server.py"]

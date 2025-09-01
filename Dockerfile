# Multi-stage build for production-ready Django application
FROM python:3.11-slim as base

# Set environment variables
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Install system dependencies
RUN apt-get update && apt-get install -y \
    postgresql-client \
    gcc \
    python3-dev \
    libpq-dev \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Install uv
RUN pip install uv

# Set work directory
WORKDIR /app

# Copy dependency files first (for better caching)
COPY pyproject.toml uv.lock ./

# Generate requirements.txt using uv
RUN uv export --format requirements-txt --output-file requirements.txt

# Install Python dependencies from requirements.txt
RUN pip install -r requirements.txt

# Copy project files
COPY . .

# Note: Static files will be collected during runtime after migrations

# Create non-root user
RUN adduser --disabled-password --gecos '' appuser && \
    chown -R appuser:appuser /app
USER appuser

# Expose port
EXPOSE 8000

# Health check
HEALTHCHECK --interval=30s --timeout=30s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:8000/api/v1/health || exit 1

# Production stage
FROM base as production

# Run migrations and start server
CMD ["sh", "-c", "python manage.py migrate && gunicorn license_service.wsgi:application --bind 0.0.0.0:8000 --workers 4 --timeout 120"]

# Development stage
FROM base as development

# Install development dependencies
RUN pip install django-debug-toolbar==4.4.6 django-extensions==3.2.3 && \
    python -c "import django; print('Development: Django version:', django.get_version())"

# Run development server
CMD ["python", "manage.py", "runserver", "0.0.0.0:8000"]
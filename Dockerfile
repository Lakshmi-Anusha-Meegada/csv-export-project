FROM python:3.11-slim

WORKDIR /app

# Install system dependencies for PostgreSQL connection
RUN apt-get update && apt-get install -y \
    libpq-dev \
    gcc \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Install Python requirements
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# This ensures the folder exists for the robot to drop the CSVs into
RUN mkdir -p /app/exports

COPY . .

# Start the API
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8080"]
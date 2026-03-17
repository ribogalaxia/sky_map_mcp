FROM python:3.11-slim

WORKDIR /app

# Install build deps for pyswisseph
RUN apt-get update && apt-get install -y \
    gcc \
    libffi-dev \
    && rm -rf /var/lib/apt/lists/*

# Copy and install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy app code (includes ephe/ directory with ephemeris files)
COPY . .

ENV SWISSEPH_PATH=/app/ephe

EXPOSE 8000

CMD ["python", "server_http.py"]

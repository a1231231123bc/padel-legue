FROM python:3.11-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml ./
RUN pip install --upgrade pip setuptools wheel && \
    pip install -e "."

COPY . .

RUN adduser --disabled-password --gecos "" appuser
USER appuser

CMD ["python", "main.py"]

FROM python:3.12-slim

WORKDIR /app

# Install Node.js for building the React frontend
RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates build-essential && \
    curl -fsSL https://deb.nodesource.com/setup_22.x | bash - && \
    apt-get install -y --no-install-recommends nodejs && \
    rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY frontend/package*.json ./frontend/
RUN cd frontend && npm ci

COPY . .
RUN cd frontend && npm run build

# Download, preprocess, and train models at image build or startup
ENV PYTHONUNBUFFERED=1
EXPOSE 8000

CMD ["sh", "-c", "if [ ! -f models/artifacts/recommender_bundle.joblib ]; then python -m data.download && python -m data.preprocess && python -m models.train_all; fi && uvicorn api.main:app --host 0.0.0.0 --port ${PORT:-8000}"]

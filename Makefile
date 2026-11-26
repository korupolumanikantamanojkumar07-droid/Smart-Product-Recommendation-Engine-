.PHONY: install download preprocess train evaluate test dev api frontend clean

export PATH := $(HOME)/.local/bin:$(PATH)
VENV := .venv/bin
PYTHON := $(VENV)/python
PIP := $(VENV)/pip

install:
	python3 -m venv .venv
	$(PIP) install --upgrade pip
	$(PIP) install -r requirements.txt
	cd frontend && npm install

download:
	$(PYTHON) -m data.download

preprocess:
	$(PYTHON) -m data.preprocess
	$(PYTHON) -m data.eda

train:
	$(PYTHON) -m models.train_all

evaluate:
	$(PYTHON) -m evaluation.evaluate

pipeline: download preprocess train evaluate

test:
	$(VENV)/pytest -v tests/

api:
	$(VENV)/uvicorn api.main:app --host 0.0.0.0 --port 8000 --reload

frontend:
	cd frontend && npm run dev

dev:
	@echo "Starting Smart Product Recommendation Engine (FastAPI + React/Vite)..."
	@bash -c 'trap "kill 0" EXIT; \
		$(VENV)/uvicorn api.main:app --host 0.0.0.0 --port 8000 & \
		(cd frontend && npm run dev -- --host 0.0.0.0 --port 5173) & \
		wait'

clean:
	rm -rf models/artifacts/*.joblib models/artifacts/*.index data/processed/*.parquet

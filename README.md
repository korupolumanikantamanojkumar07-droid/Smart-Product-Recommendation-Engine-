# Buy Smart — Smart Product Recommendation & Price Comparison Engine

A production-style, full-stack personalized e-commerce recommendation & Indian marketplace price comparison system trained on **Amazon Reviews 2023 Multi-Category** (`Electronics`, `Home & Kitchen`, `Sports & Outdoors`, `Video Games`, `Appliances`, `Amazon Fashion`, and `All Beauty`), with **INR (₹)** pricing, **Continue with Google + local user persistence**, and **direct redirects + price-gap comparison across Amazon India, Flipkart, Myntra, AJIO, and Meesho**.

---

## Architecture

```mermaid
flowchart LR
    UI["React + Vite Storefront<br/>(TanStack Query, Framer Motion, Virtualized Grid)"]
    API["FastAPI + Uvicorn (Async)<br/>/recommend, /similar, /interaction, /checkout, /export/excel"]
    ENG["In-Memory Recommender Engine<br/>LRU Cache + Live Session Folding (<100ms)"]
    ML["Trained Models (Joblib + FAISS)<br/>Popularity | TF-IDF Content | Item/User KNN | ALS | NCF | Hybrid"]
    DATA["Parquet Feature Store<br/>products.parquet, train.parquet, test.parquet"]
    Q["Thread-Safe In-Memory Queue<br/>Background Writer (~1s Flush)"]
    XLSX["data/logs/activity_log.xlsx<br/>Users, Sign_Events, Interactions, Recs, Orders, Summary"]
    BAK["SQLite + CSV Backup<br/>activity_backup.db & csv_backup/"]

    UI <-->|REST JSON| API
    API --> ENG
    ENG <--> ML
    ML <--> DATA
    API -->|Non-blocking Enqueue| Q
    Q -->|Locked Atomic Write| XLSX
    Q -->|Mirror| BAK
    XLSX -->|POST /retrain/excel| ENG
```

---

## Project Structure

```text
smart-recommender/
├── config.yaml                  # Tuned hyperparameters, weights, Excel & API settings
├── config_loader.py             # Shared config & path resolver
├── requirements.txt             # Python 3.11+ dependencies
├── Makefile                     # Single-command pipeline, tests, and `make dev`
├── data/
│   ├── download.py              # Auto-downloads Amazon Reviews 2023 All_Beauty (+ manual guide)
│   ├── preprocess.py            # Cleaning, implicit weights, k-core filter, cold-start & temporal split
│   ├── eda.py                   # EDA summary JSON & PNG visualizations
│   ├── raw/                     # Downloaded .jsonl.gz files
│   ├── processed/               # Parquet files & dataset_stats.json
│   ├── eda/                     # EDA plots
│   └── logs/                    # activity_log.xlsx, activity_backup.db, csv_backup/
├── models/
│   ├── base.py                  # Sparse CSR mappings & score normalization
│   ├── popularity.py            # Time-decayed popularity + Bayesian rating baseline
│   ├── content_based.py         # TF-IDF + metadata + TruncatedSVD + FAISS IndexFlatIP
│   ├── collaborative.py         # Sparse Item-KNN & User-KNN with shrinkage
│   ├── als_model.py             # implicit ALS + FAISS item factors + live user fold-in
│   ├── ncf.py                   # Bonus PyTorch Neural Collaborative Filtering (NeuMF)
│   ├── hybrid.py                # Tunable adaptive ensemble
│   ├── train_all.py             # Trains all 7 models & saves joblib bundle
│   └── recommender_engine.py    # <100ms in-memory serving + live Excel reload
├── evaluation/
│   ├── metrics.py               # Precision, Recall, MAP, NDCG, HitRate, Coverage, Diversity, Novelty
│   ├── evaluate.py              # Offline eval, cold-start checks, hyperparameter tuning, charts, report
│   ├── report.md                # Evaluation findings
│   └── model_comparison.png     # Visual model benchmark
├── api/
│   ├── main.py                  # FastAPI endpoints & SVG placeholder fallback
│   ├── excel_logger.py          # Queued thread-safe openpyxl writer with formulas & rotation
│   ├── auth.py                  # SQLite salted PBKDF2 auth store
│   └── schemas.py               # Pydantic validation schemas
├── frontend/                    # React + Vite + TypeScript + Tailwind CSS storefront
├── notebooks/
│   └── eda_and_evaluation.ipynb # Reproducible EDA & benchmark notebook
└── tests/
    ├── test_excel_logger.py     # Concurrent write & corrupt-file recovery tests
    ├── test_models_and_metrics.py
    └── test_api.py              # End-to-end FastAPI integration tests
```

---

## Step-by-Step Run Instructions

### 1. Install Dependencies
```bash
make install
```
*(Or manually create `.venv`, run `pip install -r requirements.txt`, and `cd frontend && npm install`.)*

### 2. Download Dataset, Preprocess, Train & Evaluate
```bash
make pipeline
```
**Manual Download Backup** (if network/proxy blocks automatic download):
1. Download [`All_Beauty.jsonl.gz`](https://mcauleylab.ucsd.edu/public_datasets/data/amazon_2023/raw/review_categories/All_Beauty.jsonl.gz) and [`meta_All_Beauty.jsonl.gz`](https://mcauleylab.ucsd.edu/public_datasets/data/amazon_2023/raw/meta_categories/meta_All_Beauty.jsonl.gz).
2. Place both files in `data/raw/`.
3. Run `make preprocess && make train && make evaluate`.

### 3. Run the Full-Stack App (Single Command)
```bash
make dev
```
- **Storefront UI**: http://localhost:5173
- **FastAPI Docs**: http://localhost:8000/docs
- **Demo Account**: `maya@buysmart.in` / `Password123!` (or **Continue with Google**, or switch to historical Amazon user IDs in the profile dropdown)

### 4. Run Tests
```bash
make test
```

---

## Real-Time Excel Logging (`data/logs/activity_log.xlsx`)

Every auth and storefront event is enqueued non-blockingly and flushed within ~1 second to `activity_log.xlsx` (plus mirrored to SQLite & CSV backups):
- **Sheets**: `Users`, `Sign_Events` (anonymized IP + browser), `Interactions` (`view`, `click`, `wishlist`, `add-to-cart`, `remove-from-cart`, `purchase`, `rating`), `Recommendations_Log`, `Orders`, and `Summary` (live Excel `COUNTA`/`COUNTIF`/`SUM` formulas).
- **Resilience**: Thread-safe `fcntl` file locking + atomic replace, retry/temp fallback if open in Excel, corruption backup recovery, and automatic file rotation past 50,000 rows.
- **Download / Retrain**: Available via `GET /export/excel`, `POST /retrain/excel`, and directly in the **Analytics & Excel** dashboard.

---

## Future Improvements

1. **Real-Time Online Learning**: Stream interactions via Kafka/Redpanda to incrementally update ALS user/item factors and sequential session embeddings (GRU4Rec / SASRec) without batch retraining.
2. **Multi-Armed Bandits & A/B Testing**: Introduce Thompson Sampling / Contextual Bandits to balance exploration vs. exploitation across model variants and log experiment arms in `Recommendations_Log`.
3. **Deep Two-Tower Retrieval & Re-ranking**: Train a Two-Tower neural retriever (text + image CLIP embeddings + behavioral features) paired with a LightGBM/DCN cross-feature re-ranker.
4. **Horizontal Scaling**: Externalize the in-memory LRU cache to Redis, serve FAISS IVF-PQ indices on dedicated vector nodes, and shard parquet/feature tables via DuckDB or Feast.

# SocialScope

**SocialScope** is a CPU-first, offline-capable **real-time social intelligence and narrative analytics platform**. It ingests multi-platform social streams, enriches posts with multilingual NLP (English, Hindi/Devanagari, and 6+ additional languages), detects coordinated inauthentic behavior (CIB) and temporal volume spikes, builds actor interaction networks, and presents evidence-backed alerts across an interactive React analyst dashboard.

---

## Key Capabilities

- **Multilingual NLP Pipeline (`ml/`)**
  - **Language Identification (`ml/language/detector.py`):** `langid` 1.1.6 with a Devanagari Unicode script fallback (`hi` vs. `mr` disambiguation) and Arabic fallback, returning `und` (`insufficient_text` / `uncertain`) when confidence is low.
  - **Sentiment Analysis (`ml/sentiment/predictor.py`):** Quantized INT8 ONNX `twitter-xlm-roberta-base-sentiment-ONNX` running locally on CPU (`~31–38 ms/post` warm latency) across `ar`, `en`, `fr`, `de`, `hi`, `it`, `es`, `pt` with temperature/bias score calibration and 256-token truncation tracking.
  - **Emotion, Stance & Contagion Risk (`ml/emotion/predictor.py`):** Bilingual English/Hindi affective scoring with negation handling and lexical-evidence-gated `is_contagion_risk` flagging (avoiding false alarms on ordinary negative complaints).
  - **Named Entity Recognition (`ml/ner/extractor.py`):** Deterministic multilingual extractor for `PERSON`, `ORGANIZATION`, `LOCATION`, `INFRASTRUCTURE`, `SECURITY_THREAT`, and `HASHTAG` entities with URL span exclusion and multi-word Title-Case phrase priority.
- **Topic Clustering & Labeling (`ml/embeddings/`, `ml/topics/`)**
  - Deterministic L2-normalized TF-IDF + `TruncatedSVD` embeddings (`TextEmbedder`) with English/Hindi stop words and Devanagari-safe tokenization.
  - Agglomerative cosine clustering (`TopicClusterer`) and clean keyword/exemplar labeling (`TopicLabeler`) that strips URLs and `@mentions`.
- **Temporal Trend Radar (`ml/trends/detector.py`)**
  - Outlier-resistant EWMA baseline tracking and Z-score anomaly detection that preserves baseline stability across multi-period and plateau surges.
- **Network Graph, CIB & Attention Scoring (`graph/`, `ml/attention/`, `ml/audience/`)**
  - Directed actor interaction graphs (`networkx`) with PageRank, betweenness centrality, and community partitioning serialized for Cytoscape.js.
  - Coordinated Inauthentic Behavior (`CIBDetector`) checking cross-actor copypasta and synchronized posting windows.
  - Composite 0–100 `AttentionEngine` threat scoring with Patient Zero attribution and evidence dossiers.
- **FastAPI Backend & Authenticated Workspaces (`backend/`)**
  - Versioned `/v1` workspace-scoped API with session authentication, RBAC (`viewer`, `analyst`, `admin`), workspace invites, rate limiting, cursor-paginated evidence queries, and async report exports.
  - Durable lease-based background workers (`scripts/replay_worker.py`, `scripts/nlp_worker.py`, `scripts/analytics_worker.py`) backed by PostgreSQL 17.
- **17-Screen Analyst Dashboard (`frontend/`)**
  - React 19 + Vite + Cytoscape.js UI covering Overview, Trend Radar, Topic Explorer, Narrative Timeline, Audience, Network, Alerts, Investigations, Reports, Sources & Replay, Platform Comparison, and 6 per-platform views (Reddit, YouTube, Telegram, X, Instagram, Facebook). Works both against the live FastAPI backend and in Standalone Demo mode.

---

## Project Structure

```text
SocialScope/
├── backend/
│   ├── app/
│   │   ├── api/            # FastAPI routers (/v1, analytics, datasets, events, replays)
│   │   ├── db/migrations/  # Versioned PostgreSQL schema migrations (001–006)
│   │   ├── schemas/        # CanonicalEvent Pydantic validation
│   │   └── services/       # Auth, datasets, exports, investigations, snapshots, rate limits
├── connectors/             # Live & batch normalizers (Reddit, YouTube, Telegram, CSV/JSON)
├── data/
│   ├── samples/            # Synthetic checks, live YouTube sample, ML benchmark suite
│   └── schemas/            # JSON Schema for CanonicalEvent
├── docs/
│   ├── experiments/        # Smoke check & comprehensive ML evaluation JSON/MD reports
│   └── fixtures/           # Pilot platform fixtures & OpenAPI v1 spec
├── frontend/               # React 19 + Vite + Cytoscape.js analyst workspace
├── graph/                  # NetworkX interaction graph builder & Cytoscape serializer
├── ml/                     # Language, sentiment, emotion, NER, embeddings, topics, trends, attention, audience, evaluation
├── pipelines/              # Background NLP & durable snapshot analytics pipelines
├── scripts/                # CLI workers, DB setup/migrations, dataset import, live ingestion, ML evals
└── tests/                  # Unit (tests/unit), API (tests/api), and DB integration (tests/integration) suites
```

---

## Quickstart

### 1. Prerequisites
- **Python 3.11+**
- **Node.js 18+** (for the React/Vite dashboard)
- **PostgreSQL 14–17** (optional for Standalone Demo mode; required for persistence, workers, and `/v1` workspaces)

### 2. Install Dependencies & Download ML Weights

```bash
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# Linux / macOS:
# source .venv/bin/activate

pip install -r requirements.txt
python -m scripts.download_models
```

This downloads the quantized ONNX sentiment model artifacts (`config.json`, `tokenizer.json`, `model_quantized.onnx`) into `.runtime/models/sentiment/`.

### 3. Build or Run the Frontend

```bash
npm ci --prefix frontend
npm run build --prefix frontend
```

For active UI development with hot reload (proxies `/analytics`, `/events`, `/replays`, and `/ready` to `http://127.0.0.1:8000`):

```bash
npm run dev --prefix frontend
# Open http://127.0.0.1:5173/
```

### 4. Run the Application

**Option A — Standalone / Demo Mode (no database required):**

```bash
python -m scripts.serve
# Dashboard & API: http://127.0.0.1:8000
# Health check:    http://127.0.0.1:8000/health
```

**Option B — With Local Managed PostgreSQL (`scripts.run_with_db`):**

```bash
# Optional on Debian cloud workspace: python -m scripts.setup_cloud_postgres
python -m scripts.run_with_db python -m scripts.serve
```

**Option C — With External PostgreSQL (`DATABASE_URL`):**

```bash
# Set DATABASE_URL in .env or shell environment
python -m scripts.migrate
python -m scripts.import_dataset data/samples/synthetic_events.json --dataset-name synthetic-foundation
python -m scripts.serve
```

When `DATABASE_URL` is set, `scripts.serve` automatically starts the API along with `scripts.replay_worker`, `scripts.nlp_worker`, and `scripts.analytics_worker`.

---

## Live Ingestion & Historical Replay

Ingest live public data via CLI connectors (`connectors/`):

```bash
# YouTube channel feed (zero-auth RSS mode or YOUTUBE_API_KEY)
python -m scripts.ingest_live --platform youtube --target UC_x5XG1OV2P6uZZ5FSM9Ttw --mode rss --limit 15 --output-json data/samples/live_youtube.json

# Reddit (requires REDDIT_CLIENT_ID & REDDIT_CLIENT_SECRET in .env)
python -m scripts.ingest_live --platform reddit --target cybersecurity --limit 25 --save-db

# Telegram (requires TELEGRAM_BOT_TOKEN or public channel mode)
python -m scripts.ingest_live --platform telegram --target news_updates --mode bot --limit 20 --api-url http://127.0.0.1:8000
```

Historical replay (`POST /replays`) streams timestamp-ordered snapshots into PostgreSQL at configurable speed (`speed` multiplier or `immediate: true`) with pause, resume, and cancel controls.

---

## ML Evaluation & Benchmarks

Run the NLP smoke check and full ML evaluation suite:

```bash
# 12-sample bilingual EN/HI smoke check -> docs/experiments/nlp_smoke_results.json
python -m scripts.evaluate_nlp

# Comprehensive ML benchmark -> docs/experiments/ml_comprehensive_evaluation.json
python -m ml.evaluation.experiment_runner
```

Latest verified benchmark results (`docs/experiments/ml_comprehensive_evaluation.json` & `tests/unit`):
- **Smoke Check (`nlp_synthetic_checks.json`, 12 EN/HI samples):** `100.0%` language accuracy, `100.0%` sentiment accuracy, `1.0000` macro F1, `31.48 ms` warm mean latency.
- **Multilingual Benchmark (`ml_benchmark_suite.json`, 20 cases across `en`, `hi`, `es`, `fr`, `ar`, `und`):** `100.0%` language accuracy, `94.74%` sentiment accuracy (`0.9568` macro F1), `0.1175` Brier score, `0.0879` ECE, `37.49 ms` warm mean latency.
- **Contagion Risk Detection:** `1.0000` F1 (`0` false positives on mundane complaints).
- **NER Extraction:** `1.0000` F1 across benchmark cases (`0` URL leaks).
- **Topic Clustering & Labeling:** `5` clean EN/HI clusters (`0.1689` silhouette, `0` URL-leak clusters on both benchmark suite and `live_youtube.json`).
- **Trend Spike Detection:** `1.0000` precision / `1.0000` recall / `1.0000` F1 across sudden, sustained, and plateau spike scenarios.

---

## API Overview

Interactive OpenAPI docs are available at `/docs` when the backend is running.

### System
- `GET /health` — Process liveness check
- `GET /ready` — PostgreSQL schema readiness check

### Authenticated Workspace API (`/v1`)
- **Auth & Workspaces:** `POST /v1/auth/register`, `POST /v1/auth/session`, `DELETE /v1/auth/session`, `GET /v1/auth/me`, `GET/POST /v1/workspaces`, `POST /v1/workspaces/{wid}/invites`, `POST /v1/invites/{token}/accept`
- **Datasets & Jobs:** `GET/POST /v1/workspaces/{wid}/datasets`, `POST /v1/workspaces/{wid}/datasets/{dataset_id}/versions/imports`, `GET /v1/workspaces/{wid}/jobs/{job_id}`, `POST /v1/workspaces/{wid}/jobs/{job_id}/cancel`
- **Analytics & Evidence:** Workspace-scoped overview, cursor-paginated evidence, topics, trends, network, alerts, platform views, investigations/decisions, and async report exports.

### Local / Legacy Routes (`ALLOW_LEGACY_ROUTES=true`)
- **Events:** `POST /events/import`, `GET /events/query`
- **Datasets & Jobs:** `GET/POST /datasets`, `GET /datasets/{dataset_id}`, `POST /datasets/{dataset_id}/versions/imports`, `GET /jobs/{job_id}`, `POST /jobs/{job_id}/cancel`
- **Replays:** `GET/POST /replays`, `GET /replays/{replay_id}`, `POST /replays/{replay_id}/{pause|resume|cancel}`
- **Analytics:** `GET /analytics/overview`, `GET /analytics/events`, `GET /analytics/topics`, `GET /analytics/trends`, `GET /analytics/network`, `GET /analytics/alerts`, `GET /analytics/audience`, `GET /analytics/narrative`, `GET /analytics/sources`, `GET /analytics/compare`, `GET /analytics/platforms/{platform}`, `GET/POST /analytics/investigations`, `GET /analytics/reports/{alert_id}`

---

## Testing

```bash
# Fast offline unit tests (46 tests covering ML, graph, connectors, datasets, events)
python -m unittest discover -s tests/unit -v

# API tests (requires PostgreSQL / DATABASE_URL)
python -m unittest discover -s tests/api -v

# Isolated DB integration tests (uses run_with_db or DATABASE_URL)
python -m scripts.run_with_db python -m unittest discover -s tests/integration -v
```

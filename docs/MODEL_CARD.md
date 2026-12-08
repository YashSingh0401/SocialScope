# SocialScope Model Card

## Model Inventory & Upstream Provenance

| Component | Identifier / Algorithm | Upstream Revision | License |
| :--- | :--- | :--- | :--- |
| **Language Detection** | `langid` (1.1.6) + Devanagari Unicode fallback | Pinned in `requirements.txt` | BSD-2-Clause |
| **Multilingual Sentiment** | `onnx-community/twitter-xlm-roberta-base-sentiment-ONNX` (INT8) | `3112e85dea04f0019bf01282916588e3c9dd9bc8` | MIT / CardiffNLP |
| **Topic Clustering** | `TextEmbedder` (TF-IDF + SVD L2) + Agglomerative Linkage | `socialscope-analytics-1.0` | Internal / Apache-2.0 |
| **Trend Detection** | EWMA Moving Baseline (`alpha=0.3`, `spike_threshold=1.5`) | `socialscope-analytics-1.0` | Internal |
| **Attention Ranker** | Weighted multi-signal sum (`growth`, `sentiment`, `network`, `cross_platform`, `cib`) | `socialscope-analytics-1.0` | Internal |

## Intended Use & Limitations
- Designed for **human-in-the-loop analyst triage** across Reddit, YouTube, Telegram, X, Instagram, and Facebook datasets.
- **256-token truncation** applies to ONNX sentiment inference; long posts may have truncated tail context.
- Posts with insufficient language confidence or unsupported languages return `sentiment_status: "unavailable"` instead of forcing a `neutral` guess.
- **Timing and text similarity** signals (CIB indicators) are treated strictly as prompts for human review, not automated attribution proof.

## Operational Monitoring & Rollback
- Track `unavailable_rate`, language mix (`en`, `hi`, `und`), annotation delay, and worker failure rates per source.
- Published snapshots record `run_id`, `model_version`, `algorithm_version`, `input_snapshot`, and `parameters` in PostgreSQL `model_runs`.
- Rollback to a prior published `model_run` is supported by pinning `dataset_version` or restoring `status = 'published'` on the previous run ID.

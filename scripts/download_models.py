"""Download immutable model artifacts; no remote Python code is executed."""
import hashlib
import json
import os
import urllib.request
from pathlib import Path

from ml.sentiment.registry import MODEL_DIR as SENTIMENT_DIR, MODEL_ID as SENTIMENT_ID, REVISION as SENTIMENT_REV

MODELS_ROOT = Path(__file__).resolve().parents[1] / ".runtime" / "models"


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _download_artifact(
    model_dir: Path,
    model_id: str,
    revision: str,
    files: dict[str, str],
    skip_if_present: bool = True,
):
    """Download remote repo_path -> local_name files from HuggingFace Hub with SHA-256 manifest."""
    model_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = model_dir / "manifest.json"
    if skip_if_present and all((model_dir / local_name).exists() for local_name in files.values()):
        print(f"Skipping {model_dir.name}: artifacts already present", flush=True)
        return

    manifest = {"model_id": model_id, "revision": revision, "files": {}}
    for remote_path, local_name in files.items():
        target = model_dir / local_name
        if skip_if_present and target.exists():
            manifest["files"][local_name] = _sha256_file(target)
            continue
        temp = target.with_suffix(target.suffix + ".download")
        url = f"https://huggingface.co/{model_id}/resolve/{revision}/{remote_path}"
        print(f"Downloading {model_id}/{remote_path} -> {target}...", flush=True)
        urllib.request.urlretrieve(url, temp)
        temp.replace(target)
        manifest["files"][local_name] = _sha256_file(target)
        print(f"Downloaded {local_name}", flush=True)

    manifest_path.write_text(json.dumps(manifest, indent=2))
    print(f"Manifest written for {model_dir}", flush=True)


def main():
    # 1. Sentiment model (pinned quantized ONNX from registry)
    _download_artifact(
        SENTIMENT_DIR,
        SENTIMENT_ID,
        SENTIMENT_REV,
        {
            "config.json": "config.json",
            "tokenizer.json": "tokenizer.json",
            "onnx/model_quantized.onnx": "model_quantized.onnx",
        },
    )

    # 2. Emotion model (English DistilRoBERTa quantized ONNX, 78.9 MB)
    _download_artifact(
        MODELS_ROOT / "emotion",
        "onnx-community/emotion-english-distilroberta-base-ONNX",
        "main",
        {
            "config.json": "config.json",
            "tokenizer.json": "tokenizer.json",
            "onnx/model_quantized.onnx": "model_quantized.onnx",
        },
    )

    # 3. Embedding model (multilingual MiniLM-L12 INT8 AVX2 ONNX, 113 MB)
    use_english_only = os.environ.get("SOCIALSCOPE_EMBEDDER_MODEL", "") == "all-MiniLM-L6-v2"
    if use_english_only:
        _download_artifact(
            MODELS_ROOT / "embeddings",
            "sentence-transformers/all-MiniLM-L6-v2",
            "main",
            {
                "config.json": "config.json",
                "tokenizer.json": "tokenizer.json",
                "onnx/model_quint8_avx2.onnx": "model.onnx",
            },
        )
    else:
        _download_artifact(
            MODELS_ROOT / "embeddings",
            "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
            "main",
            {
                "config.json": "config.json",
                "tokenizer.json": "tokenizer.json",
                "onnx/model_quint8_avx2.onnx": "model.onnx",
            },
        )

    # 4. Multilingual NER model (BERT base multilingual cased NER INT8 ONNX, ~170 MB)
    _download_artifact(
        MODELS_ROOT / "ner",
        "Xenova/bert-base-multilingual-cased-ner-hrl",
        "main",
        {
            "config.json": "config.json",
            "tokenizer.json": "tokenizer.json",
            "onnx/model_quantized.onnx": "model_quantized.onnx",
        },
    )

    # 5. Toxicity ONNX presence check (already locally exported in .runtime/models/toxicity)
    toxicity_dir = MODELS_ROOT / "toxicity"
    if (toxicity_dir / "model.onnx").exists():
        print("Skipping toxicity: local ONNX model already present", flush=True)
    else:
        print("Notice: toxicity ONNX model missing in .runtime/models/toxicity; export unitary/toxic-bert if needed.", flush=True)


if __name__ == "__main__":
    main()
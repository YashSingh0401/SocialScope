"""Comprehensive ML evaluation and benchmarking experiment runner."""
import json
import time
from pathlib import Path
from statistics import mean

from ml.pipeline import Analyzer
from ml.embeddings.embedder import TextEmbedder
from ml.topics.clustering import TopicClusterer
from ml.topics.labeling import TopicLabeler
from ml.trends.detector import TrendDetector
from ml.attention.calibration import AttentionCalibrator
from ml.evaluation.sentiment_metrics import evaluate_sentiment_predictions
from ml.evaluation.topic_metrics import evaluate_topic_clustering
from ml.evaluation.trend_metrics import evaluate_trend_detector

_URL_LEAK_TOKENS = {'http', 'https', 'goo', 'gle', 'youtu', 'www'}


def _evaluate_nlp_cases(analyzer: Analyzer, cases: list[dict], calibrated: bool = False) -> dict:
    sent_preds = []
    latencies = []
    ner_tp = ner_fp = ner_fn = 0
    contagion_tp = contagion_fp = contagion_fn = contagion_tn = 0
    lang_correct = 0

    for row in cases:
        t0 = time.perf_counter()
        res = analyzer.analyze(row['text'])
        latencies.append((time.perf_counter() - t0) * 1000)

        exp_lang = row['language']
        pred_lang = res['language']
        if exp_lang == pred_lang:
            lang_correct += 1

        if row.get('sentiment') is not None:
            pred_score = res.get('calibrated_score') if calibrated else res.get('sentiment_score')
            sent_preds.append({
                'expected_sentiment': row['sentiment'],
                'predicted_sentiment': res.get('sentiment'),
                'calibrated_score': pred_score,
                'expected_language': exp_lang,
                'predicted_language': pred_lang,
                'language': exp_lang,
                'probabilities': res.get('probabilities', {}),
                'text': row['text']
            })

        if 'contagion_risk' in row:
            exp_c = bool(row['contagion_risk'])
            pred_c = bool(res.get('is_contagion_risk'))
            if exp_c and pred_c:
                contagion_tp += 1
            elif not exp_c and pred_c:
                contagion_fp += 1
            elif exp_c and not pred_c:
                contagion_fn += 1
            else:
                contagion_tn += 1

        if 'expected_entities' in row:
            exp_set = {e.lower() for e in row['expected_entities']}
            pred_set = {e['text'].lower() for e in res.get('entities', [])}
            ner_tp += len(exp_set & pred_set)
            ner_fp += len(pred_set - exp_set)
            ner_fn += len(exp_set - pred_set)

    sent_eval = evaluate_sentiment_predictions(sent_preds)
    warm_latencies = latencies[1:] if len(latencies) > 1 else latencies
    warm_sorted = sorted(warm_latencies)
    p95_idx = min(len(warm_sorted) - 1, int(len(warm_sorted) * 0.95))

    c_prec = contagion_tp / (contagion_tp + contagion_fp) if (contagion_tp + contagion_fp) else 0.0
    c_rec = contagion_tp / (contagion_tp + contagion_fn) if (contagion_tp + contagion_fn) else 0.0
    c_f1 = (2 * c_prec * c_rec) / (c_prec + c_rec) if (c_prec + c_rec) else 0.0

    n_prec = ner_tp / (ner_tp + ner_fp) if (ner_tp + ner_fp) else 0.0
    n_rec = ner_tp / (ner_tp + ner_fn) if (ner_tp + ner_fn) else 0.0
    n_f1 = (2 * n_prec * n_rec) / (n_prec + n_rec) if (n_prec + n_rec) else 0.0

    return {
        'total_samples': len(cases),
        'language_accuracy': round(lang_correct / len(cases), 4) if cases else 0.0,
        'sentiment_accuracy': sent_eval.get('accuracy', 0.0),
        'sentiment_macro_f1': sent_eval.get('macro_f1', 0.0),
        'sentiment_calibration': sent_eval.get('calibration'),
        'language_slices': sent_eval.get('language_slice_metrics', {}),
        'confusion_matrix': sent_eval.get('confusion_matrix', {}),
        'contagion_metrics': {
            'precision': round(c_prec, 4),
            'recall': round(c_rec, 4),
            'f1': round(c_f1, 4),
            'false_positives': contagion_fp,
            'false_negatives': contagion_fn,
        },
        'ner_metrics': {
            'precision': round(n_prec, 4),
            'recall': round(n_rec, 4),
            'f1': round(n_f1, 4),
            'tp': ner_tp,
            'fp': ner_fp,
            'fn': ner_fn,
        },
        'cold_start_ms': round(latencies[0], 2) if latencies else 0.0,
        'warm_mean_latency_ms': round(mean(warm_latencies), 2) if warm_latencies else 0.0,
        'warm_p95_latency_ms': round(warm_sorted[p95_idx], 2) if warm_sorted else 0.0,
    }


def _evaluate_topics(events: list[dict], distance_threshold: float = 0.95) -> dict:
    embedder = TextEmbedder()
    texts = [e.get('text', '') for e in events]
    embeddings = embedder.fit_transform(texts)
    clusterer = TopicClusterer(embedder=embedder, min_samples=2, distance_threshold=distance_threshold)
    cluster_res = clusterer.cluster_events(events)
    labeler = TopicLabeler(top_k_keywords=5)

    id_to_idx = {str(e['event_id']): i for i, e in enumerate(events)}
    lbl_list = [-1] * len(events)
    cluster_labels = []
    url_leak_count = 0

    for cid, c_info in cluster_res['clusters'].items():
        ev_list = cluster_res['cluster_events'][cid]
        for e in ev_list:
            lbl_list[id_to_idx[str(e['event_id'])]] = cid
        lbl = labeler.label_cluster(ev_list, c_info.get('centroid'))
        cluster_labels.append({'cluster_id': cid, 'size': c_info['size'], 'label': lbl['label'], 'keywords': lbl['keywords']})
        kw_tokens = set(' '.join(lbl['keywords']).lower().split())
        if kw_tokens.intersection(_URL_LEAK_TOKENS):
            url_leak_count += 1

    metrics = evaluate_topic_clustering(embeddings, lbl_list)
    metrics['url_leak_clusters'] = url_leak_count
    metrics['cluster_labels'] = cluster_labels
    return metrics


def run_full_evaluation():
    """Runs all ML benchmark experiments and writes forensic report."""
    root = Path(__file__).resolve().parents[2]
    experiments_dir = root / 'docs/experiments'
    experiments_dir.mkdir(parents=True, exist_ok=True)

    print("=================================================================")
    print("      SOCIALSCOPE AI/ML FORENSIC BENCHMARK & EVALUATION         ")
    print("=================================================================")

    analyzer = Analyzer()

    # 1. Synthetic Smoke Check (12 samples)
    smoke_samples = json.loads((root / 'data/samples/nlp_synthetic_checks.json').read_text(encoding='utf-8'))
    smoke_eval = _evaluate_nlp_cases(analyzer, smoke_samples)

    # 2. Expanded Multilingual, Contagion, Calibration & NER Benchmark
    suite = json.loads((root / 'data/samples/ml_benchmark_suite.json').read_text(encoding='utf-8'))
    benchmark_eval = _evaluate_nlp_cases(analyzer, suite['nlp_cases'], calibrated=True)
    # 3. Phase 1 Robustness Benchmark (Hinglish, sarcasm, code-switching)
    phase1_cases = json.loads((root / 'data/samples/new_benchmark_cases.json').read_text(encoding='utf-8'))
    phase1_eval = _evaluate_nlp_cases(analyzer, phase1_cases['nlp_cases'])
    # Merge both benchmarks for comprehensive reporting
    combined_eval = _evaluate_nlp_cases(analyzer, suite['nlp_cases'] + phase1_cases['nlp_cases'])

    # 3. Topic Clustering Benchmark (Multi-topic suite + real YouTube sample)
    topic_eval = _evaluate_topics(suite['topic_cases'])
    # 4. Phase 1 Robustness Benchmark (Hinglish, sarcasm, code-switching)
    phase1_cases = json.loads((root / 'data/samples/new_benchmark_cases.json').read_text(encoding='utf-8'))
    phase1_eval = _evaluate_nlp_cases(analyzer, phase1_cases['nlp_cases'])
    # Merge both benchmarks for comprehensive reporting
    combined_eval = _evaluate_nlp_cases(analyzer, suite['nlp_cases'] + phase1_cases['nlp_cases'])
    youtube_raw = json.loads((root / 'data/samples/live_youtube.json').read_text(encoding='utf-8'))
    youtube_events = [{'event_id': d['source_id'], 'text': d['text']} for d in youtube_raw]
    youtube_topic_eval = _evaluate_topics(youtube_events)

    # 4. Trend Spike Detection Benchmark (sudden, sustained plateau, and noise suites)
    trend_suites_report = {}
    all_tp_recalls = []
    for ts in suite['trend_suites']:
        det = TrendDetector(
            spike_growth_threshold=ts['spike_growth_threshold'],
            min_spike_volume=ts['min_spike_volume']
        )
        res = det.analyze_topic_timeline(ts['timeline'])
        ev = evaluate_trend_detector(res, ground_truth_spikes=ts['ground_truth_spikes'])
        trend_suites_report[ts['name']] = ev
        if ts['ground_truth_spikes']:
            all_tp_recalls.append(ev.get('spike_recall', 0.0))

    primary_trend_eval = trend_suites_report['sudden_and_sustained_surge']

    # 5. Attention Calibrator check
    calibrator = AttentionCalibrator()
    cal_eval = calibrator.calibrate_weights([
        {'attention_score': 82, 'expected_severity': 'CRITICAL'},
        {'attention_score': 60, 'expected_severity': 'HIGH'},
        {'attention_score': 35, 'expected_severity': 'MEDIUM'},
        {'attention_score': 12, 'expected_severity': 'LOW'},
    ])

    report = {
        'timestamp': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
        'nlp_smoke_evaluation': smoke_eval,
        'nlp_benchmark_evaluation': benchmark_eval,
        'topic_clustering_evaluation': topic_eval,
        'youtube_topic_evaluation': youtube_topic_eval,
        'trend_detection_evaluation': primary_trend_eval,
        'trend_suites_evaluation': trend_suites_report,
        'attention_calibration_evaluation': cal_eval,
        'governance': {
            'hardware': 'CPU Local Execution',
            'quantization': 'ONNX INT8 dynamic',
            'explainability': 'Probabilistic model output; strict attribution rules enforced'
        }
    }

    out_file = experiments_dir / 'ml_comprehensive_evaluation.json'
    out_file.write_text(json.dumps(report, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')

    print(f"\n[OK] Smoke Check Lang/Sent Accuracy: {smoke_eval['language_accuracy']*100:.1f}% / {smoke_eval['sentiment_accuracy']*100:.1f}%")
    print(f"[OK] Benchmark Lang/Sent Accuracy:   {benchmark_eval['language_accuracy']*100:.1f}% / {benchmark_eval['sentiment_accuracy']*100:.1f}% (F1: {benchmark_eval['sentiment_macro_f1']:.4f})")
    print(f"[OK] Contagion Risk F1:              {benchmark_eval['contagion_metrics']['f1']:.4f} (FP: {benchmark_eval['contagion_metrics']['false_positives']})")
    print(f"[OK] NER F1:                         {benchmark_eval['ner_metrics']['f1']:.4f}")
    print(f"[OK] Warm Mean / P95 Latency:        {benchmark_eval['warm_mean_latency_ms']} ms / {benchmark_eval['warm_p95_latency_ms']} ms")
    print(f"[OK] Topic Silhouette / URL Leaks:   {topic_eval.get('silhouette_score')} / {topic_eval.get('url_leak_clusters')}")
    print(f"[OK] Trend Spike Recall / F1:        {primary_trend_eval.get('spike_recall', 0)*100:.1f}% / {primary_trend_eval.get('spike_f1', 0):.4f}")
    print(f"[OK] Evaluation artifact written to: {out_file}\n")
    return report


if __name__ == '__main__':
    run_full_evaluation()

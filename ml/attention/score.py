"""Multi-signal Attention Engine with learned weight support."""
import os
from typing import Dict, Any, List, Optional

from ml.attention.weight_learner import AttentionWeightLearner, DEFAULT_WEIGHTS, SIGNAL_TO_WEIGHT_KEY


class AttentionEngine:
    """
    Multi-signal Attention Engine for prioritizing emerging situations.
    Grounded in Section 15 of the SocialScope architectural specification.
    Produces transparent, evidence-backed Attention Scores (0 - 100).
    Supports learned weights from AttentionWeightLearner.
    """

    def __init__(
        self,
        w_growth: float = DEFAULT_WEIGHTS['w_growth'],
        w_sentiment: float = DEFAULT_WEIGHTS['w_sentiment'],
        w_network: float = DEFAULT_WEIGHTS['w_network'],
        w_cross_platform: float = DEFAULT_WEIGHTS['w_cross_platform'],
        w_anomaly: float = DEFAULT_WEIGHTS['w_anomaly'],
        w_toxicity: float = DEFAULT_WEIGHTS['w_toxicity'],
        w_urgency: float = DEFAULT_WEIGHTS['w_urgency'],
        use_learned_weights: bool = True,
        weight_learner: Optional[AttentionWeightLearner] = None,
    ):
        self.w_growth = w_growth
        self.w_sentiment = w_sentiment
        self.w_network = w_network
        self.w_cross_platform = w_cross_platform
        self.w_anomaly = w_anomaly
        self.w_toxicity = w_toxicity
        self.w_urgency = w_urgency

        self.use_learned_weights = use_learned_weights
        self._weight_learner = weight_learner
        if use_learned_weights and self._weight_learner is None:
            self._weight_learner = AttentionWeightLearner()

        self._sync_weights()

    def _sync_weights(self):
        """Sync weights from learner if available."""
        if self.use_learned_weights and self._weight_learner and self._weight_learner.is_fitted:
            learned = self._weight_learner.get_weights()
            self.w_growth = learned.get('w_growth', self.w_growth)
            self.w_sentiment = learned.get('w_sentiment', self.w_sentiment)
            self.w_network = learned.get('w_network', self.w_network)
            self.w_cross_platform = learned.get('w_cross_platform', self.w_cross_platform)
            self.w_anomaly = learned.get('w_anomaly', self.w_anomaly)
            self.w_toxicity = learned.get('w_toxicity', self.w_toxicity)
            self.w_urgency = learned.get('w_urgency', self.w_urgency)

    def reload_weights(self):
        """Reload weights from learner (call after learner updates)."""
        if self._weight_learner:
            self._weight_learner._load_weights()
        self._sync_weights()

    def calculate_attention(
        self,
        growth_rate: float,
        negative_sentiment_ratio: float,
        community_count: int,
        platform_count: int,
        cib_score: float,
        toxicity_score: Optional[float] = None,
        urgency_score: Optional[float] = None,
        total_volume: int = 1
    ) -> Dict[str, Any]:
        """
        Calculates explainable Attention Score from multi-vector signals.
        All input signals are normalized to [0.0, 1.0].
        When optional 7-vector signals (toxicity_score, urgency_score) are omitted,
        weights are renormalized across the 5 provided core signals.
        """
        # Sync latest learned weights
        self._sync_weights()

        # 1. Normalize narrative growth (capped at 3.0 / 300% growth)
        norm_growth = min(1.0, max(0.0, growth_rate / 3.0))

        # 2. Normalize sentiment shift (proportion of intense negative/hostile sentiment)
        norm_sentiment = min(1.0, max(0.0, negative_sentiment_ratio))

        # 3. Normalize network expansion (multi-community involvement, capped at 5 communities)
        norm_network = min(1.0, max(0.0, (community_count - 1) / 4.0)) if community_count > 1 else 0.0

        # 4. Normalize cross-platform spread (single platform = 0.0, 2 = 0.5, 3+ = 1.0)
        norm_platform = min(1.0, max(0.0, (platform_count - 1) / 2.0)) if platform_count > 1 else 0.0

        # 5. CIB / Anomaly score
        norm_anomaly = min(1.0, max(0.0, cib_score))

        # 6. Toxicity score (already 0-1)
        norm_toxicity = min(1.0, max(0.0, toxicity_score)) if toxicity_score is not None else 0.0

        # 7. Urgency score (breaking news, real-time velocity)
        norm_urgency = min(1.0, max(0.0, urgency_score)) if urgency_score is not None else 0.0

        # Weighted composite score normalized across active supplied signals (0 to 100)
        weighted_sum = (
            (self.w_growth * norm_growth) +
            (self.w_sentiment * norm_sentiment) +
            (self.w_network * norm_network) +
            (self.w_cross_platform * norm_platform) +
            (self.w_anomaly * norm_anomaly)
        )
        active_weight_sum = (
            self.w_growth + self.w_sentiment + self.w_network + self.w_cross_platform + self.w_anomaly
        )
        if toxicity_score is not None:
            weighted_sum += self.w_toxicity * norm_toxicity
            active_weight_sum += self.w_toxicity
        if urgency_score is not None:
            weighted_sum += self.w_urgency * norm_urgency
            active_weight_sum += self.w_urgency

        raw_score = (weighted_sum / max(1e-9, active_weight_sum)) * 100.0

        # Apply minor volume damping if total events is very small (< 4 events)
        if total_volume < 4:
            raw_score = raw_score * (total_volume / 4.0)

        attention_score = int(round(min(100.0, max(0.0, raw_score))))

        # Determine severity level
        if attention_score >= 75:
            severity = "CRITICAL"
        elif attention_score >= 55:
            severity = "HIGH"
        elif attention_score >= 35:
            severity = "MEDIUM"
        else:
            severity = "LOW"

        # Compile explainable reason codes
        reasons = []
        if norm_growth >= 0.5:
            reasons.append(f"Volume surged by {int(growth_rate * 100)}% over historical baseline.")
        if norm_sentiment >= 0.5:
            reasons.append(f"High negative/adverse sentiment detected ({int(negative_sentiment_ratio * 100)}%).")
        if norm_network >= 0.5:
            reasons.append(f"Narrative breached {community_count} distinct online communities.")
        if norm_platform >= 0.5:
            reasons.append(f"Cross-platform diffusion across {platform_count} different services.")
        if norm_anomaly >= 0.4:
            reasons.append(f"Coordinated Inauthentic Behavior (CIB) detected (Score: {int(cib_score * 100)}%).")
        if norm_toxicity >= 0.5:
            reasons.append(f"High toxicity content detected (Score: {int(toxicity_score * 100)}%).")
        if norm_urgency >= 0.5:
            reasons.append(f"High urgency/breaking news velocity detected.")

        if not reasons:
            reasons.append("Normal conversation velocity within expected baseline bounds.")

        return {
            "attention_score": attention_score,
            "severity": severity,
            "signals": {
                "growth": round(norm_growth, 3),
                "sentiment_shift": round(norm_sentiment, 3),
                "network_expansion": round(norm_network, 3),
                "cross_platform": round(norm_platform, 3),
                "behavior_anomaly": round(norm_anomaly, 3),
                "toxicity": round(norm_toxicity, 3),
                "urgency": round(norm_urgency, 3),
            },
            "weights": {
                "growth": round(self.w_growth, 3),
                "sentiment": round(self.w_sentiment, 3),
                "network": round(self.w_network, 3),
                "cross_platform": round(self.w_cross_platform, 3),
                "anomaly": round(self.w_anomaly, 3),
                "toxicity": round(self.w_toxicity, 3),
                "urgency": round(self.w_urgency, 3),
            },
            "reasons": reasons
        }

    def predict_severity_from_signals(self, signals: Dict[str, float]) -> str:
        """Predict severity using learned model if available."""
        if self.use_learned_weights and self._weight_learner and self._weight_learner.is_fitted:
            return self._weight_learner.predict_severity(signals)

        # Fallback to threshold-based
        score = sum(
            getattr(self, SIGNAL_TO_WEIGHT_KEY.get(k, f'w_{k}'), 0) * v
            for k, v in signals.items()
        ) * 100

        if score >= 75:
            return 'CRITICAL'
        elif score >= 55:
            return 'HIGH'
        elif score >= 35:
            return 'MEDIUM'
        return 'LOW'

    def get_current_weights(self) -> Dict[str, float]:
        """Get current active weights."""
        return {
            'growth': self.w_growth,
            'sentiment': self.w_sentiment,
            'network': self.w_network,
            'cross_platform': self.w_cross_platform,
            'anomaly': self.w_anomaly,
            'toxicity': self.w_toxicity,
            'urgency': self.w_urgency,
        }


def compute_event_attention(
    events: List[Dict[str, Any]],
    attention_engine: AttentionEngine,
    cib_result: Dict[str, Any],
    community_count: int,
    total_dataset_volume: Optional[int] = None,
    cluster_count: int = 1,
) -> Dict[str, Any]:
    """Compute multi-vector attention scores for an event cluster or feed slice."""
    analyses = [e["analysis"] for e in events if isinstance(e.get("analysis"), dict)]
    neg_count = sum(1 for a in analyses if a.get("sentiment") == "negative")
    neg_ratio = (neg_count / len(events)) if events else 0.0
    plats = {e.get("platform") for e in events if e.get("platform")}

    if total_dataset_volume is not None and cluster_count > 0:
        growth_est = min(3.0, len(events) / max(1.0, total_dataset_volume / max(1.0, cluster_count)))
    else:
        growth_est = 1.0

    tox_scores = [float(a["toxicity_score"]) for a in analyses if isinstance(a.get("toxicity_score"), (int, float))]
    toxicity_score: Optional[float] = None
    if tox_scores:
        toxicity_score = min(1.0, 0.5 * (sum(tox_scores) / len(tox_scores)) + 0.5 * max(tox_scores))

    urgency_vals = []
    for a in analyses:
        if "is_contagion_risk" in a or isinstance(a.get("emotion_scores"), dict):
            emo = a.get("emotion_scores") or {}
            arousal = float(emo.get("anger", 0.0)) + float(emo.get("fear", 0.0))
            urgency_vals.append(max(1.0 if a.get("is_contagion_risk") else 0.0, arousal))
    urgency_score: Optional[float] = (sum(urgency_vals) / len(urgency_vals)) if urgency_vals else None

    return attention_engine.calculate_attention(
        growth_rate=growth_est,
        negative_sentiment_ratio=neg_ratio,
        community_count=community_count,
        platform_count=len(plats),
        cib_score=cib_result["coordination_score"],
        toxicity_score=toxicity_score,
        urgency_score=urgency_score,
        total_volume=len(events),
    )
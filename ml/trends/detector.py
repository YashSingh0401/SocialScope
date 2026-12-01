from typing import List, Dict, Any
import numpy as np


class TrendDetector:
    """
    Temporal trend and spike detection for topic time-series.
    Calculates outlier-resistant EWMA moving baselines, growth rate, velocity, and spike alerts.
    """

    def __init__(self, spike_growth_threshold: float = 1.5, min_spike_volume: int = 5):
        self.spike_growth_threshold = spike_growth_threshold
        self.min_spike_volume = min_spike_volume

    def compute_trend(
        self,
        history_counts: List[int],
        current_volume: int,
        alpha: float = 0.3
    ) -> Dict[str, Any]:
        """
        Computes trend metrics given a list of past window volumes and current volume.
        Uses an outlier-resistant EWMA baseline so sustained multi-period spikes are
        detected without immediately corrupting the normal baseline.
        """
        if not history_counts:
            baseline = float(current_volume)
            velocity = 0.0
            growth_rate = 0.0
            z_score = 0.0
            is_spike = False
        else:
            baseline = float(history_counts[0])
            non_spike_history = [float(history_counts[0])]
            was_spike_prev = False

            for count in history_counts[1:]:
                step_growth = (count - baseline) / max(1.0, baseline)
                step_is_spike = (
                    count >= self.min_spike_volume and
                    step_growth >= self.spike_growth_threshold
                )
                # Dampen EWMA adaptation during active spikes so sustained surges remain detectable
                effective_alpha = alpha * 0.05 if step_is_spike else alpha
                baseline = effective_alpha * count + (1.0 - effective_alpha) * baseline
                if not step_is_spike:
                    non_spike_history.append(float(count))
                was_spike_prev = step_is_spike

            prev_volume = history_counts[-1]
            velocity = float(current_volume - prev_volume)
            growth_rate = (current_volume - baseline) / max(1.0, baseline)

            # Calculate Z-score against non-spike history when available
            ref_history = non_spike_history if len(non_spike_history) >= 2 else history_counts
            std_dev = float(np.std(ref_history))
            if std_dev > 0.01:
                z_score = (current_volume - float(np.mean(ref_history))) / std_dev
            else:
                z_score = growth_rate

            meets_thresholds = (
                current_volume >= self.min_spike_volume and
                growth_rate >= self.spike_growth_threshold
            )
            # Flag rising spikes as well as sustained plateaus (avoiding collapsing tails)
            is_rising_or_sustained = (velocity > 0) or (
                was_spike_prev and current_volume >= 0.5 * prev_volume
            )
            is_spike = meets_thresholds and is_rising_or_sustained

        return {
            "volume_now": current_volume,
            "volume_baseline": round(baseline, 2),
            "growth_rate": round(growth_rate, 4),
            "velocity": round(velocity, 2),
            "z_score": round(float(z_score), 2),
            "is_spike": bool(is_spike)
        }

    def analyze_topic_timeline(
        self,
        timeline_buckets: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """
        Takes timeline buckets sorted by time: [{'timestamp': dt, 'count': n}, ...]
        Returns enriched buckets with baseline, velocity, and spike status.
        """
        enriched = []
        counts_so_far = []

        for bucket in timeline_buckets:
            count = bucket.get("count", 0)
            metrics = self.compute_trend(counts_so_far, count)
            enriched.append({
                **bucket,
                **metrics
            })
            counts_so_far.append(count)

        return enriched

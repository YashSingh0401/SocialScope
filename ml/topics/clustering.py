"""Topic clustering with multiple backend support (Agglomerative, BERTopic)."""
from typing import List, Dict, Any, Optional, Union
import numpy as np
from sklearn.cluster import AgglomerativeClustering
from sklearn.metrics.pairwise import cosine_distances
from ml.embeddings.embedder import TextEmbedder, get_embedder
from ml.embeddings.sentence_embedder import SentenceEmbedder


class TopicClusterer:
    """
    Semantic topic clustering for social media posts.
    Groups semantically related posts into coherent topic clusters.
    Supports multiple backends: 'agglomerative' (default), 'bertopic'.
    """

    # Distance thresholds tuned for different embedding types
    # TF-IDF + SVD: high threshold (~0.95) because vectors are sparse/distinct
    # Sentence embeddings (384d dense): lower threshold (~0.65-0.75) because
    #    unrelated posts can still have cosine similarity 0.1-0.3
    # ONNX sentence embeddings: same range, but with better quality
    DISTANCE_THRESHOLDS = {
        "tfidf_svd": 0.95,
        "sentence_onnx": 0.70,
        "sentence_pytorch": 0.70,
        "default": 0.70,
    }

    def __init__(
        self,
        embedder: Optional[TextEmbedder] = None,
        backend: str = "auto",
        dimension: int = 384,
        model_name: str = "all-MiniLM-L6-v2",
        clustering_backend: str = "agglomerative",
        distance_threshold: float = None,
        eps: float = None,
        min_samples: int = 2,
        bertopic_min_topic_size: int = 5,
        bertopic_nr_topics: Optional[int] = None,
    ):
        if embedder is not None:
            self.embedder = embedder
        else:
            self.embedder = get_embedder(backend=backend, dimension=dimension, model_name=model_name)

        self._embedder_backend = self._infer_backend()
        self.distance_threshold = eps if eps is not None else distance_threshold
        self.min_samples = min_samples
        self.clustering_backend = clustering_backend
        self.bertopic_min_topic_size = bertopic_min_topic_size
        self.bertopic_nr_topics = bertopic_nr_topics
        self._bertopic_clusterer = None

    def _infer_backend(self):
        """Infer the effective backend from the embedder."""
        if isinstance(self.embedder, SentenceEmbedder):
            if self.embedder.use_onnx:
                return "sentence_onnx"
            return "sentence_pytorch"
        if isinstance(self.embedder, TextEmbedder) or hasattr(self.embedder, 'vectorizer'):
            return "tfidf_svd"
        return "default"

    def _get_distance_threshold(self) -> float:
        """Get the appropriate distance threshold for the current embedder backend."""
        if self.distance_threshold is not None:
            return self.distance_threshold
        return self.DISTANCE_THRESHOLDS.get(self._embedder_backend, self.DISTANCE_THRESHOLDS["default"])

    def _get_bertopic_clusterer(self):
        """Lazy-load BERTopic clusterer."""
        if self._bertopic_clusterer is None:
            try:
                from ml.topics.bertopic_model import BERTopicClusterer
                self._bertopic_clusterer = BERTopicClusterer(
                    embedding_model=self.embedder.model_name if hasattr(self.embedder, 'model_name') else "all-MiniLM-L6-v2",
                    min_topic_size=self.bertopic_min_topic_size,
                    nr_topics=self.bertopic_nr_topics,
                )
            except ImportError:
                raise ImportError("BERTopic not installed. Run: pip install bertopic umap-learn hdbscan")
        return self._bertopic_clusterer

    def cluster_events(self, events: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Clusters a list of event dicts (must have 'event_id' and 'text').
        Returns cluster assignments, centroids, and cluster metadata.
        """
        if not events:
            return {"clusters": {}, "noise_count": 0, "total_events": 0, "event_cluster_map": {}}

        if len(events) < self.min_samples:
            return {
                "clusters": {},
                "noise_count": len(events),
                "total_events": len(events),
                "event_cluster_map": {str(e["event_id"]): -1 for e in events}
            }

        # Use BERTopic if selected
        if self.clustering_backend == "bertopic":
            clusterer = self._get_bertopic_clusterer()
            return clusterer.cluster_events(events)

        # Default: Agglomerative clustering
        texts = [e.get("text", "") for e in events]
        embeddings = self.embedder.fit_transform(texts)
        dist_matrix = cosine_distances(embeddings)

        # Clip negative rounding errors
        np.clip(dist_matrix, 0.0, 2.0, out=dist_matrix)

        # Use backend-aware threshold
        threshold = self._get_distance_threshold()

        clustering = AgglomerativeClustering(
            metric='precomputed',
            linkage='average',
            distance_threshold=threshold,
            n_clusters=None
        )
        raw_labels = clustering.fit_predict(dist_matrix)

        # Count cluster sizes to filter out singleton outliers (noise)
        label_counts: Dict[int, int] = {}
        for l in raw_labels:
            label_counts[l] = label_counts.get(l, 0) + 1

        clusters: Dict[int, List[Dict[str, Any]]] = {}
        event_cluster_map: Dict[str, int] = {}
        noise_count = 0

        # Renumber valid clusters (>= min_samples) starting from 0, singletons as -1
        valid_cluster_mapping: Dict[int, int] = {}
        next_cid = 0

        for raw_cid, count in label_counts.items():
            if count >= self.min_samples:
                valid_cluster_mapping[raw_cid] = next_cid
                next_cid += 1

        for idx, (event, raw_cid) in enumerate(zip(events, raw_labels)):
            event_id = str(event["event_id"])
            if raw_cid in valid_cluster_mapping:
                cid = valid_cluster_mapping[raw_cid]
                event_cluster_map[event_id] = cid
                if cid not in clusters:
                    clusters[cid] = []
                event_with_vector = dict(event)
                event_with_vector["_embedding"] = embeddings[idx]
                clusters[cid].append(event_with_vector)
            else:
                event_cluster_map[event_id] = -1
                noise_count += 1

        # Calculate centroids for each cluster
        cluster_summaries = {}
        for cid, items in clusters.items():
            cluster_vectors = np.array([item["_embedding"] for item in items])
            centroid = np.mean(cluster_vectors, axis=0)
            norm = np.linalg.norm(centroid)
            if norm > 0:
                centroid = centroid / norm

            cluster_summaries[cid] = {
                "cluster_id": cid,
                "size": len(items),
                "event_ids": [str(item["event_id"]) for item in items],
                "centroid": centroid.tolist()
            }

        return {
            "clusters": cluster_summaries,
            "cluster_events": clusters,
            "noise_count": noise_count,
            "total_events": len(events),
            "event_cluster_map": event_cluster_map
        }


def create_clusterer(
    clustering_backend: str = "auto",
    **kwargs
) -> TopicClusterer:
    """
    Factory to create clusterer with specified backend.

    Args:
        clustering_backend: "agglomerative", "bertopic", or "auto"
        **kwargs: Passed to TopicClusterer constructor

    Returns:
        TopicClusterer instance
    """
    if clustering_backend == "bertopic":
        kwargs["clustering_backend"] = "bertopic"
    elif clustering_backend == "agglomerative":
        kwargs["clustering_backend"] = "agglomerative"
    elif clustering_backend == "auto":
        # Try BERTopic first, fallback to agglomerative
        try:
            import bertopic  # noqa: F401
            import umap  # noqa: F401
            import hdbscan  # noqa: F401
            kwargs["clustering_backend"] = "bertopic"
        except ImportError:
            kwargs["clustering_backend"] = "agglomerative"
    else:
        kwargs["clustering_backend"] = "agglomerative"

    return TopicClusterer(**kwargs)
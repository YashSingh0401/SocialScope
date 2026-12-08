"""BERTopic-based topic modeling for semantic clustering."""
import json
import os
import numpy as np
from pathlib import Path
from typing import Optional, List, Dict, Any, Union, Tuple
from sklearn.feature_extraction.text import CountVectorizer


MODEL_DIR = Path(os.environ.get(
    'SOCIALSCOPE_BERTOPIC_MODEL_DIR',
    str(Path(__file__).resolve().parents[2] / '.runtime/models/bertopic')
))


class BERTopicModel:
    """
    BERTopic wrapper for topic modeling with automatic model persistence.
    Uses Sentence-Transformers embeddings + HDBSCAN clustering + c-TF-IDF.
    """

    def __init__(
        self,
        embedding_model: str = "all-MiniLM-L6-v2",
        min_topic_size: int = 10,
        nr_topics: Optional[int] = None,
        language: str = "multilingual",
        calculate_probabilities: bool = False,
        verbose: bool = False,
    ):
        self.embedding_model_name = embedding_model
        self.min_topic_size = min_topic_size
        self.nr_topics = nr_topics
        self.language = language
        self.calculate_probabilities = calculate_probabilities
        self.verbose = verbose
        self._model = None
        self._embedding_model = None
        self._is_fitted = False

    def _load_embedding_model(self):
        """Load Sentence-Transformers embedding model."""
        if self._embedding_model is not None:
            return

        try:
            from sentence_transformers import SentenceTransformer
            self._embedding_model = SentenceTransformer(self.embedding_model_name)
        except Exception as e:
            raise RuntimeError(f"Failed to load embedding model: {e}")

    def _create_bertopic_model(self, n_docs: int):
        """Create BERTopic model with adaptive parameters for data size."""
        try:
            from bertopic import BERTopic
            from umap import UMAP
            from hdbscan import HDBSCAN
        except ImportError:
            raise ImportError("BERTopic dependencies not installed. Run: pip install bertopic umap-learn hdbscan")

        self._load_embedding_model()

        # Adaptive UMAP parameters
        n_neighbors = min(15, max(2, n_docs - 1))
        n_components = min(5, max(2, n_docs - 1))

        umap_model = UMAP(
            n_neighbors=n_neighbors,
            n_components=n_components,
            min_dist=0.0,
            metric='cosine',
            random_state=42
        )

        # Adaptive HDBSCAN parameters
        adaptive_min_samples = min(5, max(1, self.min_topic_size - 1))

        hdbscan_model = HDBSCAN(
            min_cluster_size=self.min_topic_size,
            min_samples=adaptive_min_samples,
            metric='euclidean',
            cluster_selection_method='eom',
            prediction_data=True
        )

        vectorizer_model = CountVectorizer(
            stop_words="english",
            ngram_range=(1, 2),
            min_df=1,  # Lower for small datasets
            max_df=0.95
        )

        self._model = BERTopic(
            embedding_model=self._embedding_model,
            umap_model=umap_model,
            hdbscan_model=hdbscan_model,
            vectorizer_model=vectorizer_model,
            nr_topics=self.nr_topics,
            language=self.language,
            calculate_probabilities=self.calculate_probabilities,
            verbose=self.verbose
        )

    def fit_transform(self, documents: List[str], embeddings: Optional[np.ndarray] = None) -> Tuple[List[int], np.ndarray]:
        """Fit model and transform documents to topics."""
        n_docs = len(documents)
        if self._model is None:
            self._create_bertopic_model(n_docs)

        if embeddings is not None:
            topics, probs = self._model.fit_transform(documents, embeddings)
        else:
            topics, probs = self._model.fit_transform(documents)

        self._is_fitted = True
        return topics, probs

    def transform(self, documents: List[str], embeddings: Optional[np.ndarray] = None) -> Tuple[List[int], np.ndarray]:
        """Transform new documents using fitted model."""
        if not self._is_fitted or self._model is None:
            return self.fit_transform(documents, embeddings)

        if embeddings is not None:
            topics, probs = self._model.transform(documents, embeddings)
        else:
            topics, probs = self._model.transform(documents)

        return topics, probs

    def get_topic_info(self) -> List[Dict]:
        """Get topic information including keywords and sizes."""
        if not self._is_fitted or self._model is None:
            return []

        try:
            topic_info = self._model.get_topic_info()
            return topic_info.to_dict('records')
        except Exception:
            return []

    def get_topic(self, topic_id: int) -> List[Tuple[str, float]]:
        """Get keywords for a specific topic."""
        if not self._is_fitted or self._model is None:
            return []

        try:
            return self._model.get_topic(topic_id)
        except Exception:
            return []

    def get_document_info(self, documents: List[str]) -> List[Dict]:
        """Get detailed topic assignment per document."""
        if not self._is_fitted or self._model is None:
            return []

        try:
            doc_info = self._model.get_document_info(documents)
            return doc_info.to_dict('records')
        except Exception:
            return []

    def save(self, path: Optional[str] = None):
        """Save model to disk."""
        if self._model is None:
            return

        save_path = Path(path) if path else MODEL_DIR
        save_path.mkdir(parents=True, exist_ok=True)

        try:
            self._model.save(str(save_path / "bertopic_model"), serialization="safetensors", save_ctfidf=True)
        except Exception:
            try:
                self._model.save(str(save_path / "bertopic_model"), serialization="pickle", save_ctfidf=True)
            except Exception as e:
                print(f"Warning: Failed to save BERTopic model: {e}")

    def load(self, path: Optional[str] = None) -> bool:
        """Load model from disk."""
        load_path = Path(path) if path else MODEL_DIR
        model_file = load_path / "bertopic_model"

        if not model_file.exists():
            return False

        try:
            from bertopic import BERTopic
            self._model = BERTopic.load(str(model_file))
            self._is_fitted = True
            return True
        except Exception:
            return False


class BERTopicClusterer:
    """
    Drop-in replacement for TopicClusterer using BERTopic.
    Produces compatible output format.
    """

    def __init__(
        self,
        embedding_model: str = "all-MiniLM-L6-v2",
        min_topic_size: int = 5,
        nr_topics: Optional[int] = None,
        language: str = "multilingual",
    ):
        self.bertopic = BERTopicModel(
            embedding_model=embedding_model,
            min_topic_size=min_topic_size,
            nr_topics=nr_topics,
            language=language,
        )
        self.min_topic_size = min_topic_size

    def cluster_events(self, events: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Cluster events using BERTopic.
        Returns format compatible with TopicClusterer output.
        """
        if not events:
            return {
                "clusters": {},
                "cluster_events": {},
                "noise_count": 0,
                "total_events": 0,
                "event_cluster_map": {}
            }

        if len(events) < self.min_topic_size:
            return {
                "clusters": {},
                "cluster_events": {},
                "noise_count": len(events),
                "total_events": len(events),
                "event_cluster_map": {str(e["event_id"]): -1 for e in events}
            }

        texts = [e.get("text", "") for e in events]
        event_ids = [str(e["event_id"]) for e in events]

        # Fit BERTopic
        topics, probs = self.bertopic.fit_transform(texts)

        # Organize results
        clusters = {}
        cluster_events = {}
        event_cluster_map = {}
        noise_count = 0

        for idx, (topic_id, event_id, event) in enumerate(zip(topics, event_ids, events)):
            if topic_id == -1:
                event_cluster_map[event_id] = -1
                noise_count += 1
            else:
                if topic_id not in clusters:
                    clusters[topic_id] = []
                    cluster_events[topic_id] = []

                event_cluster_map[event_id] = topic_id
                event_with_vector = dict(event)
                clusters[topic_id].append(event_id)
                cluster_events[topic_id].append(event_with_vector)

        # Calculate centroids and keywords
        cluster_summaries = {}

        for topic_id, items in cluster_events.items():
            # Get topic keywords
            keywords = self.bertopic.get_topic(topic_id)
            keyword_list = [kw[0] for kw in keywords[:10]] if keywords else []

            # Calculate centroid from event embeddings if available
            centroid = None
            if items and "_embedding" in items[0]:
                vectors = np.array([item["_embedding"] for item in items])
                centroid = np.mean(vectors, axis=0)
                norm = np.linalg.norm(centroid)
                if norm > 0:
                    centroid = centroid / norm
            else:
                # Use topic embedding from BERTopic
                try:
                    topic_embedding = self.bertopic._model.topic_embeddings_[topic_id]
                    centroid = topic_embedding / np.linalg.norm(topic_embedding)
                except Exception:
                    centroid = np.zeros(384)

            cluster_summaries[topic_id] = {
                "cluster_id": topic_id,
                "size": len(items),
                "event_ids": clusters[topic_id],
                "centroid": centroid.tolist() if centroid is not None else [],
                "keywords": keyword_list,
            }

        return {
            "clusters": cluster_summaries,
            "cluster_events": cluster_events,
            "noise_count": noise_count,
            "total_events": len(events),
            "event_cluster_map": event_cluster_map
        }


def create_bertopic_clusterer(
    embedding_model: str = "all-MiniLM-L6-v2",
    min_topic_size: int = 5,
    nr_topics: Optional[int] = None,
) -> BERTopicClusterer:
    """Factory to create BERTopic clusterer."""
    return BERTopicClusterer(
        embedding_model=embedding_model,
        min_topic_size=min_topic_size,
        nr_topics=nr_topics,
    )
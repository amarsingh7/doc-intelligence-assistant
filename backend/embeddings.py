"""Turn text into embeddings: lists of numbers where similar meaning = nearby vectors."""
import logging
import os
import time

import numpy as np
from sentence_transformers import SentenceTransformer
from transformers.utils import logging as transformers_logging

logger = logging.getLogger(__name__)
transformers_logging.disable_progress_bar()  # no "Loading weights" bar in server logs

# Chosen in Week 4 by measuring on eval/questions.json: Recall@3 1.00 vs 0.88 for
# BAAI/bge-small-en-v1.5, and faster (see docs/weeks/week-04-embeddings-and-search.md).
DEFAULT_MODEL = "sentence-transformers/all-MiniLM-L6-v2"


class Embedder:
    """Loads a Sentence Transformers model once and embeds batches of text.

    The first load downloads the model (about 90 MB) into the Hugging Face cache.
    """

    def __init__(self, model_name: str = DEFAULT_MODEL):
        started = time.perf_counter()
        self.model_name = model_name
        # In Docker the model is inside the image and HF_HUB_OFFLINE=1 (see Dockerfile).
        # Load it from disk without asking the Hub; otherwise every start logs
        # a "Could not reach the Hub" warning.
        offline = os.environ.get("HF_HUB_OFFLINE", "").lower() in ("1", "true", "yes")
        self._model = SentenceTransformer(model_name, local_files_only=offline)
        self.dimension: int = self._model.get_embedding_dimension()
        logger.info(
            "Loaded embedding model %s (%d dimensions) in %.1f s",
            model_name, self.dimension, time.perf_counter() - started,
        )

    def embed(self, texts: list[str]) -> np.ndarray:
        """One vector per text, scaled to length 1.

        With unit-length vectors, cosine similarity is just the dot product,
        and it's what pgvector's `<=>` (cosine distance) compares.
        """
        return self._model.encode(
            texts, normalize_embeddings=True, convert_to_numpy=True, show_progress_bar=False
        )

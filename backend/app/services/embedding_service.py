"""Embedding generation abstraction and local SentenceTransformer implementation."""

import logging
import math
import os
import threading
from abc import ABC, abstractmethod

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)


class EmbeddingGenerationError(Exception):
    """Raised when embedding model loading or vector generation fails safely."""


class EmbeddingService(ABC):
    """Abstract interface for text embedding providers."""

    @property
    @abstractmethod
    def model_name(self) -> str:
        """Configured embedding model identifier."""

    @property
    @abstractmethod
    def expected_dimension(self) -> int:
        """Expected vector dimension."""

    @abstractmethod
    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Generate validated embedding vectors for a non-empty list of texts."""


class SentenceTransformerEmbeddingService(EmbeddingService):
    """Local CPU/GPU embedding service reusing a single loaded SentenceTransformer instance."""

    def __init__(
        self,
        model_id: str,
        dimension: int,
        device: str = "cpu",
        batch_size: int = 32,
    ) -> None:
        self._model_id = model_id
        self._dimension = dimension
        self._device = device
        self._batch_size = batch_size
        self._model = None
        self._lock = threading.Lock()

    @property
    def model_name(self) -> str:
        return self._model_id

    @property
    def expected_dimension(self) -> int:
        return self._dimension

    def _get_model(self):
        if self._model is not None:
            return self._model

        with self._lock:
            if self._model is not None:
                return self._model

            # Prevent hf_xet native DLL load issues on restricted Windows hosts
            os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
            try:
                from sentence_transformers import SentenceTransformer

                logger.info(
                    "Loading embedding model %s on device=%s",
                    self._model_id,
                    self._device,
                )
                self._model = SentenceTransformer(
                    self._model_id, device=self._device
                )
            except Exception as exc:
                logger.exception("Failed to initialize embedding model %s", self._model_id)
                raise EmbeddingGenerationError(
                    "Embedding model could not be initialized."
                ) from exc

        return self._model

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            raise EmbeddingGenerationError("Cannot embed an empty list of chunks.")

        for text in texts:
            if not text or not text.strip():
                raise EmbeddingGenerationError("Cannot embed an empty text chunk.")

        model = self._get_model()
        try:
            raw_vectors = model.encode(
                texts,
                batch_size=self._batch_size,
                normalize_embeddings=True,
                convert_to_numpy=True,
                show_progress_bar=False,
            )
        except Exception as exc:
            logger.exception("Embedding generation failed for model %s", self._model_id)
            raise EmbeddingGenerationError(
                "Embedding generation failed."
            ) from exc

        return validate_embedding_vectors(
            raw_vectors=raw_vectors,
            expected_count=len(texts),
            expected_dimension=self._dimension,
        )


def validate_embedding_vectors(
    raw_vectors,
    expected_count: int,
    expected_dimension: int,
) -> list[list[float]]:
    """Convert output vectors to Python float lists and reject NaN/Inf/bad dimensions."""
    if raw_vectors is None:
        raise EmbeddingGenerationError("Embedding provider returned no vectors.")

    vectors_list = (
        raw_vectors.tolist() if hasattr(raw_vectors, "tolist") else list(raw_vectors)
    )
    if len(vectors_list) != expected_count:
        raise EmbeddingGenerationError(
            f"Expected {expected_count} embedding vectors, got {len(vectors_list)}."
        )

    validated: list[list[float]] = []
    for vec in vectors_list:
        if not isinstance(vec, (list, tuple)) or len(vec) != expected_dimension:
            actual_dim = len(vec) if isinstance(vec, (list, tuple)) else "invalid"
            raise EmbeddingGenerationError(
                f"Expected embedding dimension {expected_dimension}, got {actual_dim}."
            )
        clean_vec: list[float] = []
        for value in vec:
            try:
                fval = float(value)
            except (TypeError, ValueError) as exc:
                raise EmbeddingGenerationError(
                    "Embedding vector contains non-numeric values."
                ) from exc
            if not math.isfinite(fval):
                raise EmbeddingGenerationError(
                    "Embedding vector contains NaN or infinite values."
                )
            clean_vec.append(fval)
        validated.append(clean_vec)

    return validated


_service_lock = threading.Lock()
_cached_embedding_service: EmbeddingService | None = None


def get_embedding_service(settings: Settings | None = None) -> EmbeddingService:
    """Return process-wide cached EmbeddingService instance."""
    global _cached_embedding_service
    if _cached_embedding_service is not None:
        return _cached_embedding_service

    with _service_lock:
        if _cached_embedding_service is not None:
            return _cached_embedding_service
        cfg = settings or get_settings()
        if cfg.embedding_provider != "sentence_transformers":
            raise EmbeddingGenerationError(
                f"Unsupported embedding provider: {cfg.embedding_provider}"
            )
        _cached_embedding_service = SentenceTransformerEmbeddingService(
            model_id=cfg.embedding_model,
            dimension=cfg.embedding_dimension,
            device=cfg.embedding_device,
            batch_size=cfg.embedding_batch_size,
        )
        return _cached_embedding_service

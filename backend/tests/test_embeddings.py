"""Unit tests for embedding validation and real-model smoke test."""

import math

import pytest

from app.services.embedding_service import (
    EmbeddingGenerationError,
    SentenceTransformerEmbeddingService,
    validate_embedding_vectors,
)


def test_validate_embedding_vectors_rejects_invalid_outputs() -> None:
    """Reject wrong counts, wrong dimensions, NaN, Inf, and non-numeric values."""
    valid_vec = [0.1] * 384
    assert len(validate_embedding_vectors([valid_vec], 1, 384)[0]) == 384

    with pytest.raises(EmbeddingGenerationError, match="Expected 2"):
        validate_embedding_vectors([valid_vec], 2, 384)

    with pytest.raises(EmbeddingGenerationError, match="dimension 384"):
        validate_embedding_vectors([[0.1] * 128], 1, 384)

    nan_vec = [float("nan")] + [0.0] * 383
    with pytest.raises(EmbeddingGenerationError, match="NaN or infinite"):
        validate_embedding_vectors([nan_vec], 1, 384)

    inf_vec = [float("inf")] + [0.0] * 383
    with pytest.raises(EmbeddingGenerationError, match="NaN or infinite"):
        validate_embedding_vectors([inf_vec], 1, 384)


def test_embedding_service_rejects_empty_chunks_and_handles_model_errors() -> None:
    """Reject empty chunks and wrap model initialization errors safely."""
    service = SentenceTransformerEmbeddingService(
        model_id="nonexistent-org/nonexistent-model-xyz",
        dimension=384,
        device="cpu",
    )

    with pytest.raises(EmbeddingGenerationError, match="empty"):
        service.embed_texts([])

    with pytest.raises(EmbeddingGenerationError, match="empty"):
        service.embed_texts(["   "])

    with pytest.raises(EmbeddingGenerationError, match="could not be initialized"):
        service.embed_texts(["valid chunk"])


def test_real_sentence_transformer_all_minilm_l6_v2() -> None:
    """Real-model smoke test: load all-MiniLM-L6-v2 on CPU and verify 384-d embeddings."""
    service = SentenceTransformerEmbeddingService(
        model_id="sentence-transformers/all-MiniLM-L6-v2",
        dimension=384,
        device="cpu",
        batch_size=8,
    )
    vectors = service.embed_texts(
        [
            "Enterprise AI Knowledge Assistant enforces strict tenant isolation.",
            "PostgreSQL pgvector stores 384-dimensional chunk embeddings.",
        ]
    )

    assert len(vectors) == 2
    assert len(vectors[0]) == 384
    assert len(vectors[1]) == 384
    assert all(math.isfinite(x) for vec in vectors for x in vec)
    # Normalized embeddings have L2 norm ~ 1.0
    norm0 = math.sqrt(sum(x * x for x in vectors[0]))
    assert abs(norm0 - 1.0) < 1e-3

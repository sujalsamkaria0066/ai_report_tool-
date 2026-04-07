from __future__ import annotations

from typing import List
from sentence_transformers import SentenceTransformer

from app.config import settings

_model: SentenceTransformer | None = None


def _get_model() -> SentenceTransformer:
    global _model
    if _model is None:
        _model = SentenceTransformer(settings.huggingface_embedding_model)
    return _model


def embed_chunks(texts: list[str], vector_dim: int | None = None) -> list[list[float]]:
    """Generate embeddings for multiple text chunks."""
    if not texts:
        return []

    model = _get_model()

    try:
        vectors = model.encode(
            texts,
            normalize_embeddings=True,
        ).tolist()

        return vectors

    except Exception:
        dim = vector_dim or settings.embedding_dimension
        return [[0.0] * dim for _ in texts]


def embed_text(text: str, vector_dim: int | None = None) -> list[float]:
    """Generate embedding for a single text input (query use)."""
    normalized = (text or "").strip()

    if not normalized:
        dim = vector_dim or settings.embedding_dimension
        return [0.0] * dim

    vectors = embed_chunks([normalized], vector_dim=vector_dim)

    if not vectors:
        dim = vector_dim or settings.embedding_dimension
        return [0.0] * dim

    return vectors[0]
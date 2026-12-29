"""
Computer Vision Service — per ML_SPECIFICATION.md:
  1. Laplacian variance blur detection (threshold < 80.0)
  2. 64-bit pHash perceptual hashing
  3. pHash → 64-dim binary float32 vector (for pgvector ANN search)
  4. Duplicate lookup via pgvector L2 distance (Hamming-equivalent on binary vectors)
"""
from __future__ import annotations

import io
from dataclasses import dataclass

import cv2
import imagehash
import numpy as np
from PIL import Image
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession
from app.config import settings
from app.models.evidence import Evidence

@dataclass
class CVResult:
    blur_score: float          # Laplacian variance
    quality_score: float       # 0.0 – 100.0, normalised from blur_score
    perceptual_hash: str       # 64-char hex
    hash_embedding: list[float]  # 64-dim binary float32 vector


def _compute_blur(np_rgb: np.ndarray) -> float:
    """Laplacian variance — lower means more blur. Threshold: < 80.0 (ML_SPEC)."""
    gray = cv2.cvtColor(np_rgb, cv2.COLOR_RGB2GRAY)
    return float(cv2.Laplacian(gray, cv2.CV_64F).var())


def _normalise_blur_to_quality(blur: float) -> float:
    """Map Laplacian variance to 0–100 quality score. Caps at 300 variance = 100 quality."""
    return round(min(100.0, (blur / 300.0) * 100.0), 2)


def _compute_phash(pil_img: Image.Image) -> tuple[str, list[float]]:
    """
    Returns:
      - hex string of 64-bit pHash (16 hex chars)
      - 64-dimensional binary float32 vector (each bit → 0.0 or 1.0)
    """
    ph = imagehash.phash(pil_img)
    hex_str = str(ph)  # e.g. "d5e1a2f3b4c5d6e7"
    # Convert each bit of the hash integer to float32
    hash_int = int(str(ph), 16)
    bits = [(float((hash_int >> i) & 1)) for i in range(64)]
    return hex_str, bits


async def analyse_image(image_bytes: bytes) -> CVResult:
    """
    Measure photo quality and compute the duplicate detection vector.
    """
    pil_img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    np_rgb = np.array(pil_img)

    blur = _compute_blur(np_rgb)
    quality = _normalise_blur_to_quality(blur)
    phash_hex, embedding = _compute_phash(pil_img)

    return CVResult(
        blur_score=round(blur, 2),
        quality_score=quality,
        perceptual_hash=phash_hex,
        hash_embedding=embedding,
    )


async def find_duplicate(
    db: AsyncSession, embedding: list[float], exclude_evidence_id: str | None = None
) -> Evidence | None:
    """
    Use pgvector L2 distance to find the nearest existing evidence embedding.
    Hamming distance ≤ 4 on 64-bit binary vectors corresponds to L2² ≤ 4
    (since each dimension is 0 or 1, L2 distance == sqrt(hamming_distance)).
    Threshold: L2 distance ≤ sqrt(4) = 2.0
    """
    HAMMING_THRESHOLD = settings.phash_hamming_threshold  # 4
    L2_THRESHOLD = float(HAMMING_THRESHOLD) ** 0.5  # ≈ 2.0

    vector_literal = "[" + ",".join(str(v) for v in embedding) + "]"

    stmt = text(
        """
        SELECT id FROM evidence
        WHERE hash_embedding IS NOT NULL
          AND (hash_embedding <-> CAST(:vec AS vector)) <= :threshold
        ORDER BY (hash_embedding <-> CAST(:vec AS vector))
        LIMIT 1
        """
    ).bindparams(vec=vector_literal, threshold=L2_THRESHOLD)

    result = await db.execute(stmt)
    row = result.fetchone()
    if row is None:
        return None

    evidence_result = await db.execute(select(Evidence).where(Evidence.id == row[0]))
    return evidence_result.scalar_one_or_none()

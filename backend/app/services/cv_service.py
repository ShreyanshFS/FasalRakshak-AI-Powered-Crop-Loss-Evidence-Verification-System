"""
Computer Vision Service — per ML_SPECIFICATION.md:
  1. Laplacian variance blur detection (threshold < 80.0)
  2. 64-bit pHash perceptual hashing
  3. pHash → 64-dim binary float32 vector (for pgvector ANN search)
  4. MobileNetV3-Small with 9-class crop-damage head, only if trained weights are configured
  5. Duplicate lookup via pgvector L2 distance (Hamming-equivalent on binary vectors)
"""
from __future__ import annotations

import io
import uuid
from dataclasses import dataclass
from functools import lru_cache

import cv2
import imagehash
import numpy as np
import torch
import torch.nn as nn
from PIL import Image
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession
from torchvision import transforms
from torchvision.models import mobilenet_v3_small

from app.config import settings
from app.models.evidence import Evidence

# ── CV target classes from ML_SPECIFICATION.md ──────────────────────────────
CROP_DAMAGE_CLASSES: list[str] = [
    "Wheat_Healthy",
    "Wheat_Submerged",
    "Wheat_Lodged",
    "Rice_Healthy",
    "Rice_Inundated",
    "Rice_Blight",
    "Cotton_Healthy",
    "Cotton_Defoliated",
    "Cotton_Boll_Rot",
]

# Damage class → descriptive damage_type label returned in API response
DAMAGE_TYPE_MAP: dict[str, str] = {
    "Wheat_Healthy": "No Visible Damage",
    "Wheat_Submerged": "Waterlogging / Submersion",
    "Wheat_Lodged": "Wind-induced Lodging",
    "Rice_Healthy": "No Visible Damage",
    "Rice_Inundated": "Inundation / Flood Damage",
    "Rice_Blight": "Bacterial / Fungal Blight",
    "Cotton_Healthy": "No Visible Damage",
    "Cotton_Defoliated": "Hailstorm Defoliation",
    "Cotton_Boll_Rot": "Boll Rot / Pest Infestation",
}

# Inferred severity brackets per class (used when model confidence is moderate)
SEVERITY_MAP: dict[str, float] = {
    "Wheat_Healthy": 0.0,
    "Wheat_Submerged": 72.0,
    "Wheat_Lodged": 55.0,
    "Rice_Healthy": 0.0,
    "Rice_Inundated": 80.0,
    "Rice_Blight": 60.0,
    "Cotton_Healthy": 0.0,
    "Cotton_Defoliated": 85.0,
    "Cotton_Boll_Rot": 65.0,
}

# ImageNet normalisation used by MobileNetV3
_IMAGENET_MEAN = [0.485, 0.456, 0.406]
_IMAGENET_STD = [0.229, 0.224, 0.225]

IMAGE_TRANSFORM = transforms.Compose([
    transforms.Resize((224, 224)),
    transforms.ToTensor(),
    transforms.Normalize(_IMAGENET_MEAN, _IMAGENET_STD),
])


def build_model(weights=None) -> nn.Module:
    """MobileNetV3-Small with its final layer replaced by the crop-damage classes."""
    model = mobilenet_v3_small(weights=weights)
    model.classifier[3] = nn.Linear(model.classifier[3].in_features, settings.cv_num_classes)
    return model


@lru_cache(maxsize=1)
def _load_model() -> nn.Module:
    """Loads the trained weights written by scripts/train_damage_model.py."""
    model = build_model()
    model.load_state_dict(torch.load(settings.cv_weights_path, map_location="cpu", weights_only=True))
    model.eval()
    return model


@dataclass
class CVResult:
    # These four are None while no trained model is configured.
    predicted_class: str | None
    damage_type: str | None
    damage_percentage: float | None
    vision_confidence: float | None  # 0.0 – 1.0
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


def _run_cv_model(pil_img: Image.Image) -> tuple[str, float, float]:
    """
    Returns (predicted_class_name, vision_confidence_0_to_1, damage_percentage).
    Runs fully on CPU — no GPU required for SIH demo.
    """
    model = _load_model()
    tensor = IMAGE_TRANSFORM(pil_img).unsqueeze(0)  # [1, 3, 224, 224]
    with torch.no_grad():
        logits = model(tensor)                  # [1, 9]
        probs = torch.softmax(logits, dim=1)[0]
    top_idx = int(probs.argmax().item())
    predicted_class = CROP_DAMAGE_CLASSES[top_idx]
    confidence = float(probs[top_idx].item())
    damage_pct = SEVERITY_MAP[predicted_class]
    return predicted_class, confidence, damage_pct


async def analyse_image(image_bytes: bytes) -> CVResult:
    """
    Full CV analysis pipeline:
      blur → quality → pHash → vector → MobileNetV3 inference
    """
    pil_img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    np_rgb = np.array(pil_img)

    blur = _compute_blur(np_rgb)
    quality = _normalise_blur_to_quality(blur)
    phash_hex, embedding = _compute_phash(pil_img)
    pred_class = confidence = damage_pct = None
    if settings.cv_weights_path:
        pred_class, confidence, damage_pct = _run_cv_model(pil_img)

    return CVResult(
        predicted_class=pred_class,
        damage_type=DAMAGE_TYPE_MAP[pred_class] if pred_class else None,
        damage_percentage=damage_pct,
        vision_confidence=confidence,
        blur_score=round(blur, 2),
        quality_score=quality,
        perceptual_hash=phash_hex,
        hash_embedding=embedding,
    )


async def find_duplicate(
    db: AsyncSession, embedding: list[float], exclude_evidence_id: uuid.UUID | None = None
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
          AND (CAST(:exclude AS uuid) IS NULL OR id <> CAST(:exclude AS uuid))
        ORDER BY (hash_embedding <-> CAST(:vec AS vector))
        LIMIT 1
        """
    ).bindparams(vec=vector_literal, threshold=L2_THRESHOLD, exclude=exclude_evidence_id)

    result = await db.execute(stmt)
    row = result.fetchone()
    if row is None:
        return None

    evidence_result = await db.execute(select(Evidence).where(Evidence.id == row[0]))
    return evidence_result.scalar_one_or_none()

"""Procedurally generated photos, so tests do not depend on images already in MinIO."""
import io
import secrets

import numpy as np
from PIL import Image


def make_photo(seed: int | None = None, exif: Image.Exif | None = None) -> bytes:
    """A sharp, unique JPEG. Different seeds give clearly different perceptual hashes."""
    rng = np.random.default_rng(secrets.randbits(32) if seed is None else seed)
    blocks = rng.integers(0, 255, (16, 16, 3), dtype=np.uint8)
    image = Image.fromarray(blocks).resize((480, 480), Image.Resampling.NEAREST)
    out = io.BytesIO()
    image.save(out, "JPEG", quality=90, **({"exif": exif} if exif is not None else {}))
    return out.getvalue()

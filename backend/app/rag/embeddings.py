import hashlib
import re
from typing import List, Tuple
import httpx
import numpy as np

from app.core.config import get_settings

settings = get_settings()

LOCAL_EMBEDDING_DIM = 256


def _local_hash_embedding(text: str, dim: int = LOCAL_EMBEDDING_DIM) -> List[float]:
    """
    Deterministic, zero-external-dependency dense embedding combining word unigrams,
    bigrams, and character 4-grams into an L2-normalized vector.
    """
    vec = np.zeros(dim, dtype=np.float32)
    tokens = re.findall(r"[a-z0-9]+", text.lower())
    if not tokens:
        return vec.tolist()

    features: List[Tuple[str, float]] = []
    for i, tok in enumerate(tokens):
        features.append((f"w:{tok}", 1.5))
        if i + 1 < len(tokens):
            features.append((f"bg:{tok}_{tokens[i + 1]}", 1.2))
        if len(tok) >= 4:
            for j in range(len(tok) - 3):
                features.append((f"c4:{tok[j:j + 4]}", 0.5))

    for feat, weight in features:
        digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
        idx = int.from_bytes(digest[:4], "little") % dim
        sign = 1.0 if (digest[4] & 1) == 0 else -1.0
        vec[idx] += sign * weight

    norm = float(np.linalg.norm(vec))
    if norm > 1e-9:
        vec /= norm
    return [round(float(x), 6) for x in vec]


def generate_embedding(text: str, allow_external: bool = False) -> Tuple[List[float], str]:
    """
    Generates an embedding vector and returns (vector, model_name).
    Uses Gemini embeddings when API key is configured and user consented;
    falls back cleanly to deterministic local dense embedding.
    """
    if allow_external and settings.GEMINI_API_KEY:
        try:
            url = (
                f"https://generativelanguage.googleapis.com/v1beta/models/"
                f"{settings.GEMINI_EMBEDDING_MODEL}:embedContent?key={settings.GEMINI_API_KEY}"
            )
            with httpx.Client(timeout=15.0) as client:
                resp = client.post(
                    url,
                    json={
                        "model": f"models/{settings.GEMINI_EMBEDDING_MODEL}",
                        "content": {"parts": [{"text": text[:6000]}]},
                    },
                )
                if resp.status_code == 200:
                    values = resp.json().get("embedding", {}).get("values")
                    if isinstance(values, list) and len(values) > 0:
                        return values, settings.GEMINI_EMBEDDING_MODEL
        except Exception:
            pass

    return _local_hash_embedding(text), "local-hybrid-256d"


def cosine_similarity(a: List[float], b: List[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    va = np.asarray(a, dtype=np.float32)
    vb = np.asarray(b, dtype=np.float32)
    na = float(np.linalg.norm(va))
    nb = float(np.linalg.norm(vb))
    if na < 1e-9 or nb < 1e-9:
        return 0.0
    return float(np.dot(va, vb) / (na * nb))

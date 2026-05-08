import hashlib
import json
from typing import Any


def stable_hash(payload: Any) -> str:
    blob = json.dumps(payload, sort_keys=True, default=str).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()[:16]


def rough_token_count(text: str) -> int:
    return max(1, len(text) // 4)

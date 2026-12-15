import re
from typing import Optional, Tuple

UNIT_MULTIPLIERS = {
    "units": 1.0,
    "thousands": 1_000.0,
    "lakhs": 100_000.0,
    "millions": 1_000_000.0,
    "crores": 10_000_000.0,
    "billions": 1_000_000_000.0,
}


def canonical_unit_scale(scale: Optional[str]) -> str:
    if not scale:
        return "units"
    s = scale.strip().lower()
    mapping = {
        "unit": "units",
        "units": "units",
        "thousand": "thousands",
        "thousands": "thousands",
        "k": "thousands",
        "000s": "thousands",
        "lakh": "lakhs",
        "lakhs": "lakhs",
        "lac": "lakhs",
        "lacs": "lakhs",
        "million": "millions",
        "millions": "millions",
        "mn": "millions",
        "m": "millions",
        "crore": "crores",
        "crores": "crores",
        "cr": "crores",
        "billion": "billions",
        "billions": "billions",
        "bn": "billions",
        "b": "billions",
    }
    return mapping.get(s, "units")


def normalize_value(raw_value: Optional[float], unit_scale: str) -> Tuple[Optional[float], Optional[float]]:
    """
    Returns (normalized_base_units, normalized_millions).
    Missing values (None) remain None and are NEVER converted to zero.
    """
    if raw_value is None:
        return None, None
    scale_key = canonical_unit_scale(unit_scale)
    multiplier = UNIT_MULTIPLIERS[scale_key]
    base_val = raw_value * multiplier
    millions_val = base_val / 1_000_000.0
    return round(base_val, 4), round(millions_val, 6)


def parse_financial_number(text: Optional[str], default_scale: str = "units") -> Tuple[Optional[float], str]:
    """
    Parses a financial number string (handles negatives in parentheses, commas,
    currency prefixes, and inline scale suffixes).
    Returns (parsed_raw_number, detected_scale). Missing/non-numeric strings return (None, default_scale).
    """
    if text is None:
        return None, canonical_unit_scale(default_scale)

    cleaned = str(text).strip()
    if not cleaned or cleaned.lower() in {"-", "--", "—", "n/a", "na", "nil", "none", "null", "nm", "nd"}:
        return None, canonical_unit_scale(default_scale)

    # Reject percentages when expecting currency amounts unless handled elsewhere
    if cleaned.endswith("%"):
        return None, canonical_unit_scale(default_scale)

    is_negative = False
    if cleaned.startswith("(") and cleaned.endswith(")"):
        is_negative = True
        cleaned = cleaned[1:-1].strip()

    # Check inline scale suffixes
    detected_scale = canonical_unit_scale(default_scale)
    suffix_patterns = [
        (r"\b(?:crores?|cr\.?)\b", "crores"),
        (r"\b(?:lakhs?|lacs?)\b", "lakhs"),
        (r"\b(?:billions?|bn)\b", "billions"),
        (r"\b(?:millions?|mn)\b", "millions"),
        (r"\b(?:thousands?)\b", "thousands"),
    ]
    for pat, sc in suffix_patterns:
        if re.search(pat, cleaned, flags=re.IGNORECASE):
            detected_scale = sc
            cleaned = re.sub(pat, "", cleaned, flags=re.IGNORECASE).strip()
            break

    # Remove currency symbols & commas & whitespace
    cleaned = re.sub(r"[₹$€£,]", "", cleaned)
    cleaned = re.sub(r"\b(?:INR|USD|EUR|GBP|Rs\.?)\b", "", cleaned, flags=re.IGNORECASE).strip()

    # Handle single-letter scale suffixes like 125.4M, 3.2B, 450K
    letter_match = re.match(r"^([+-]?\d+(?:\.\d+)?)\s*([KMB])$", cleaned, re.IGNORECASE)
    if letter_match:
        num_str, suffix = letter_match.groups()
        suffix_map = {"k": "thousands", "m": "millions", "b": "billions"}
        detected_scale = suffix_map[suffix.lower()]
        val = float(num_str)
        return (-abs(val) if is_negative else val), detected_scale

    num_match = re.match(r"^([+-]?\d+(?:\.\d+)?)$", cleaned)
    if not num_match:
        return None, detected_scale

    val = float(num_match.group(1))
    if is_negative:
        val = -abs(val)
    return val, detected_scale

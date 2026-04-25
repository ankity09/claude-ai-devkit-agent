"""
PII redaction before memory storage.

Patterns covering common PII:
phone numbers, emails, SSNs, credit cards, IP addresses, API keys/tokens,
badge numbers, and phone extensions.
"""

import re
from typing import List, Tuple, Union

PII_PATTERNS: List[Union[Tuple[str, str], Tuple[str, str, int]]] = [
    # Phone numbers: 555-123-4567, 555.123.4567, 5551234567, +1-555-123-4567
    (r"\b\+?\d{1,2}[-.]?\d{3}[-.]?\d{3}[-.]?\d{4}\b", "[PHONE_REDACTED]"),
    # Email addresses
    (r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b", "[EMAIL_REDACTED]"),
    # Social Security Numbers: 123-45-6789
    (r"\b\d{3}-\d{2}-\d{4}\b", "[SSN_REDACTED]"),
    # Credit card numbers: 4111-1111-1111-1111, 4111111111111111
    (r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}[\s-]?\d{4}\b", "[CC_REDACTED]"),
    # IP addresses (private and public)
    (r"\b(?:\d{1,3}\.){3}\d{1,3}\b", "[IP_REDACTED]"),
    # Databricks PAT tokens: dapi...
    (r"\bdapi[a-f0-9]{32,}\b", "[DAPI_TOKEN_REDACTED]"),
    # Generic API keys / secrets: sk-..., token-..., key-... (20+ chars)
    (r"\b(?:sk|token|key|secret|password)[-_][A-Za-z0-9_-]{20,}\b", "[APIKEY_REDACTED]", re.IGNORECASE),
    # AWS access keys: AKIA...
    (r"\bAKIA[A-Z0-9]{16}\b", "[AWS_KEY_REDACTED]"),
    # Badge numbers: badge #12345, badge 1234
    (r"\bbadge\s*#?\s*\d{4,8}\b", "[BADGE_REDACTED]", re.IGNORECASE),
    # Phone extensions: ext 1234, extension 12345
    (r"\b(?:ext|extension)\s*\.?\s*\d{3,5}\b", "[EXT_REDACTED]", re.IGNORECASE),
]


def redact_pii(text: str) -> str:
    """Redact personally identifiable information from text."""
    result = text
    for pattern_info in PII_PATTERNS:
        if len(pattern_info) == 3:
            pattern, replacement, flags = pattern_info
            result = re.sub(pattern, replacement, result, flags=flags)
        else:
            pattern, replacement = pattern_info
            result = re.sub(pattern, replacement, result)
    return result

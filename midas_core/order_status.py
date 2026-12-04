"""Only explicitly recognized broker statuses may authorize progress.

Alternate spellings remain unknown until verified against the provider.
"""
TERMINAL = frozenset({"FILLED", "CANCELLED", "REJECTED", "FAILED", "EXPIRED"})
OPEN = frozenset({"PENDING", "SUBMITTED", "PARTIAL_FILLED"})


def classify_order_status(value):
    if isinstance(value, str):
        if value in TERMINAL:
            return "terminal"
        if value in OPEN:
            return "open"
    return "unknown"

"""Execution mode boundary. Live execution is deliberately unavailable."""
from enum import Enum


class ExecutionMode(Enum):
    PAPER = "paper"
    LIVE = "live"


def require_paper_mode(requested_mode, verified_account_mode):
    """Require explicit, matching modes from configuration and trusted account evidence.

    The caller must obtain verified_account_mode independently of configuration.
    No coercion, fallback, or live authorization is provided here.
    """
    if requested_mode is not ExecutionMode.PAPER:
        raise ValueError("Only explicit paper execution is enabled")
    if verified_account_mode is not ExecutionMode.PAPER:
        raise ValueError("Verified paper account required")
    return ExecutionMode.PAPER

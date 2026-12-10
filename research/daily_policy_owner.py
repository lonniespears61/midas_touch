"""Offline owner receipt verification. Private signing key must remain owner-controlled."""
import base64
import json
from datetime import datetime, timezone
from pathlib import Path

class OwnerVerifier:
    def __init__(self, public_key_path, clock=None):
        from cryptography.hazmat.primitives.serialization import load_pem_public_key
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        self.key = load_pem_public_key(Path(public_key_path).read_bytes())
        if not isinstance(self.key, Ed25519PublicKey):
            raise ValueError("Ed25519 owner key required")
        self.clock = clock or (lambda: datetime.now(timezone.utc))

    def __call__(self, receipt, hold_id):
        try:
            from cryptography.exceptions import InvalidSignature
            body, signature = receipt.split(".")
            raw = base64.b64decode(body, altchars=b"-_", validate=True)
            sig = base64.b64decode(signature, altchars=b"-_", validate=True)
            self.key.verify(sig, raw)
            data = json.loads(raw)
            if set(data) != {"purpose", "hold_id", "issued", "expires", "nonce"}:
                return False
            if data["purpose"] != "midas-paper-resume" or data["hold_id"] != hold_id:
                return False
            if not isinstance(data["nonce"], str) or len(data["nonce"]) < 16:
                return False
            issued, expires = (datetime.fromisoformat(data[k]) for k in ("issued", "expires"))
            now = self.clock()
            return issued <= now < expires and 0 < (expires-issued).total_seconds() <= 900
        except (ValueError, TypeError, KeyError, AttributeError, InvalidSignature):
            return False

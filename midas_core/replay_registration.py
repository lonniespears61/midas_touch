"""Manifest digest and independent registration verification, not self-attestation."""
from datetime import date
from hashlib import sha256
import json
from .zero_dte_replay import aware

def manifest_digest(sessions, input_hashes, benchmark_hash):
    sessions=tuple(sessions)
    if len(sessions)!=67 or any(type(d) is not date for d in sessions) or tuple(sorted(set(sessions)))!=sessions:
        raise ValueError("67 chronological sessions required")
    def valid(h):
        return isinstance(h,str) and len(h)==64 and all(c in "0123456789abcdef" for c in h)
    if set(input_hashes)!=set(sessions) or not all(valid(h) for h in input_hashes.values()) or not valid(benchmark_hash):
        raise ValueError("complete SHA256 manifest required")
    payload={"benchmark":benchmark_hash,"sessions":[[d.isoformat(),input_hashes[d]] for d in sessions],"split":[30,15,22]}
    return sha256(json.dumps(payload,sort_keys=True,separators=(",",":")).encode()).hexdigest()

def verify_registration(digest, registered_at, first_access_at, reference, verifier):
    aware(registered_at); aware(first_access_at)
    if not reference or registered_at>=first_access_at or verifier(reference,digest,registered_at,first_access_at) is not True:
        raise ValueError("independent registration not verified")
    return True

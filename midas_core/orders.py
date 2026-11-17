"""Canonical order identity shared by Joe, Warren, Felix and Barry."""
import hashlib
import json

REQUIRED_ORDER_FIELDS=("order_id","contract_id","side","quantity","order_type","time_in_force")

def order_fingerprint(order):
    missing=[x for x in REQUIRED_ORDER_FIELDS if order.get(x) in (None,"")]
    if missing: raise ValueError("order missing required fields: "+", ".join(missing))
    material={key:order.get(key) for key in sorted(order)
              if key not in {"created_at","notes","order_fingerprint"}}
    return hashlib.sha256(json.dumps(material,sort_keys=True,separators=(",",":"),default=str).encode()).hexdigest()

"""Normalize explicitly mapped broker position evidence; never infer contract IDs."""
from decimal import Decimal, InvalidOperation


def normalize_positions(rows, account_id, map_row):
    """map_row must be a verified broker-schema adapter, not a symbol heuristic."""
    if not isinstance(account_id, str) or not account_id or not isinstance(rows, list):
        raise ValueError("Invalid account-scoped snapshot")
    result = []
    seen = set()
    for raw in rows:
        row = map_row(raw)
        if not isinstance(row, dict) or row.get("account_id") != account_id:
            raise ValueError("Position account mismatch")
        if row.get("asset_type") != "option" or row.get("direction") != "long" or row.get("leg_count") != 1:
            raise ValueError("Unsupported position structure")
        contract = row.get("contract_id")
        if not isinstance(contract, str) or not contract.strip() or contract in seen:
            raise ValueError("Missing or duplicate exact contract identifier")
        seen.add(contract)
        quantities = []
        for key in ("quantity", "available_quantity"):
            try:
                value = Decimal(str(row.get(key)))
                if not value.is_finite() or value < 0 or value != value.to_integral_value():
                    raise ValueError("Invalid option quantity")
                quantities.append(int(value))
            except (InvalidOperation, TypeError) as exc:
                raise ValueError("Invalid option quantity") from exc
        held, available = quantities
        if held <= 0 or available > held:
            raise ValueError("Inconsistent position quantities")
        result.append({"paper_only": True, "paper_account_id": account_id,
                       "contract_id": contract, "quantity": held,
                       "available_quantity": available})
    return result

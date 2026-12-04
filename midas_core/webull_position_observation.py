"""Joe's read-only observations from Webull v3 account position rows.

Field definitions: https://developer.webull.com/apis/docs/reference/account-position.md
The endpoint describes cost_price as cost basis. It does not specify included
expenses, an option closeable quantity, or an estimated closing cost.
"""
import re
from decimal import Decimal, InvalidOperation

from midas_core.option_quotes import read_option_quote
from midas_core.position_observation import observe_positions


_OCC = re.compile(r"([A-Z][A-Z0-9.]{0,5}) *(\d{6}[CP]\d{8})", re.ASCII)


def _contract_id(row):
    if row.get("instrument_type") != "OPTION" or row.get("option_strategy") != "SINGLE":
        return None
    symbols = [row.get("symbol")]
    if "legs" in row:
        legs = row["legs"]
        if not isinstance(legs, list) or len(legs) != 1 or not isinstance(legs[0], dict):
            return None
        symbols.append(legs[0].get("symbol"))
    # A broker-supplied OCC code may have a padded root. An underlying alone
    # cannot identify a contract. If both rows name instruments they must agree.
    if any(not isinstance(s, str) for s in symbols):
        return None
    for symbol in symbols:
        match = _OCC.fullmatch(symbol)
        if match:
            root, series = match.groups()
            exact = root + series
            if all(s == root or (_OCC.fullmatch(s) and s.replace(" ", "") == exact)
                   for s in symbols):
                return exact
    return None


def _decimal_field(raw):
    if not isinstance(raw, str):
        return None
    try:
        value = Decimal(raw)
    except InvalidOperation:
        return None
    return str(value) if value.is_finite() else None


def observe_account_positions(client, account_id, rows):
    """Observe each row from the selected account without persisting its ID."""
    positions = []
    facts = []
    for row in rows:
        positions.append({"paper_only": True, "paper_account_id": account_id,
                          "contract_id": _contract_id(row)})
        cost_price = _decimal_field(row.get("cost_price")) if row.get("currency") == "USD" else None
        facts.append({"reported_quantity": _decimal_field(row.get("quantity")),
                      "broker_cost_price_usd": cost_price})

    observations = observe_positions(positions, None, lambda contract: read_option_quote(client, contract))
    for observation, fields in zip(observations, facts):
        del observation["paper_account_id"]
        observation.update(fields)
        observation["missing_evidence"] = ["available_quantity", "acquisition_total", "closing_cost"]
    return observations

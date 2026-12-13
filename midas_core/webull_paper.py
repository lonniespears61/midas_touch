"""Read-only Webull PaperTrade connection diagnostics.

This module never places, replaces, or cancels an order. It verifies that the
sandbox credentials can read accounts, balances, positions, and open orders.
"""
import argparse
import json
import logging
import os

SANDBOX_ENDPOINT = "api.sandbox.webull.com"


def _error_detail(status, code):
    # Free-text broker messages can contain request parameters and identifiers.
    allowed_codes = {"OPENAPI_PARAM_ERR", "INVALID_PARAMETER", "INVALID_TOKEN", "UNAUTHORIZED",
                     "INSUFFICIENT_PERMISSION", "ORDER_NOT_FOUND", "INVALID_SIGNATURE",
                     "OPENAPI_NO_TRADING_TIME", "OAUTH_OPENAPI_NO_TRADING_TIME",
                     "OPENAPI_NO_NIGHT_TRADING_TIME", "SYSTEM_ERROR"}
    detail = f"HTTP {status}" if type(status) is int else "no usable response"
    return f"{detail}, {code}" if isinstance(code, str) and code in allowed_codes else detail


def paper_request(label, method, *args, **kwargs):
    """Expose the operation and HTTP status without SDK request or response dumps."""
    code = None
    try:
        response = method(*args, **kwargs)
        status = response.status_code
        if status == 200:
            return response.json()
    except Exception as exc:
        status = getattr(exc, "http_status", None)
        code = getattr(exc, "error_code", None)
    detail = _error_detail(status, code)
    raise RuntimeError(f"Webull PaperTrade {label} failed ({detail})")


def _masked_account(account_id):
    text = str(account_id)
    return f"...{text[-4:]}" if len(text) > 4 else "..."


def _open_order_count(order_api, account_id):
    cursor = None
    seen = set()
    count = 0
    while True:
        page = paper_request("open orders", order_api.list_order_open, account_id, pagination_key=cursor)
        if not isinstance(page, dict) or not isinstance(page.get("data"), list):
            raise RuntimeError("Unexpected paper open orders response")
        if page.get("account_id",account_id) != account_id:
            raise RuntimeError("Open-order snapshot account mismatch")
        for group in page["data"]:
            if not isinstance(group, dict) or not isinstance(group.get("orders"), list):
                raise RuntimeError("Missing open order details")
            if (group.get("account_id",account_id) != account_id or any(not isinstance(r,dict) or
                        r.get("account_id",account_id) != account_id for r in group["orders"])):
                raise RuntimeError("Open-order snapshot account mismatch")
            count += len(group["orders"])
        cursor = page.get("pagination_key")
        if not cursor:
            if page.get("has_next") not in (False,None):
                raise RuntimeError("Incomplete open-order snapshot")
            return count
        if not isinstance(cursor, str) or cursor in seen:
            raise RuntimeError("Invalid open orders pagination key")
        seen.add(cursor)


def create_trade_client(app_key, app_secret):
    if not app_key or not app_secret:
        raise RuntimeError("WEBULL_APP_KEY and WEBULL_APP_SECRET are required")
    try:
        from webull.core.client import ApiClient
        from webull.trade.trade_client import TradeClient
    except ImportError as exc:
        raise RuntimeError(
            "Install the official SDK: pip install webull-openapi-python-sdk"
        ) from exc

    # The SDK logs signed requests on errors and has a separate HTTP debug handler.
    logging.getLogger("webull").setLevel(logging.CRITICAL + 1)
    for name in list(logging.Logger.manager.loggerDict):
        if name.startswith("webull."):
            logging.getLogger(name).disabled = True
    api_client = ApiClient(app_key, app_secret, "us", verify=True, auto_retry=False)
    api_client.add_endpoint("us", SANDBOX_ENDPOINT)
    # Supplying a stream configuration prevents TradeClient installing a file logger.
    api_client.set_stream_logger(log_level=logging.CRITICAL + 1)
    try:
        return TradeClient(api_client)
    except Exception as exc:
        detail = _error_detail(getattr(exc, "http_status", None), getattr(exc, "error_code", None))
    raise RuntimeError(f"Webull PaperTrade initialization failed ({detail})")


def read_position_rows(trade_client, account_id):
    """Retrieve raw account-scoped sandbox position rows without placing orders."""
    if not isinstance(account_id, str) or not account_id:
        raise ValueError("An explicit paper account is required")
    positions = paper_request("positions", trade_client.account_v2.get_account_position, account_id)
    rows = positions.get("data") if isinstance(positions, dict) else positions
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        raise RuntimeError("Unexpected paper positions response")
    if isinstance(positions, dict) and (positions.get("pagination_key")
                                       or positions.get("has_next") not in (None, False)):
        raise RuntimeError("Incomplete paper position snapshot")
    if ((isinstance(positions, dict) and positions.get("account_id", account_id) != account_id)
            or any(row.get("account_id", account_id) != account_id for row in rows)):
        raise RuntimeError("Paper position account mismatch")
    return rows


def select_paper_account(trade_client, requested_account_id=None, *, account_class=None):
    accounts = paper_request("account list", trade_client.account_v2.get_account_list)
    if not isinstance(accounts, list) or not accounts:
        raise RuntimeError("Webull sandbox returned no paper accounts")

    if account_class and requested_account_id:
        raise RuntimeError("Select by account class or WEBULL_ACCOUNT_ID, one at a time")
    if account_class:
        matches = [a for a in accounts if a.get("account_class") == account_class]
        if len(matches) != 1:
            raise RuntimeError("Account class must identify exactly one paper account")
        account = matches[0]
    elif requested_account_id:
        matches = [
            account for account in accounts
            if str(account.get("account_id")) == str(requested_account_id)
        ]
        if len(matches) != 1:
            raise RuntimeError("WEBULL_ACCOUNT_ID did not match one paper account")
        account = matches[0]
    elif len(accounts) == 1:
        account = accounts[0]
    else:
        raise RuntimeError(
            "Multiple paper accounts found; set WEBULL_ACCOUNT_ID explicitly"
        )

    account_id = account.get("account_id")
    if not account_id:
        raise RuntimeError("Paper account response is missing account_id")
    return account


def account_checks(trade_client, account, position_rows):
    account_id = account["account_id"]
    balance = paper_request("balance", trade_client.account_v2.get_account_balance, account_id)
    if not balance or not isinstance(balance, dict):
        raise RuntimeError("Paper account balance missing")
    if "account_id" in balance and balance["account_id"] != account_id:
        raise RuntimeError("Paper balance account mismatch")
    open_count = _open_order_count(trade_client.order_v3, account_id)
    return {
        "environment": "Webull PaperTrade sandbox",
        "connected": True,
        "account": _masked_account(account_id),
        "account_type": account.get("account_type"),
        "balance_readable": True,
        "position_count": len(position_rows),
        "open_order_count": open_count,
        "permissions_verified": ["accounts", "balances", "positions", "open_orders"],
        "trading_attempted": False,
    }


def run_connection_check(trade_client, requested_account_id=None, *, account_class=None):
    account = select_paper_account(trade_client, requested_account_id, account_class=account_class)
    return account_checks(trade_client, account, read_position_rows(trade_client, account["account_id"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--account-class", help="Select one unique sandbox account class for this check")
    args = parser.parse_args()
    client = create_trade_client(
        os.environ.get("WEBULL_APP_KEY"),
        os.environ.get("WEBULL_APP_SECRET"),
    )
    report = run_connection_check(client, os.environ.get("WEBULL_ACCOUNT_ID"), account_class=args.account_class)
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

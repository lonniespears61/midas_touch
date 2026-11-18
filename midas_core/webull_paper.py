"""Read-only Webull PaperTrade connection diagnostics.

This module never places, replaces, or cancels an order. It verifies that the
sandbox credentials can read accounts, balances, positions, and open orders.
"""
import json
import os

SANDBOX_ENDPOINT = "api.sandbox.webull.com"


def _json_response(response, label):
    status = getattr(response, "status_code", None)
    if status != 200:
        raise RuntimeError(f"{label} failed with HTTP {status}")
    return response.json()


def _masked_account(account_id):
    text = str(account_id)
    return f"...{text[-4:]}" if len(text) > 4 else "..."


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

    api_client = ApiClient(app_key, app_secret, "us")
    api_client.add_endpoint("us", SANDBOX_ENDPOINT)
    return TradeClient(api_client)


def run_connection_check(trade_client, requested_account_id=None):
    accounts = _json_response(
        trade_client.account_v2.get_account_list(), "account list"
    )
    if not isinstance(accounts, list) or not accounts:
        raise RuntimeError("Webull sandbox returned no paper accounts")

    if requested_account_id:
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

    balance = _json_response(
        trade_client.account_v2.get_account_balance(account_id), "balance"
    )
    positions = _json_response(
        trade_client.account_v2.get_account_position(account_id), "positions"
    )
    open_orders = _json_response(
        trade_client.order_v3.get_order_open(account_id=account_id), "open orders"
    )

    position_rows = positions.get("data", positions) if isinstance(positions, dict) else positions
    order_rows = open_orders.get("data", open_orders) if isinstance(open_orders, dict) else open_orders
    return {
        "environment": "Webull PaperTrade sandbox",
        "connected": True,
        "account": _masked_account(account_id),
        "account_type": account.get("account_type"),
        "balance_readable": balance is not None,
        "position_count": len(position_rows) if isinstance(position_rows, list) else None,
        "open_order_count": len(order_rows) if isinstance(order_rows, list) else None,
        "permissions_verified": ["accounts", "balances", "positions", "open_orders"],
        "trading_attempted": False,
    }


def main():
    client = create_trade_client(
        os.environ.get("WEBULL_APP_KEY"),
        os.environ.get("WEBULL_APP_SECRET"),
    )
    report = run_connection_check(client, os.environ.get("WEBULL_ACCOUNT_ID"))
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

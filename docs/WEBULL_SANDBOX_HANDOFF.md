# Webull sandbox handoff for Mr. Jones

This is the only remaining external-access gate for PR #4. Jones's adapter and deterministic tests are already present. No live trading is authorized.

## What Lonnie will eventually do

Use the Webull website, not the mobile app. On a phone browser, enable **Desktop site** if the controls are hidden.

1. Sign in to the official Webull website.
2. Open the avatar menu and choose **Developer Console**.
3. Confirm the switch to the **PaperTrade** environment.
4. Open **API Keys** and select **Apply for OpenAPI for PaperTrade**.
5. After automatic sandbox approval, select **Register an API Application**.
6. Name it `Midas Jones Sandbox`.
7. Select the minimum available permission that includes **Market Data**. Do not enable production trading.
8. Generate the App Key and App Secret.

Webull displays the sandbox credentials once. Do not paste them into chat, issues, pull requests, source files or workflow logs.

## Secret names

Store the values as encrypted GitHub Actions repository secrets:

- `WEBULL_APP_KEY`
- `WEBULL_APP_SECRET`

The workflow must reference those names through GitHub's `secrets` context. The values themselves must never appear in YAML or code.

## Validation command

The adapter writes Webull bars to a Jones input file:

```sh
python agents/02-mr-jones/webull_adapter.py \
  --symbol SPY \
  --endpoint api.sandbox.webull.com \
  --output agents/02-mr-jones/runtime/webull_input.json
python agents/02-mr-jones/jones.py \
  --input agents/02-mr-jones/runtime/webull_input.json \
  --output agents/02-mr-jones/runtime/webull
```

Successful authentication alone is not enough. Before merge, review must confirm:

- source says Webull OpenAPI sandbox;
- sandbox warning is visible;
- one-minute bars are chronological and valid;
- three- and five-minute bars are derived;
- no order or trading client is present;
- no credential appears in artifacts or logs.

If Webull returns HTTP 403, record it as a missing market-data entitlement rather than substituting fixture data.

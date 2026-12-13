# alert-bot

A Discord bot that watches any element on a web page (a price, a stock label, a headline)
and posts an alert in your channel when it changes. Portfolio sample of the bots I build for clients.

<!-- TODO: add a screenshot of an alert embed at docs/alert.png -->

## Commands

| command | what it does |
|---|---|
| `/watch url selector [label]` | start watching; the bot checks the page right away and shows the current value |
| `/watches` | list this channel's watches with their last value |
| `/unwatch id` | stop a watch (only from the channel that created it) |
| `/check` | check this channel's watches now instead of waiting |

Every `CHECK_MINUTES` (default 10) the bot checks all watches and sends an embed with **Before** / **Now**
when a value changes. Watches are kept in a local SQLite file, so they survive restarts.

Example: `/watch url:https://books.toscrape.com/catalogue/a-light-in-the-attic_1000/index.html selector:.product_main .price_color label:Attic price`

## Set up

1. In the [Discord Developer Portal](https://discord.com/developers/applications) create an application → **Bot** → copy the token.
2. **OAuth2 → URL Generator**: scopes `bot` + `applications.commands`, permissions *Send Messages* + *Embed Links*. Open the URL and add the bot to your server.
3. Install and run (Python 3.10+):

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env     # then put your token in .env
python bot.py
```

Set `GUILD_ID` in `.env` to your server id to make the slash commands appear instantly (global commands can take up to an hour).

## Tests

```bash
pytest -q
```

Tests cover the selector extraction, change detection, storage and command registration without a Discord token.

## Design notes

- `watcher.py` holds all the logic (fetch, extract, store) with no Discord code, so it's easy to test and reuse (e.g. a Telegram version).
- A selector that stops matching is not reported as a change, to avoid alert spam when a site is down.
- Network errors are logged and skipped; the loop keeps running.
- The token lives only in `.env`, which is git-ignored.

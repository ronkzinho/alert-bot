import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from watcher import Store, changed, extract  # noqa: E402

HTML = '<div class="product"><p class="price_color"> £51.77 </p><p class="stock">In  stock\n(22)</p></div>'


def test_extract():
    assert extract(HTML, ".price_color") == "£51.77"
    assert extract(HTML, ".stock") == "In stock (22)"
    assert extract(HTML, ".missing") is None


def test_changed():
    assert changed("£51.77", "£49.99")
    assert not changed("£51.77", "£51.77")
    assert not changed("£51.77", None)  # selector broke: don't spam an alert
    assert changed(None, "£1.00")


def test_store(tmp_path):
    store = Store(tmp_path / "w.db")
    wid = store.add(123, "https://example.com", ".price", "Example", "1")
    store.add(456, "https://example.org", "h1", "Other", "x")
    assert [w.id for w in store.list(123)] == [wid]
    assert len(store.list()) == 2
    store.update_value(wid, "2")
    assert store.list(123)[0].last_value == "2"
    assert not store.remove(wid, 456)  # other channel can't delete it
    assert store.remove(wid, 123)
    assert store.list(123) == []


def test_bot_imports():
    import bot  # noqa: F401  # commands register without a token or network

    names = {c.name for c in bot.bot.tree.get_commands()}
    assert names == {"watch", "watches", "unwatch", "check"}


def test_live_fetch():
    """Hits books.toscrape.com once; skipped offline."""
    import aiohttp
    import pytest

    from watcher import fetch_value

    async def run():
        async with aiohttp.ClientSession() as s:
            return await fetch_value(
                s, "https://books.toscrape.com/catalogue/a-light-in-the-attic_1000/index.html", ".product_main .price_color"
            )

    try:
        value = asyncio.run(run())
    except aiohttp.ClientError:
        pytest.skip("offline")
    assert value.endswith("51.77")

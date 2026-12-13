"""Discord alert bot: watch any web page element (price, stock, headline) and post when it changes.

Slash commands:
  /watch url selector [label]   start watching (CSS selector, e.g. ".price_color")
  /watches                      list this channel's watches
  /unwatch id                   stop a watch
  /check                        check this channel's watches now
"""
from __future__ import annotations

import logging
import os

import aiohttp
import discord
from discord import app_commands
from discord.ext import tasks
from dotenv import load_dotenv

from watcher import Store, changed, fetch_value

load_dotenv()
TOKEN = os.environ.get("DISCORD_TOKEN", "")
CHECK_MINUTES = float(os.environ.get("CHECK_MINUTES", "10"))
GUILD_ID = os.environ.get("GUILD_ID")  # optional: instant command sync in one server

log = logging.getLogger("alert-bot")


class AlertBot(discord.Client):
    def __init__(self) -> None:
        super().__init__(intents=discord.Intents.default())
        self.tree = app_commands.CommandTree(self)
        self.store = Store(os.environ.get("DB_PATH", "watches.db"))
        self.http_session: aiohttp.ClientSession | None = None

    async def setup_hook(self) -> None:
        self.http_session = aiohttp.ClientSession()
        if GUILD_ID:
            guild = discord.Object(id=int(GUILD_ID))
            self.tree.copy_global_to(guild=guild)
            await self.tree.sync(guild=guild)
        else:
            await self.tree.sync()
        self.poll.change_interval(minutes=CHECK_MINUTES)
        self.poll.start()

    async def close(self) -> None:
        if self.http_session:
            await self.http_session.close()
        await super().close()

    async def check(self, channel_id: int | None = None) -> int:
        """Check watches, post alerts for changes; returns how many changed."""
        count = 0
        for w in self.store.list(channel_id):
            try:
                value = await fetch_value(self.http_session, w.url, w.selector)
            except Exception as exc:  # network errors shouldn't stop the loop
                log.warning("Watch %d failed: %s", w.id, exc)
                continue
            if changed(w.last_value, value):
                self.store.update_value(w.id, value)
                count += 1
                channel = self.get_channel(w.channel_id)
                if channel:
                    embed = discord.Embed(title=f"🔔 {w.label} changed", url=w.url, color=0x2F5597)
                    embed.add_field(name="Before", value=(w.last_value or "—")[:1024], inline=True)
                    embed.add_field(name="Now", value=value[:1024], inline=True)
                    await channel.send(embed=embed)
        return count

    @tasks.loop(minutes=10)
    async def poll(self) -> None:
        await self.check()

    @poll.before_loop
    async def before_poll(self) -> None:
        await self.wait_until_ready()


bot = AlertBot()


@bot.tree.command(description="Watch a web page element and get an alert when it changes")
@app_commands.describe(url="Page URL", selector="CSS selector, e.g. .price_color", label="Name shown in alerts")
async def watch(interaction: discord.Interaction, url: str, selector: str, label: str | None = None) -> None:
    await interaction.response.defer(thinking=True)
    try:
        value = await fetch_value(bot.http_session, url, selector)
    except Exception as exc:
        await interaction.followup.send(f"Couldn't load that page: {exc}")
        return
    if value is None:
        await interaction.followup.send("That selector didn't match anything on the page.")
        return
    watch_id = bot.store.add(interaction.channel_id, url, selector, label or url, value)
    await interaction.followup.send(f"Watching **{label or url}** (id {watch_id}). Current value: `{value[:200]}`")


@bot.tree.command(description="List this channel's watches")
async def watches(interaction: discord.Interaction) -> None:
    items = bot.store.list(interaction.channel_id)
    if not items:
        await interaction.response.send_message("No watches here yet. Add one with /watch.")
        return
    lines = [f"`{w.id}` **{w.label}** — `{(w.last_value or '—')[:60]}`" for w in items]
    await interaction.response.send_message("\n".join(lines))


@bot.tree.command(description="Stop a watch")
async def unwatch(interaction: discord.Interaction, id: int) -> None:
    ok = bot.store.remove(id, interaction.channel_id)
    await interaction.response.send_message("Removed." if ok else "No watch with that id in this channel.")


@bot.tree.command(description="Check this channel's watches now")
async def check(interaction: discord.Interaction) -> None:
    await interaction.response.defer(thinking=True)
    n = await bot.check(interaction.channel_id)
    await interaction.followup.send(f"Checked. {n} change(s) found." if n else "Checked. No changes.")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if not TOKEN:
        raise SystemExit("Set DISCORD_TOKEN in .env (see .env.example)")
    bot.run(TOKEN, log_handler=None)


if __name__ == "__main__":
    main()

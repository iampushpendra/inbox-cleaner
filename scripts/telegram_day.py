"""One Telegram message when a day's posts are all published and live.

Kept identical in affiliate-daily, inbox-cleaner and sector-delta. Credentials
(TG_TOKEN, TG_CHAT) are read from ~/.ta-system.env, shared with the ta-system bot.
"""
import html
import json
import os
import shlex
import time
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path

ENV = Path(os.environ.get("TELEGRAM_ENV_FILE", Path.home() / ".ta-system.env"))
WAITS = (10, 30, 0)  # seconds after each failed try


def credentials():
    found = {}
    for line in ENV.read_text().splitlines():
        for word in shlex.split(line, comments=True):
            key, eq, value = word.partition("=")
            if eq:
                found[key] = value
    return found["TG_TOKEN"], found["TG_CHAT"]


def is_live(url):
    request = urllib.request.Request(url, headers={"User-Agent": "daily-blog-check"})
    with urllib.request.urlopen(request, timeout=20) as reply:
        return reply.status == 200


def send(text):
    token, chat = credentials()
    body = dict(chat_id=chat, text=text, parse_mode="HTML", link_preview_options=dict(is_disabled=True))
    request = urllib.request.Request(f"https://api.telegram.org/bot{token}/sendMessage", json.dumps(body).encode(),
                                     {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=20) as reply:
        reply.read()


def retry(action, *args):
    for wait in WAITS:
        try:
            return action(*args)
        except OSError:
            if not wait:
                raise
            time.sleep(wait)


def message(name, day, urls, target, refreshed=(), queued=None):
    link = lambda url: f'<a href="{html.escape(url)}">{html.escape(url.rstrip("/").split("/")[-1].removesuffix(".html"))}</a>'
    lines = [f"✅ <b>{html.escape(name)}</b>: {len(urls)}/{target} published, {date.fromisoformat(day):%d %b}"]
    lines += [f"• {link(url)}" for url in urls]
    lines += [f"♻️ Refreshed: {link(url)}" for url in refreshed]
    if queued is not None:
        lines.append(f"{queued} topics queued")
    return "\n".join(lines)


def report(state, log, name, day, urls, target=5, refreshed=(), queued=None):
    """Send the day's message once. Never raises: publishing must not depend on
    Telegram. An unsent message is tried again by the day's next run."""
    marker = Path(state) / "telegram-sent.txt"
    try:
        if len(urls) < target or (marker.exists() and marker.read_text().strip() == day):
            return False
        for url in (*urls, *refreshed):
            if not retry(is_live, url):
                raise OSError("page not live")
        retry(send, message(name, day, urls, target, refreshed, queued))
        marker.write_text(day)
        log("telegram: sent")
        return True
    except Exception as error:  # the text of some errors holds the URL, and so the token
        code = f" {error.code}" if isinstance(error, urllib.error.HTTPError) else ""
        log(f"telegram: not sent ({type(error).__name__}{code})")
        return False

"""Reject stock AI phrasing before a page is published.

Runs the Vale rules in prose_rules/ on the visible text of an HTML or markdown
page. Kept identical in affiliate-daily, inbox-cleaner and sector-delta.
"""
import html
import json
import re
import subprocess
import tempfile
from pathlib import Path

RULES = Path(__file__).resolve().parent / "prose_rules"
BLOCKS = r"p|h\d|li|ul|ol|dl|dt|dd|table|thead|tbody|tr|td|th|div|section|article|main|br|summary|details|blockquote|aside|title"


def visible(page):
    """Readable text, one paragraph per block. Code is masked: it is not prose."""
    described = re.findall(r'<meta\s+name="description"\s+content="([^"]*)"', page)
    page = re.sub(r"(?is)<(script|style|nav|footer|svg)\b.*?</\1>|<!--.*?-->", "", page)
    page = re.sub(r"(?is)<(code|pre)\b.*?</\1>|`[^`\n]+`", "code", page)
    page = re.sub(rf"(?i)</?(?:{BLOCKS})\b[^>]*>", "\n\n", page)
    page = html.unescape(re.sub(r"<[^>]+>|\{\{.*?\}\}", "", page))
    lines = [re.sub(r"\s+", " ", line).strip() for line in [*described, *page.splitlines()]]
    return "\n\n".join(line for line in lines if line)


def problems(page, styles="Voices, Human, House"):
    """What the writer must fix, one line each. Raises RuntimeError if Vale cannot run."""
    text = visible(page)
    with tempfile.TemporaryDirectory() as folder:
        config = Path(folder) / "vale.ini"
        config.write_text(f"StylesPath = {RULES}\nMinAlertLevel = error\n[*.txt]\nBasedOnStyles = {styles}\n")
        try:
            done = subprocess.run(["vale", "--config", str(config), "--output=JSON", "--ext=.txt"],
                                  input=text or "Empty.", capture_output=True, text=True, timeout=60)
            found = json.loads(done.stdout)
        except (OSError, ValueError, subprocess.TimeoutExpired) as error:
            raise RuntimeError(f"the writing check (vale) could not run: {error}")
    if done.returncode > 1 or "Code" in found:
        raise RuntimeError(f"the writing check (vale) could not run: {(done.stdout + done.stderr)[-200:]}")
    lines = text.splitlines()
    return [f'wording: {alert["Message"]} In: "{lines[alert["Line"] - 1][:160]}"' for alerts in found.values() for alert in alerts]

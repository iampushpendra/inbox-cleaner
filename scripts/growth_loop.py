"""Search Console feedback loop: decides what to write or rework next.

Search data stays in STATE, outside this public repo. Standard library only
(openssl signs the service-account token).

  growth_loop.py sync | rank | report
"""
import base64
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATE = Path(os.environ.get("INBOX_GROWTH_STATE", Path.home() / ".local/share/inbox-cleaner-growth"))
KEY = Path.home() / ".config/claude-seo/service-account-inbox-cleaner.json"
SITE = "https://inbox-cleaner.vercel.app/"

# Rough click-through rate by position. Only used to rank pages against each
# other, so the shape matters and the exact values do not.
CTR = [.28, .15, .11, .08, .06, .045, .035, .03, .025, .02]
STOP = set("a an and are be can do does for from how i in is it my of on or that the this to what when why with "
           "gmail email emails google inbox".split())
TROUBLE = re.compile(r"not-|missing|still|wrong|greyed|cant|stuck|coming-back|no-results|error|limit|bug|fail|full")
REFRESH_COOLDOWN = 28


def load(name, default):
    path = STATE / name
    return json.loads(path.read_text()) if path.exists() else default


def save(name, value):
    STATE.mkdir(parents=True, exist_ok=True)
    tmp = STATE / (name + ".tmp")
    tmp.write_text(json.dumps(value, indent=1))
    tmp.replace(STATE / name)


def _token():
    import time
    key = json.loads(KEY.read_text())
    enc = lambda raw: base64.urlsafe_b64encode(raw).rstrip(b"=")
    now = int(time.time())
    claim = dict(iss=key["client_email"], scope="https://www.googleapis.com/auth/webmasters.readonly",
                 aud=key["token_uri"], iat=now, exp=now + 3600)
    message = enc(b'{"alg":"RS256","typ":"JWT"}') + b"." + enc(json.dumps(claim).encode())
    with tempfile.NamedTemporaryFile("w") as pem:  # created 0600, removed on close
        pem.write(key["private_key"])
        pem.flush()
        signature = subprocess.run(["openssl", "dgst", "-sha256", "-sign", pem.name], input=message,
                                   capture_output=True, check=True).stdout
    form = dict(grant_type="urn:ietf:params:oauth:grant-type:jwt-bearer",
                assertion=(message + b"." + enc(signature)).decode())
    with urllib.request.urlopen(key["token_uri"], urllib.parse.urlencode(form).encode(), timeout=30) as reply:
        return json.load(reply)["access_token"]


def sync():
    token = _token()
    end = date.today() - timedelta(days=3)  # Search Console data lags 2-3 days

    def query(dimensions):
        body = dict(startDate=str(end - timedelta(days=27)), endDate=str(end), dimensions=dimensions, rowLimit=25000)
        request = urllib.request.Request(
            f"https://www.googleapis.com/webmasters/v3/sites/{urllib.parse.quote(SITE, safe='')}/searchAnalytics/query",
            json.dumps(body).encode(), {"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=60) as reply:
            return [dict(keys=r["keys"], clicks=r["clicks"], impressions=r["impressions"],
                         position=round(r["position"], 1)) for r in json.load(reply).get("rows", [])]

    data = dict(end=str(end), pages={}, queries=[])
    for row in query(["page"]):
        data["pages"][slug_of(row["keys"][0])] = {k: row[k] for k in ("clicks", "impressions", "position")}
    for row in query(["query", "page"]):
        data["queries"].append(dict(query=row["keys"][0], slug=slug_of(row["keys"][1]), clicks=row["clicks"],
                                    impressions=row["impressions"], position=row["position"]))
    save("gsc.json", data)
    history = load("history.json", {})
    history[str(end)] = dict(clicks=sum(p["clicks"] for p in data["pages"].values()),
                             impressions=sum(p["impressions"] for p in data["pages"].values()))
    save("history.json", history)
    return data


def slug_of(url):
    return url.split("#")[0].split("?")[0].replace(SITE, "").replace("blog/", "", 1).removesuffix(".html") or "home"


def words(text):
    return {w.rstrip("s") for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOP}


def similarity(a, b):
    a, b = words(a), words(b)
    return len(a & b) / len(a | b) if a and b else 0.0


def missed_clicks(page):
    position = page["position"]
    expected = CTR[min(9, max(0, round(position) - 1))] if position <= 10.5 else .01
    return max(0.0, page["impressions"] * expected - page["clicks"])


def _lift(groups, prior_mean, strength=5):
    """Average impressions per group relative to the site, shrunk toward 1.0."""
    return {key: (sum(v) + strength * prior_mean) / ((len(v) + strength) * prior_mean) for key, v in groups.items()}


def rank_topics(topics, gsc, drafts=()):
    """Pending topics, best first. Learns from which published posts earned impressions."""
    published = [t for t in topics if t["status"] == "published"]
    # log damps one breakout page so it cannot decide a whole cluster by itself
    seen = {t["slug"]: math.log1p(gsc["pages"].get(t["slug"], {}).get("impressions", 0)) for t in published}
    mean = (sum(seen.values()) / len(seen) if seen else 0) or 1
    clusters, kinds = defaultdict(list), defaultdict(list)
    for t in published:
        clusters[t.get("cluster")].append(seen[t["slug"]])
        kinds[bool(TROUBLE.search(t["slug"]))].append(seen[t["slug"]])
    cluster_lift, kind_lift = _lift(clusters, mean), _lift(kinds, mean)

    ranked = []
    for t in topics:
        if t["status"] != "pending":
            continue
        demand = sum(q["impressions"] * similarity(t["target_query"], q["query"]) for q in gsc["queries"]
                     if similarity(t["target_query"], q["query"]) >= .34)
        score = (1 + math.log1p(demand)) * cluster_lift.get(t.get("cluster"), 1) \
            * kind_lift.get(bool(TROUBLE.search(t["slug"])), 1) \
            * (1.25 if str(t.get("priority")) == "1" else 1) \
            * (1.2 if t["slug"] in drafts else 1)  # a finished draft costs half as much to ship
        ranked.append((round(score, 3), t["slug"]))
    return sorted(ranked, reverse=True)


def rank_refreshes(gsc, modified, ledger, today=None):
    """Published pages that are seen but not clicked, most missed clicks first."""
    today = today or date.today()
    last = {}
    for entry in ledger:
        last[entry["slug"]] = max(last.get(entry["slug"], ""), entry["date"])
    ranked = []
    for slug, page in gsc["pages"].items():
        if slug not in modified or page["impressions"] < 100 or not 3 < page["position"] <= 20:
            continue
        touched = max(last.get(slug, ""), modified[slug])
        if (today - date.fromisoformat(touched)).days < REFRESH_COOLDOWN:
            continue  # leave a full measurement window between changes
        ranked.append((round(missed_clicks(page), 1), slug))
    return sorted(ranked, reverse=True)


def uncovered(topics, gsc):
    """Queries Google already tests us on that no topic answers directly."""
    totals = defaultdict(int)
    for q in gsc["queries"]:
        if " " in q["query"] and "site:" not in q["query"]:
            totals[q["query"]] += q["impressions"]
    targets = [t["target_query"] for t in topics]
    gaps = [(n, q) for q, n in totals.items() if n >= 2 and max((similarity(q, t) for t in targets), default=0) < .5]
    return sorted(gaps, reverse=True)[:60]


def queries_for(gsc, slug, target=""):
    rows = [q for q in gsc["queries"] if q["slug"] == slug or (target and similarity(target, q["query"]) >= .34)]
    return sorted(rows, key=lambda q: -q["impressions"])[:25]


def results(ledger, gsc, today=None):
    """Before/after for changes old enough to have a full window after them."""
    today = today or date.today()
    out = []
    for entry in ledger:
        if (today - date.fromisoformat(entry["date"])).days >= 31:
            out.append(dict(entry, after=gsc["pages"].get(entry["slug"], dict(clicks=0, impressions=0, position=None))))
    return out


def modified_dates(root=ROOT):
    dates = {}
    for path in (root / "docs/blog").glob("*.html"):
        match = re.search(r'"dateModified":\s*"([^"]+)"', path.read_text())
        if match:
            dates[path.stem] = match.group(1)
    return dates


def main():
    command = sys.argv[1] if len(sys.argv) == 2 else ""
    if command == "sync":
        data = sync()
        print(f'28 days to {data["end"]}: {len(data["pages"])} pages, {len(data["queries"])} query rows')
        return 0
    gsc = load("gsc.json", dict(pages={}, queries=[]))
    topics = json.loads((ROOT / "scripts/blog-topics.json").read_text())
    ledger = load("ledger.json", [])
    if command == "rank":
        drafts = {p.stem for p in (ROOT / "internal/blog-drafts").glob("*.html")}
        print("New posts:", *(f"  {s:6} {n}" for s, n in rank_topics(topics, gsc, drafts)[:15]), sep="\n")
        print("Refreshes (missed clicks):",
              *(f"  {s:6} {n}" for s, n in rank_refreshes(gsc, modified_dates(), ledger)[:10]), sep="\n")
        print("Uncovered queries:", *(f"  {n:4} {q}" for n, q in uncovered(topics, gsc)[:15]), sep="\n")
        return 0
    if command == "report":
        print("Rolling 28-day totals by end date:")
        for day, row in sorted(load("history.json", {}).items())[-12:]:
            print(f'  {day}  {row["clicks"]:5} clicks  {row["impressions"]:7} impressions')
        print("Changes with a full window after them:")
        for r in results(ledger, gsc):
            print(f'  {r["date"]} {r["kind"]:7} {r["slug"]}: {r["before"]} -> {r["after"]}')
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())

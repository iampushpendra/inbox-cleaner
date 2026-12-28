"""Daily editorial run: publish new posts, rework one weak page, learn from search data.

Runs only in a dedicated clone (it hard-resets the tree between articles).
Claude writes and reviews with file and web tools only; this script alone
approves files, runs the gates, commits and pushes.
"""
import fcntl
import json
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import growth_loop as growth
import prose_check
import telegram_day
from content_gate import check_post, check_readiness, post_fingerprint

NEW_PER_DAY = 3
REFRESH_PER_DAY = 1
MAX_ATTEMPTS = 6  # per run, so a bad day cannot drain the Claude allowance
MIN_QUEUE = 30
MODEL = "sonnet"
TOOLS = "Read,Write,Edit,Glob,Grep,WebFetch,WebSearch"
DRAFTS = ROOT / "internal/blog-drafts"
TOPICS = ROOT / "scripts/blog-topics.json"
RECORDS = ROOT / "scripts/content-records.json"
PROPOSALS = DRAFTS / "topic-proposals.json"


def utc_today():
    """Date written into pages. Vercel builds in UTC and rejects later dates, and
    India is already on the next day from midnight to 05:30."""
    return datetime.now(timezone.utc).date()


class Stop(Exception):
    """Nothing more can be done in this run."""


class Skip(Exception):
    """This article failed; try the next one."""


def run_awake(cmd, text, cwd, limit):
    """subprocess.run with a wall-clock limit. The normal timeout stands still while
    the Mac sleeps, and a session cut off by sleep never answers."""
    proc = subprocess.Popen(cmd, cwd=cwd, text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    end = time.time() + limit
    while True:
        try:
            out, err = proc.communicate(text, timeout=20)
            return subprocess.CompletedProcess(cmd, proc.returncode, out, err)
        except subprocess.TimeoutExpired:
            text = None  # already handed over on the first call
            if time.time() > end:
                proc.kill()
                proc.communicate()
                raise


def log(message):
    print(f"=== {datetime.now():%Y-%m-%d %H:%M:%S} {message}", flush=True)


def notify(message):
    log(f"FAILED: {message}")
    text = json.dumps(message[:200])
    subprocess.run(["osascript", "-e", f'display notification {text} with title "Inbox Cleaner: daily blog"'],
                   capture_output=True)


def git(*args, check=True):
    for wait in (20, 60, 0) if args[0] in ("fetch", "push") else (0,):  # ride out short network drops
        done = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, timeout=300)
        if not done.returncode:
            break
        time.sleep(wait)
    if check and done.returncode:
        raise Stop(f"git {args[0]} failed: {done.stderr.strip()[-300:]}")
    return done.stdout


def clean():
    git("reset", "-q", "--hard", "origin/main")
    git("clean", "-fdq")


def claude(section, **values):
    prompt = (ROOT / "scripts/daily_publish_prompt.md").read_text()
    match = re.search(rf"^# {section}\n(.*?)(?=^# |\Z)", prompt, re.S | re.M)
    text = match.group(1)
    for key, value in values.items():
        text = text.replace("{" + key + "}", value if isinstance(value, str) else json.dumps(value, indent=1))
    try:
        done = run_awake(
            ["claude", "-p", "--model", MODEL, "--setting-sources", "project", "--strict-mcp-config",
             "--no-session-persistence", "--tools", TOOLS, "--allowedTools", TOOLS, "--output-format", "json"],
            text, ROOT, 600)  # normally ~2 min
    except subprocess.TimeoutExpired:
        raise Skip(f"{section}: Claude timed out")
    try:
        reply = json.loads(done.stdout)
    except ValueError:
        reply = dict(is_error=True, result=(done.stdout + done.stderr)[-400:])
    if reply.get("is_error") or done.returncode:
        # Usage limit, sign-in and network errors hit every article alike. A
        # later scheduled run the same day picks up where this one stopped.
        raise Stop(f'Claude unavailable: {str(reply.get("result"))[:250]}')
    log(f'{section}: {reply.get("num_turns")} turns, {reply.get("duration_ms", 0) // 1000}s')


def only_changed(allowed):
    changed = {line[3:].strip('"') for line in git("status", "--porcelain", "-uall").splitlines()}
    extra = changed - set(allowed)
    if extra:
        raise Skip(f"Claude touched files outside its article: {sorted(extra)[:5]}")


def published_list():
    rows = []
    for path in sorted((ROOT / "docs/blog").glob("*.html")):
        title = re.search(r"<title>(.*?)</title>", path.read_text(), re.S)
        if path.stem != "index" and title:
            rows.append(f"{path.stem}: {title.group(1).strip()}")
    return "\n".join(rows)


def stamp(path, new):
    """Dates come from the day of publication, never from the model."""
    html, today = path.read_text(), utc_today()
    fields = "Published|Modified" if new else "Modified"
    html = re.sub(rf'("date(?:{fields})":\s*)"[^"]*"', rf'\g<1>"{today}"', html)
    html = re.sub(r"Updated [A-Z][a-z]+ \d{4}", f"Updated {today:%B %Y}", html)
    path.write_text(html)


def approve(slug, topic, sidecar):
    evidence = json.loads(sidecar.read_text())
    records = json.loads(RECORDS.read_text())
    record = {k: v for k, v in evidence.items() if not k.startswith("verdict")}
    record.update(
        state="publish_ready", verified_on=str(utc_today()), verification_kind="source_review",
        intent_owner=topic["intent_owner"], assets=evidence.get("assets") or [],
        product_manifest_version=json.loads((ROOT / "manifest.json").read_text())["version"],
        reviewer=dict(identity=f"Claude ({MODEL}) separate source review session", kind="agent"),
        post_sha256=post_fingerprint(DRAFTS / f"{slug}.html"))
    records[slug] = record
    RECORDS.write_text(json.dumps(records, indent=2) + "\n")


def push(message, paths):
    git("add", "--", *paths)
    git("commit", "-q", "-m", message)
    git("fetch", "-q", "origin", "main")
    if subprocess.run(["git", "merge-base", "--is-ancestor", "origin/main", "HEAD"], cwd=ROOT).returncode:
        git("rebase", "-q", "origin/main")  # only our own unpushed commit moves
    git("push", "-q", "origin", "HEAD:main")
    git("fetch", "-q", "origin", "main")


def vercel_built():
    """GitHub's record of whether Vercel deployed the commit we just pushed."""
    done = subprocess.run(["gh", "api", "repos/{owner}/{repo}/commits/" + git("rev-parse", "HEAD").strip() + "/status",
                           "--jq", '.statuses[] | select(.context == "Vercel") | .state'],
                          cwd=ROOT, capture_output=True, text=True, timeout=30)
    return done.returncode == 0 and done.stdout.split()[:1] == ["success"]


def wait_live(slug, minutes=6):
    url = f"{growth.SITE}blog/{slug}.html"
    modified = growth.modified_dates(ROOT)[slug]
    for _ in range(minutes * 4):
        try:
            with urllib.request.urlopen(f"{url}?v={int(time.time())}", timeout=15) as reply:
                if re.search(rf'"dateModified":\s*"{modified}"', reply.read().decode()):
                    return True
        except urllib.error.HTTPError:
            pass  # the site answered: the page is just not there yet
        except OSError:
            # Some networks block vercel.app (an office firewall did on 28 December).
            if vercel_built():
                log("site unreachable from this network; Vercel reports the build succeeded")
                return True
        time.sleep(15)
    return False


def indexnow(slugs):
    """Tell Bing, Yandex, Naver and Seznam about changed pages. Best effort."""
    host = growth.SITE.split("/")[2]
    key = next(p.stem for p in (ROOT / "docs").glob("*.txt") if re.fullmatch(r"[0-9a-f]{32}", p.stem))
    body = dict(host=host, key=key, keyLocation=f"{growth.SITE}{key}.txt",
                urlList=[growth.SITE + path for path in slugs])
    # Engines share what they receive, so one acceptance is enough. Naver is the
    # fallback because the main endpoint can go on refusing a key it once failed to read.
    for endpoint in ("api.indexnow.org", "searchadvisor.naver.com"):
        request = urllib.request.Request(f"https://{endpoint}/indexnow", json.dumps(body).encode(),
                                         {"Content-Type": "application/json; charset=utf-8"})
        try:
            with urllib.request.urlopen(request, timeout=30) as reply:
                log(f"indexnow: {len(slugs)} URLs to {endpoint}, HTTP {reply.status}")
                return
        except OSError as error:
            log(f"indexnow {endpoint} failed: {error}")


def article(slug, kind, gsc, ledger):
    """Take one article from topic to live page. Returns False if review defers it."""
    clean()
    topics = json.loads(TOPICS.read_text())
    topic = next((t for t in topics if t["slug"] == slug), None)
    if not topic:
        raise Skip("no topic entry")
    draft, sidecar = DRAFTS / f"{slug}.html", DRAFTS / f"{slug}.evidence.json"
    files = [str(p.relative_to(ROOT)) for p in (draft, sidecar)]
    context = dict(slug=slug, topic=topic, today=str(utc_today()), published=published_list(),
                   queries=growth.queries_for(gsc, slug, topic["target_query"]),
                   page=gsc["pages"].get(slug, {}), results=growth.results(ledger, gsc)[-15:])
    if kind == "refresh":
        # The live page is the starting point, not whatever old draft is lying around.
        shutil.copyfile(ROOT / f"docs/blog/{slug}.html", draft)
        record = json.loads(RECORDS.read_text()).get(slug, {})
        sidecar.write_text(json.dumps(record, indent=2) + "\n")
        before = post_fingerprint(draft)
        claude("REFRESH", **context)
        only_changed(files)
        if post_fingerprint(draft) == before:
            raise Skip("refresh changed nothing")
    elif not (draft.exists() and sidecar.exists()):
        claude("DRAFT", **context)
        only_changed(files)
        if not (draft.exists() and sidecar.exists()):
            raise Skip("draft or evidence file missing")

    problems = []
    for _ in range(3):
        claude("REVIEW", **context, problems="\n".join(problems) or "none yet")
        only_changed(files)
        try:
            evidence = json.loads(sidecar.read_text())
        except ValueError as error:
            problems = [f"evidence file is not valid JSON: {error}"]
            continue
        if evidence.get("verdict") == "defer":
            if kind == "refresh":
                raise Skip(f'refresh rejected: {evidence.get("verdict_reason", "")}')
            clean()
            topics = json.loads(TOPICS.read_text())
            next(t for t in topics if t["slug"] == slug).update(
                status="deferred", deferred_reason=str(evidence.get("verdict_reason", ""))[:400])
            TOPICS.write_text(json.dumps(topics, indent=2) + "\n")
            push(f"chore(blog): defer {slug} after review", [str(TOPICS.relative_to(ROOT))])
            return False
        if evidence.get("verdict") != "publish":
            problems = ['evidence needs "verdict": "publish" or "defer"']
            continue
        stamp(draft, new=kind == "new")
        approve(slug, topic, sidecar)
        problems = check_post(draft) + check_readiness(draft) + prose_check.problems(draft.read_text())
        if not problems:
            break
        git("checkout", "-q", "--", str(RECORDS.relative_to(ROOT)))
    if problems:
        raise Skip("gate: " + "; ".join(problems)[:300])

    for command in (["python3", "scripts/publish_blog.py", slug],
                    ["node", "--test", "test/site.test.js"]):
        done = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=300)
        if done.returncode:
            raise Skip(f"{command[1]} failed: {(done.stdout + done.stderr)[-300:]}")
    verb = "refresh" if kind == "refresh" else "publish"
    push(f"content: {verb} {slug} after source review",
         ["docs", *files, str(TOPICS.relative_to(ROOT)), str(RECORDS.relative_to(ROOT))])
    ledger.append(dict(date=str(date.today()), slug=slug, kind=kind,
                       before=gsc["pages"].get(slug, dict(clicks=0, impressions=0, position=None))))
    growth.save("ledger.json", ledger)
    live = wait_live(slug)
    log(f"{verb}ed {slug} ({'live' if live else 'pushed, NOT yet seen live'})")
    if live:
        indexnow([f"blog/{slug}.html", "blog/"])
    else:
        # Every later push would sit behind the same broken build.
        raise Stop(f"{slug} is on GitHub but did not go live; check the Vercel build")
    return True


def add_topics(gsc):
    """Turn queries Google already tests us on into new briefs."""
    clean()
    topics = json.loads(TOPICS.read_text())
    claude("TOPICS", gaps=[f"{n} {q}" for n, q in growth.uncovered(topics, gsc)],
           existing="\n".join(f'{t["slug"]} [{t["status"]}, {t.get("cluster")}]' for t in topics),
           best=sorted(((p["impressions"], s) for s, p in gsc["pages"].items()), reverse=True)[:12])
    only_changed([str(PROPOSALS.relative_to(ROOT))])
    proposals = json.loads(PROPOSALS.read_text()) if PROPOSALS.exists() else []
    clean()
    known = {t["slug"] for t in topics}
    live = {p.stem for p in (ROOT / "docs/blog").glob("*.html")}
    clusters = {t.get("cluster"): t.get("hub_slug") for t in topics if t.get("hub_slug") in live}
    added = 0
    for p in proposals[:15]:
        slug, query, cluster = str(p.get("slug", "")), str(p.get("target_query", "")), p.get("cluster")
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug) or slug in known or cluster not in clusters \
                or not query or max(growth.similarity(query, t["target_query"]) for t in topics) >= .75:
            continue
        topics.append(dict(slug=slug, target_query=query, eyebrow="Gmail Tips", status="pending", cluster=cluster,
                           priority=1, evidence_basis="observed_query", intent_owner=slug, hub_slug=clusters[cluster],
                           answer_angle=str(p.get("answer_angle", ""))[:500],
                           required_review="Compare current top results; record one specific information gain and verify current official sources.",
                           related_published_slugs=[s for s in p.get("related_published_slugs", []) if s in live]))
        known.add(slug)
        added += 1
    if added:
        TOPICS.write_text(json.dumps(topics, indent=2) + "\n")
        push(f"chore(blog): add {added} topics from search demand", [str(TOPICS.relative_to(ROOT))])
    log(f"topics: {added} added from {len(proposals)} proposals")


def run():
    growth.STATE.mkdir(parents=True, exist_ok=True)
    lock = open(growth.STATE / "publish.lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        log("another run is active")
        return 0
    if not (ROOT / ".git/publisher-clone").exists():
        raise Stop("not the dedicated publisher clone; refusing to reset this checkout")
    try:
        prose_check.problems("Ready.")
    except RuntimeError as error:  # find out before spending Claude usage
        raise Stop(str(error))
    try:
        growth.sync()
    except Exception as error:  # stale search data is better than no post
        log(f"search data not refreshed: {error}")
    gsc = growth.load("gsc.json", dict(pages={}, queries=[]))
    ledger = growth.load("ledger.json", [])
    failures = growth.load("failures.json", {})
    today = str(date.today())
    done = lambda kind: sum(e["date"] == today and e["kind"] == kind for e in ledger)
    if done("new") >= NEW_PER_DAY:
        log("today's posts are already published")
        return 0

    def attempt(slug, kind):
        try:
            return article(slug, kind, gsc, ledger)
        except Skip as error:
            if "timed out" not in str(error):  # sleep or network, not the article
                failures[slug] = failures.get(slug, 0) + 1
            growth.save("failures.json", failures)
            log(f"skipped {slug}: {error}")

    tried = set()
    for _ in range(MAX_ATTEMPTS):
        if done("new") >= NEW_PER_DAY:
            break
        topics = json.loads(TOPICS.read_text())
        drafts = {p.stem for p in DRAFTS.glob("*.html")}
        queue = [s for _, s in growth.rank_topics(topics, gsc, drafts) if s not in tried and failures.get(s, 0) < 3]
        if not queue:
            break
        tried.add(queue[0])
        attempt(queue[0], "new")

    if done("refresh") < REFRESH_PER_DAY:
        weak = [s for _, s in growth.rank_refreshes(gsc, growth.modified_dates(ROOT), ledger) if failures.get(s, 0) < 3]
        if weak:
            attempt(weak[0], "refresh")

    pending = sum(t["status"] == "pending" for t in json.loads(TOPICS.read_text()))
    marks = growth.load("marks.json", {})
    if pending < MIN_QUEUE or (date.today() - date.fromisoformat(marks.get("topics", "2000-01-01"))).days >= 7:
        try:
            add_topics(gsc)
            growth.save("marks.json", dict(marks, topics=today))
        except (Skip, ValueError, TypeError, AttributeError) as error:
            log(f"topics skipped: {error}")
    clean()
    log(f'finished: {done("new")}/{NEW_PER_DAY} new, {done("refresh")} refreshed today, {pending} topics queued')
    if done("new") < NEW_PER_DAY:
        notify(f'only {done("new")} of {NEW_PER_DAY} posts published so far today')
    return 0


def tell(day):
    """Message the owner once the day's new posts are all live."""
    if not (ROOT / ".git/publisher-clone").exists():
        return
    urls = lambda kind: [f'{growth.SITE}blog/{e["slug"]}.html' for e in growth.load("ledger.json", [])
                         if e["date"] == day and e["kind"] == kind]
    telegram_day.report(growth.STATE, log, "Inbox Cleaner", day, urls("new"), NEW_PER_DAY, urls("refresh"),
                        sum(t["status"] == "pending" for t in json.loads(TOPICS.read_text())))


if __name__ == "__main__":
    started = str(date.today())
    try:
        raise SystemExit(run())
    except Stop as stop:
        notify(str(stop))
        raise SystemExit(1)
    finally:
        tell(started)

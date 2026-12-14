#!/usr/bin/env python3
"""EPICS Tech-talk daily digest fetcher -- $0, stdlib only.

Pipeline: RSS (full text) -> dedupe by guid/Message-ID -> strip quotes and
signatures -> merge into the accumulated message store -> group ALL stored
messages into threads -> classify + tag -> optional AI summary -> write
state + latest.json.

What gets committed (decided 2026-12-14, replacing the old daily snapshot):
  * data/messages/YYYY-MM.json -- every message ever seen, by month. State.
  * data/ai/YYYY-MM.json       -- AI summaries by thread month. State.
  * data/deploy/               -- index + per-month JSON the site reads,
                                  generated at deploy time,
    gitignored, never committed. There is no digest-YYYY-MM-DD.json any
    more: it duplicated the RSS window and the site never read it.
  State files are written deterministically (sorted keys), so a run with
  no new messages and no new AI summaries changes nothing on disk, and
  the workflow then skips both the commit and the Pages deploy.

Sources (verified 2026-12-10 against https://epics.anl.gov/tech-talk/):
  Full-text RSS: https://epics.anl.gov/tech-talk/rss.php
  Headers-only RSS: https://epics.anl.gov/tech-talk/rss.xml
  Archive: https://epics.anl.gov/tech-talk/2026/ (MHonArc, indexed by date/thread)

AI option (SandBase free DeepSeek, added 2026-12-13):
  EPICS_DIGEST_AI=sandbase SANDBASE_API_KEY=... python3 scripts/fetch_digest.py

  * Model is hard-coded to deepseek/deepseek-v4.1-flash:free ($0/$0 per 1M
    tokens on SandBase's catalog). A model ID that does not end in ":free"
    is refused unless EPICS_DIGEST_ALLOW_PAID=1, so a typo cannot silently
    start billing a paid model. Still set a small NONZERO spending limit
    (e.g. $1) on the SandBase key itself as a second guard: a $0 limit
    blocks even the free model with 402 "API key spending limit
    exceeded" (verified live 2026-12-14, first site run).
  * One API call per thread, returning every language at once
    (en/zh tier 0, ja/ko/fr/de tier 1). Tier 2 stays on-demand / English
    fallback in the site, exactly as before.
  * Results are cached in data/ai-cache.json keyed by the thread's message
    IDs, so an unchanged thread is never paid for -- or counted -- twice.
  * SandBase Bronze (default) free-model limits, checked 2026-12-13 in
    https://www.sandbase.ai/docs/guides/rate-limiting :
    20 requests/minute and 200 requests/day, resetting 00:00 UTC, shared
    by every key in the organization. This script stays far below that:
    sequential calls with a delay, and a per-run budget
    (EPICS_DIGEST_AI_MAX_CALLS_PER_RUN, default 20).
  * Any AI failure -- no key, 401/402, a daily-limit 429, a network error,
    or invalid JSON back -- falls back to the no-AI summary for that thread
    and never fails the whole digest. A daily-limit 429 is not retried:
    SandBase says it lasts until 00:00 UTC.
  * The key is read only from the environment (GitHub Actions Secrets in
    CI), is never logged, and is never written to any output file.

Caveats, kept honest in the output:
  * The RSS feed only holds the most recent ~20 messages, so this script must
    run daily and merge into data/messages.json -- it cannot backfill
    history that has already rolled out of the feed. The site is built
    from the accumulated store, not just the current RSS window, so
    history survives as long as the daily run keeps up.
  * RSS items carry no In-Reply-To header, so thread grouping is heuristic
    (normalised subject + time proximity + quoted-text matching). Every thread
    links back to the original archive page so a wrong grouping is checkable.
  * No-AI mode never invents a conclusion: the "summary" is the first
    1-2 sentences of genuinely new content, plus the classification.
    AI mode summarises only the de-quoted text it is given and must say
    "not stated" rather than invent an outcome; every thread still links
    back to the original.

Usage:
  python3 scripts/fetch_digest.py [--out data] [--date YYYY-MM-DD]
  EPICS_DIGEST_AI=sandbase SANDBASE_API_KEY=... python3 scripts/fetch_digest.py
  python3 scripts/fetch_digest.py --test   # offline tests, no network, no key
"""

import hashlib
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from email.utils import format_datetime, parsedate_to_datetime
from pathlib import Path
from xml.etree import ElementTree as ET

FULL_TEXT_RSS = "https://epics.anl.gov/tech-talk/rss.php"
# Public site URL, used for deep links in the outbound RSS feed.
# Forks override with EPICS_DIGEST_SITE_URL.
DEFAULT_SITE_URL = "https://ra9fael.github.io/epics-tech-talk-digest/"
HEADERS_RSS = "https://epics.anl.gov/tech-talk/rss.xml"

SANDBASE_BASE_URL = "https://api.sandbase.ai/v1"
SANDBASE_FREE_MODEL = "deepseek/deepseek-v4.1-flash:free"
AI_LANGUAGES = ["en", "zh", "ja", "ko", "fr", "de", "ru"]  # tier 0 + tier 1
AI_CATEGORIES = {"Release", "Question", "Announcement", "Survey", "Discussion"}
AI_STATUSES = {"open", "answered", "announced", "action_required", "unknown"}


class AiError(Exception):
    """An AI call failed in a way the caller should fall back from."""

    def __init__(self, message, status=None, body=""):
        super().__init__(message)
        self.status = status
        self.body = body or ""


# --- classification -------------------------------------------------------

CATEGORY_RULES = [
    ("Release", re.compile(r"\b(released|release|version|v?\d+\.\d+(\.\d+)?)\b", re.I)),
    ("Survey", re.compile(r"\b(survey|questionnaire|feedback request)\b", re.I)),
    ("Announcement", re.compile(r"\b(meeting|workshop|conference|announce|call for)\b", re.I)),
    ("Question", re.compile(r"\b(how|why|what|help|question|problem|error|fail|missing|can anyone)\b", re.I)),
]

TAG_RULES = {
    "AreaDetector": re.compile(r"areadetector|quadEM|AD[A-Z]", re.I),
    "IOC": re.compile(r"\bIOC\b", re.I),
    "PVA/CA": re.compile(r"\b(PVA|Channel Access|CA Gateway|pvAccess)\b", re.I),
    "Phoebus": re.compile(r"phoebus|CSS", re.I),
    "Motor": re.compile(r"motor|monochromator|aerotech", re.I),
    "CALC": re.compile(r"\bCALC\b|calcout", re.I),
    "AI/ML": re.compile(r"\bAI/ML\b|machine learning", re.I),
    "Security": re.compile(r"secur", re.I),
}


def classify(subject: str, body: str) -> str:
    text = f"{subject} {body[:500]}"
    for label, pattern in CATEGORY_RULES:
        if pattern.search(text):
            return label
    return "Discussion"


def tag(subject: str, body: str) -> list:
    text = f"{subject} {body[:2000]}"
    return sorted({name for name, pat in TAG_RULES.items() if pat.search(text)})


# --- text cleaning ----------------------------------------------------------

QUOTE_RE = re.compile(r"^(>.*|On .* wrote:|From:.*|Sent:.*|Subject:.*)$", re.M)
SIGNATURE_RE = re.compile(r"\n--+\s*\n.*$", re.S)
WS_RE = re.compile(r"\s+")


def strip_mhonarc_html(body: str) -> str:
    """RSS description is a whole MHonArc HTML fragment, not plain text
    (learned 2026-12-14: fallback summaries showed raw <!-- MHonArc -->
    comments and header tables on the live site). Extract the message
    body between MHonArc's markers, then reduce HTML to text."""
    m = re.search(
        r"<!--X-Body-of-Message-->(.*?)<!--X-Body-of-Message-End-->",
        body, flags=re.S)
    if m:
        body = m.group(1)
    body = re.sub(r"<!--.*?-->", "", body, flags=re.S)
    body = re.sub(r"<(script|style)\b.*?</\1>", "", body, flags=re.S | re.I)
    body = re.sub(r"<br\s*/?>", "\n", body, flags=re.I)
    body = re.sub(r"</(p|li|tr|div|h[1-6])>", "\n", body, flags=re.I)
    body = re.sub(r"<li\b[^>]*>", "- ", body, flags=re.I)
    body = re.sub(r"<[^>]+>", "", body)
    # Entities can be double-escaped in MHonArc output (&amp;#45;).
    return html.unescape(html.unescape(body))


def new_content(body: str) -> str:
    """Keep only what the author newly wrote: drop quoted lines, headers of
    forwarded copies, and signatures."""
    body = strip_mhonarc_html(body)
    body = re.sub(r"_{20,}.*$", "", body, flags=re.S)  # Outlook divider
    lines = [ln for ln in body.splitlines() if not ln.lstrip().startswith(">")]
    text = "\n".join(lines)
    text = SIGNATURE_RE.sub("", text)
    text = WS_RE.sub(" ", text).strip()
    return text


def first_sentences(text: str, n: int = 2) -> str:
    parts = re.split(r"(?<=[.!?])\s+", text)
    parts = [p.strip() for p in parts if len(p.strip()) > 20]
    return " ".join(parts[:n])


# --- threading --------------------------------------------------------------

def normalise_subject(subject: str) -> str:
    s = subject.strip()
    # Loop: "Re: [Ext]Re: ..." needs several passes to reach the bare subject.
    for _ in range(5):
        new = re.sub(r"^(re|fwd|fw|回复|答复)\s*:\s*", "", s, flags=re.I)
        new = re.sub(r"^\[[^\]]*\]\s*", "", new)
        if new == s:
            break
        s = new
    s = re.sub(r"\s+", " ", s).strip()
    return s.lower()


def thread_key(subject: str) -> str:
    return normalise_subject(subject)


def display_subject(subject: str) -> str:
    """Subject for display: strip Re:/[tag] prefixes, keep original case."""
    s = subject.strip()
    for _ in range(5):
        new = re.sub(r"^(re|fwd|fw|回复|答复)\s*:\s*", "", s, flags=re.I)
        new = re.sub(r"^\[[^\]]*\]\s*", "", new)
        if new == s:
            break
        s = new
    return re.sub(r"\s+", " ", s).strip() or subject.strip()


def parse_date(value: str) -> datetime:
    """RFC 822 date from RSS -> aware datetime; epoch on anything odd, so
    sorting never crashes on a malformed header."""
    try:
        dt = parsedate_to_datetime(value)
    except Exception:
        return datetime.fromtimestamp(0, timezone.utc)
    if dt is None:
        return datetime.fromtimestamp(0, timezone.utc)
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


# --- RSS --------------------------------------------------------------------

def fetch_raw(url: str) -> bytes:
    # ANL's WAF 403s most non-browser User-Agents (verified 2026-12-14:
    # the bare "epics-tech-talk-digest/1.0", a full Chrome UA, a feed-reader
    # UA and urllib's default all got 403 from both this VM and a GitHub
    # Actions runner, which is what killed the first workflow run). The
    # "Mozilla/5.0 (compatible; ...)" form passes and still identifies
    # this digest and its repo honestly. Do not "simplify" it back.
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (compatible; epics-tech-talk-digest/1.0; "
                      "+https://github.com/ra9fael/epics-tech-talk-digest)",
        "Accept": "application/rss+xml, application/xml;q=0.9, */*;q=0.8",
    })
    # ANL also flakes with transient 5xx (525 seen 2026-12-14); retry a
    # few times before failing the daily run. 403 is not retried: that is
    # the WAF, and hammering it will not change the answer.
    raw = None
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                raw = resp.read()
            break
        except urllib.error.HTTPError as exc:
            if exc.code < 500 and exc.code != 429:
                raise
            if attempt == 3:
                raise
            time.sleep(5 * (attempt + 1))
        except urllib.error.URLError:
            if attempt == 3:
                raise
            time.sleep(5 * (attempt + 1))
    return raw


def fetch_items(url: str = FULL_TEXT_RSS) -> list:
    root = ET.fromstring(fetch_raw(url))
    items = []
    for it in root.iter("item"):
        def txt(tag):
            el = it.find(tag)
            return (el.text or "").strip() if el is not None else ""
        guid = txt("guid") or txt("link")
        items.append({
            "id": guid,
            "title": txt("title"),
            "author": txt("author") or txt("{http://purl.org/dc/elements/1.1/}creator"),
            "date": txt("pubDate"),
            "link": txt("link"),
            "body": txt("description"),
        })
    return items


def items_to_messages(items: list) -> list:
    """RSS items -> stored message dicts, deduped by id within the feed."""
    seen, messages = set(), []
    for it in items:
        if it["id"] in seen:
            continue
        seen.add(it["id"])
        clean = new_content(it["body"])
        messages.append({
            "id": it["id"],
            "title": it["title"],
            "author": it["author"],
            "date": it["date"],
            "link": it["link"],
            "category": classify(it["title"], clean),
            "tags": tag(it["title"], clean),
            "new_content": clean[:2000],
            "summary_no_ai": first_sentences(clean),
        })
    return messages


def repair_stored_messages(known: dict, fetcher=None) -> int:
    """Re-clean stored messages whose text still contains MHonArc HTML.

    Messages still in the RSS window self-heal on merge; one that has
    already rolled out (CALC Out, 2026-12-14) can only be repaired from
    its archive page. One-time per message: once clean, never refetched.
    """
    fetcher = fetcher or (lambda url: fetch_raw(url).decode("utf-8", "replace"))
    repaired = 0
    for m in known.values():
        if "MHonArc" not in m.get("new_content", ""):
            continue
        try:
            clean = new_content(fetcher(m["link"]))
        except Exception as exc:
            print(f"repair skipped for {m.get('title', '?')!r}: {exc}",
                  file=sys.stderr)
            continue
        if clean and "MHonArc" not in clean:
            m["new_content"] = clean[:2000]
            m["summary_no_ai"] = first_sentences(clean)
            repaired += 1
    return repaired


def build_digest(messages: list, date_str: str) -> dict:
    """Group stored messages into threads for the site.

    Messages inside a thread run oldest -> newest (the before/after chain);
    threads run newest activity first, so the daily reader sees fresh
    topics at the top and history below.
    """
    threads: dict = {}
    for m in messages:
        key = thread_key(m["title"])
        threads.setdefault(key, {"thread": "", "messages": []})
        threads[key]["messages"].append(m)
    for t in threads.values():
        t["messages"].sort(key=lambda m: parse_date(m["date"]))
        t["thread"] = display_subject(t["messages"][0]["title"])
    ordered = sorted(
        threads.values(),
        key=lambda t: parse_date(t["messages"][-1]["date"]),
        reverse=True,
    )
    return {
        "date": date_str,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source": FULL_TEXT_RSS,
        "message_count": len(messages),
        "thread_count": len(ordered),
        "threads": ordered,
    }


# --- SandBase free AI (optional) ---------------------------------------------
#
# Design rules, in order of importance:
#   1. Never bill by accident: :free model only, unless explicitly allowed.
#   2. Never break the digest: every failure falls back to summary_no_ai.
#   3. Never waste quota: one call per thread, cache by message IDs,
#      sequential calls, per-run budget well under 200/day.

def ai_enabled(env=None) -> bool:
    env = os.environ if env is None else env
    return str(env.get("EPICS_DIGEST_AI", "")).strip().lower() in {
        "sandbase", "1", "true", "yes",
    }


def resolve_ai_model(env=None) -> str:
    env = os.environ if env is None else env
    model = str(env.get("SANDBASE_MODEL") or SANDBASE_FREE_MODEL).strip()
    allow_paid = str(env.get("EPICS_DIGEST_ALLOW_PAID", "")).strip().lower() in {
        "1", "true", "yes",
    }
    if not model.endswith(":free") and not allow_paid:
        raise AiError(
            f"refusing non-free model {model!r}: set a :free model, or "
            "EPICS_DIGEST_ALLOW_PAID=1 if you really mean to pay"
        )
    return model


def thread_cache_key(thread: dict) -> str:
    """Cache identity = the exact set of messages in the thread. A new reply
    changes the key, so the thread is re-summarised; an unchanged thread
    hits the cache and costs no API call."""
    ids = sorted(m.get("id", "") for m in thread.get("messages", []))
    material = "v4\n" + "\n".join(ids) + "\n" + normalise_subject(thread.get("thread", ""))
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


def build_ai_prompt(thread: dict) -> list:
    lines = []
    for i, m in enumerate(thread.get("messages", []), 1):
        lines.append(
            f"[{i}] {m.get('date', '')} | {m.get('author', '')} | "
            f"{m.get('title', '')}\n{m.get('new_content', '')[:2000]}"
        )
    user = (
        "Summarise this EPICS Tech-talk email thread for a public daily digest.\n"
        "Use only the text below. If an outcome or conclusion is not stated, "
        "say so instead of inventing one. Keep EPICS terms untranslated "
        "(IOC, PVA, CA, AreaDetector, Phoebus, dset, drvet, record names, "
        "version numbers).\n\n"
        + "\n\n".join(lines)
        + "\n\nReply with JSON only, no markdown fences, in exactly this shape. "
        "Every language field must actually be written in that language "
        "(zh = Simplified Chinese), not copied English:\n"
        '{"title": {"en": "thread title, original wording", "zh": "translated title", '
        '"ja": "...", "ko": "...", "fr": "...", "de": "...", "ru": "..."}, '
        '"summary": {"en": "2-3 sentences", "zh": "2-3 sentences in Simplified Chinese", '
        '"ja": "...", "ko": "...", "fr": "...", "de": "...", "ru": "..."}, '
        '"messages": [{"i": 1, "summary": {"en": "one sentence: what this '
        'message adds", "zh": "...", "ja": "...", "ko": "...", "fr": "...", '
        '"de": "...", "ru": "..."}}], '
        '"category": "Release|Question|Announcement|Survey|Discussion", '
        '"tags": ["short", "tags"], '
        '"status": "open|answered|announced|action_required|unknown", '
        '"outcome": {"en": "one sentence, or not stated", "zh": "...", '
        '"ja": "...", "ko": "...", "fr": "...", "de": "...", "ru": "..."}}'
        "\nThe messages array must have exactly one entry per numbered "
        "message above, in order, with matching i values."
    )
    return [
        {"role": "system", "content": "You write accurate, concise digest "
         "summaries and reply with valid JSON only."},
        {"role": "user", "content": user},
    ]


def parse_ai_response(text: str) -> dict:
    """Parse and validate the model's JSON. Raises AiError on anything
    malformed, so the caller falls back instead of publishing junk."""
    if not text or not text.strip():
        raise AiError("empty AI response")
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        obj = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise AiError(f"AI response is not valid JSON: {exc}") from exc
    if not isinstance(obj, dict):
        raise AiError("AI response JSON is not an object")
    summary = obj.get("summary")
    if not isinstance(summary, dict):
        raise AiError("AI response has no summary object")
    clean_summary = {}
    for lang in AI_LANGUAGES:
        value = summary.get(lang)
        if not isinstance(value, str) or not value.strip():
            raise AiError(f"AI summary missing language: {lang}")
        clean_summary[lang] = value.strip()[:2000]
    category = obj.get("category")
    if category not in AI_CATEGORIES:
        category = "Discussion"
    status = obj.get("status")
    if status not in AI_STATUSES:
        status = "unknown"
    tags = obj.get("tags")
    clean_tags = []
    if isinstance(tags, list):
        clean_tags = [str(t).strip()[:40] for t in tags if str(t).strip()][:8]
    # Outcome is per-language like the summary; accept the old plain
    # string shape too so older cache entries / model slips still parse.
    raw_outcome = obj.get("outcome")
    if isinstance(raw_outcome, dict):
        outcome = {}
        for lang in AI_LANGUAGES:
            value = raw_outcome.get(lang)
            outcome[lang] = value.strip()[:500] if isinstance(value, str) and value.strip() else "not stated"
    elif isinstance(raw_outcome, str) and raw_outcome.strip():
        outcome = {lang: raw_outcome.strip()[:500] for lang in AI_LANGUAGES}
    else:
        outcome = {lang: "not stated" for lang in AI_LANGUAGES}
    def lang_dict(raw, limit):
        if not isinstance(raw, dict):
            return {}
        out = {}
        for lang in AI_LANGUAGES:
            value = raw.get(lang)
            if isinstance(value, str) and value.strip():
                out[lang] = value.strip()[:limit]
        return out

    title = lang_dict(obj.get("title"), 300)
    message_summaries = []
    raw_messages = obj.get("messages")
    if isinstance(raw_messages, list):
        for entry in raw_messages:
            if isinstance(entry, dict):
                message_summaries.append({
                    "i": entry.get("i"),
                    "summary": lang_dict(entry.get("summary"), 600),
                })
    return {
        "title": title,
        "summary": clean_summary,
        "message_summaries": message_summaries,
        # Tier 1 summaries are machine translation; label them as such.
        "summary_mt_languages": ["ja", "ko", "fr", "de", "ru"],
        "category": category,
        "tags": clean_tags,
        "status": status,
        "outcome": outcome,
    }


def is_daily_limit_error(status, body: str) -> bool:
    return status == 429 and "daily" in (body or "").lower()


def _default_transport(url, headers, data, timeout):
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", "replace")


def call_sandbase(thread, api_key, model=SANDBASE_FREE_MODEL,
                  transport=None, sleep=time.sleep, max_retries=3,
                  timeout=120) -> dict:
    """One thread -> one API call -> validated AI dict. Raises AiError."""
    if not api_key:
        raise AiError("SANDBASE_API_KEY is not set")
    transport = transport or _default_transport
    payload = json.dumps({
        "model": model,
        "messages": build_ai_prompt(thread),
        "temperature": 0.2,
    }).encode("utf-8")
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    url = f"{SANDBASE_BASE_URL}/chat/completions"
    last_error = None
    for attempt in range(max_retries):
        try:
            status, body = transport(url, headers, payload, timeout)
        except Exception as exc:  # network error etc.: retry, then fall back
            last_error = AiError(f"network error calling SandBase: {exc}")
            if attempt + 1 < max_retries:
                sleep(min(2 ** attempt, 30))
                continue
            raise last_error from exc
        if status == 200:
            try:
                envelope = json.loads(body)
                content = envelope["choices"][0]["message"]["content"]
            except Exception as exc:
                raise AiError("unexpected SandBase response shape") from exc
            return parse_ai_response(content)
        # Non-200: decide retry vs. give up. The body never contains our key.
        error = AiError(f"SandBase returned HTTP {status}", status=status, body=body[:500])
        if is_daily_limit_error(status, body):
            raise error  # lasts until 00:00 UTC; retrying sooner cannot help
        if status in (401, 402, 400, 403, 404):
            raise error  # key / balance / request problem: retrying cannot help
        last_error = error
        if attempt + 1 < max_retries:
            sleep(min(2 ** attempt, 30))
    raise last_error or AiError("SandBase call failed")


def prune_and_write_ai_cache(digest, out_dir, cache) -> None:
    """Keep only entries for current threads at the current cache
    version, sharded by the thread's first-message month. Orphans from
    older cache versions / vanished threads are dropped every run, so
    the cache cannot grow without bound."""
    grouped = {}
    for thread in digest.get("threads", []):
        key = thread_cache_key(thread)
        if key in cache:
            msgs = thread.get("messages", [])
            month = month_of(msgs[0].get("date", "")) if msgs else "unknown"
            grouped.setdefault(month, {})[key] = cache[key]
    write_sharded(Path(out_dir), "ai", "ai-cache.json", grouped)


def enrich_digest_with_ai(digest, out_dir, env=None, transport=None,
                          sleep=time.sleep) -> dict:
    """Attach thread["ai"] where possible; fall back per-thread otherwise.

    Returns stats. Mutates digest in place. Never raises for AI problems.
    """
    env = os.environ if env is None else env
    stats = {"enabled": False, "calls": 0, "cached": 0, "fallback": 0}
    if not ai_enabled(env):
        return stats
    stats["enabled"] = True
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    cache = load_sharded(out_dir, "ai", "ai-cache.json")
    api_key = str(env.get("SANDBASE_API_KEY") or "").strip()
    if not api_key:
        for thread in digest.get("threads", []):
            key = thread_cache_key(thread)
            if key in cache:
                thread["ai"] = cache[key]
                thread["ai_status"] = "cached"
                stats["cached"] += 1
            else:
                thread["ai_status"] = "fallback_no_key"
                stats["fallback"] += 1
        print("AI enabled but SANDBASE_API_KEY is not set; "
              "using cached/no-AI summaries", file=sys.stderr)
        prune_and_write_ai_cache(digest, out_dir, cache)
        return stats
    try:
        model = resolve_ai_model(env)
    except AiError as exc:
        for thread in digest.get("threads", []):
            thread["ai_status"] = "fallback_model_refused"
            stats["fallback"] += 1
        print(f"AI disabled: {exc}", file=sys.stderr)
        return stats
    try:
        max_calls = int(env.get("EPICS_DIGEST_AI_MAX_CALLS_PER_RUN") or 20)
    except ValueError:
        max_calls = 20
    max_calls = max(0, min(max_calls, 200))  # never plan past the daily cap
    try:
        delay = float(env.get("EPICS_DIGEST_AI_DELAY_SECONDS") or 3.2)
    except ValueError:
        delay = 3.2
    cache = load_sharded(out_dir, "ai", "ai-cache.json")
    daily_limit_hit = False
    for thread in digest.get("threads", []):
        key = thread_cache_key(thread)
        if key in cache:
            thread["ai"] = cache[key]
            thread["ai_status"] = "cached"
            stats["cached"] += 1
            continue
        if daily_limit_hit:
            thread["ai_status"] = "fallback_daily_limit"
            stats["fallback"] += 1
            continue
        if stats["calls"] >= max_calls:
            thread["ai_status"] = "fallback_budget"
            stats["fallback"] += 1
            continue
        if stats["calls"] > 0 and delay > 0:
            sleep(delay)  # stay under 20 free-model requests/minute
        stats["calls"] += 1
        try:
            result = call_sandbase(thread, api_key, model=model,
                                   transport=transport, sleep=sleep)
        except AiError as exc:
            thread["ai_status"] = "fallback_error"
            stats["fallback"] += 1
            # Include the provider's error body (never contains our key):
            # a bare "HTTP 402" does not say whether it is balance or a
            # key spending limit, and that distinction decides the fix.
            detail = f" -- {exc.body[:300]}" if exc.body else ""
            print(f"AI fallback for {thread.get('thread', '?')!r}: {exc}{detail}",
                  file=sys.stderr)
            if is_daily_limit_error(exc.status, exc.body):
                daily_limit_hit = True
            continue
        # Key per-message summaries by message id so the site can match
        # them regardless of order; drop the list form from the cache.
        by_id = {}
        msgs = thread.get("messages", [])
        for entry in result.pop("message_summaries", []):
            idx = entry.get("i")
            if isinstance(idx, int) and 1 <= idx <= len(msgs) and entry.get("summary"):
                by_id[msgs[idx - 1]["id"]] = entry["summary"]
        result = {**result, "message_summaries": by_id, "model": model,
                  "generated_at": datetime.now(timezone.utc).isoformat()}
        cache[key] = result
        thread["ai"] = result
        thread["ai_status"] = "ok"
    try:
        prune_and_write_ai_cache(digest, out_dir, cache)
    except Exception as exc:
        print(f"could not write AI cache: {exc}", file=sys.stderr)
    digest["ai"] = {"provider": "sandbase", "model": model, **stats}
    return stats


def write_json_deterministic(path: Path, obj) -> bool:
    """Write sorted, stable JSON. Returns True only if bytes changed, so
    callers (and git) can tell a real update from a no-op daily run."""
    payload = json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    if path.exists() and path.read_text(encoding="utf-8") == payload:
        return False
    path.write_text(payload, encoding="utf-8")
    return True

def month_of(date_str: str) -> str:
    """YYYY-MM bucket for a stored message date; 'unknown' if unparsable."""
    try:
        return parse_date(date_str).strftime("%Y-%m")
    except Exception:
        return "unknown"


def load_sharded(out_dir: Path, subdir: str, legacy_name: str) -> dict:
    """Load state from data/<subdir>/YYYY-MM.json shards, falling back to
    the legacy single file (pre-sharding layout) when present."""
    merged = {}
    shard_dir = out_dir / subdir
    if shard_dir.is_dir():
        for shard in sorted(shard_dir.glob("*.json")):
            try:
                data = json.loads(shard.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    merged.update(data)
            except Exception:
                continue
    legacy = out_dir / legacy_name
    if legacy.exists():
        try:
            data = json.loads(legacy.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                for k, v in data.items():
                    merged.setdefault(k, v)
        except Exception:
            pass
    return merged


def write_sharded(out_dir: Path, subdir: str, legacy_name: str,
                  grouped: dict) -> bool:
    """Write {month: {key: value}} as data/<subdir>/YYYY-MM.json shards.

    Only shards whose bytes changed are rewritten, stale shards are
    removed, and the legacy single file is deleted once shards exist --
    so bot commits touch only the month that actually changed.
    """
    shard_dir = out_dir / subdir
    shard_dir.mkdir(parents=True, exist_ok=True)
    changed = False
    wanted = set()
    for month, entries in sorted(grouped.items()):
        if not entries:
            continue
        wanted.add(f"{month}.json")
        if write_json_deterministic(shard_dir / f"{month}.json", entries):
            changed = True
    for shard in shard_dir.glob("*.json"):
        if shard.name not in wanted:
            shard.unlink()
            changed = True
    legacy = out_dir / legacy_name
    if legacy.exists():
        legacy.unlink()
        changed = True
    return changed



def message_slug(message: dict) -> str:
    """Archive message number (msg01124) -- mirrors site/src/lib/deeplink.ts."""
    base = (message.get("link") or "").rstrip("/").split("/")[-1]
    slug = re.sub(r"\.(php|html?)$", "", base, flags=re.I)
    return slug or message.get("id", "")


def build_feed_xml(digest: dict, site_url: str = DEFAULT_SITE_URL,
                   limit: int = 50) -> str:
    """Outbound RSS 2.0 feed of the latest threads, so readers can
    subscribe to the digest itself. Each item deep-links to the thread
    card (#thread/msgNNNNN); the guid includes the last message slug, so
    a thread with a new reply reappears as an updated item."""
    site_url = site_url.rstrip("/") + "/"
    esc = lambda text: html.escape(str(text or ""), quote=True)
    items = []
    for thread in digest.get("threads", [])[:limit]:
        msgs = thread.get("messages", [])
        if not msgs:
            continue
        ai = thread.get("ai") or {}
        title = (ai.get("title") or {}).get("en") or thread.get("thread", "")
        summary = ((ai.get("summary") or {}).get("en")
                   or msgs[-1].get("summary_no_ai", ""))
        outcome = ai.get("outcome")
        if isinstance(outcome, dict):
            outcome = outcome.get("en", "")
        desc = summary
        if outcome and outcome != "not stated":
            desc += f"\nOutcome: {outcome}"
        desc += f"\nOriginal: {msgs[-1].get('link', '')}"
        slug = message_slug(msgs[0])
        try:
            pub = format_datetime(parse_date(msgs[-1].get("date", "")))
        except Exception:
            pub = ""
        cats = "".join(f"<category>{esc(c)}</category>"
                       for c in dict.fromkeys(
                           [ai.get("category") or msgs[0].get("category", "")]
                           + [t for m in msgs for t in m.get("tags", [])])
                       if c)
        items.append(
            "<item>"
            f"<title>{esc(title)}</title>"
            f"<link>{esc(site_url + '#thread/' + slug)}</link>"
            f'<guid isPermaLink="false">{esc(slug + ":" + message_slug(msgs[-1]))}</guid>'
            + (f"<pubDate>{esc(pub)}</pubDate>" if pub else "")
            + cats
            + f"<description>{esc(desc)}</description>"
            "</item>")
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0"><channel>'
        "<title>EPICS Tech-talk Daily Digest</title>"
        f"<link>{esc(site_url)}</link>"
        "<description>Daily digest of the EPICS Tech-talk mailing list: "
        "thread chains with AI summaries in 7 languages. Summaries are "
        "AI-generated; original messages are authoritative.</description>"
        "<language>en</language>"
        + "".join(items)
        + "</channel></rss>\n")


def run_pipeline(items: list, out_dir, date_str: str, env=None,
                 transport=None, sleep=time.sleep, feed_path=None) -> dict:
    """Merge RSS items into the store, build the site digest, write state.

    Committed state: messages.json + ai-cache.json (written only when
    their content actually changes). latest.json is a deploy artifact:
    always regenerated, gitignored, never committed.
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    known = load_sharded(out_dir, "messages", "messages.json")
    new_ids = []
    updated_ids = []
    for m in items_to_messages(items):
        if m["id"] not in known:
            known[m["id"]] = m
            new_ids.append(m["id"])
        elif known[m["id"]] != m:
            # Same message, better extraction (e.g. HTML stripping fixed):
            # refresh the stored copy so old junk does not live forever.
            # Identical re-fetches compare equal, so this never churns.
            known[m["id"]] = m
            updated_ids.append(m["id"])
    repaired = repair_stored_messages(known)
    if repaired:
        print(f"repaired {repaired} stored message(s) from archive pages")
    grouped = {}
    for m in known.values():
        grouped.setdefault(month_of(m.get("date", "")), {})[m["id"]] = m
    messages_changed = write_sharded(out_dir, "messages", "messages.json",
                                     grouped)

    digest = build_digest(list(known.values()), date_str)
    digest["new_message_count"] = len(new_ids)
    stats = enrich_digest_with_ai(digest, out_dir, env=env,
                                  transport=transport, sleep=sleep)
    if stats["enabled"]:
        print(f"AI (SandBase free): {stats['calls']} calls, "
              f"{stats['cached']} cached, {stats['fallback']} fallback")
    # Deploy artifacts only (see .gitignore): the workflow copies
    # data/deploy/ into site/dist/data/ before publishing to Pages.
    # The site loads index.json + one month file at a time, so first
    # paint stays constant-size however much history accumulates.
    deploy_dir = out_dir / "deploy"
    deploy_dir.mkdir(parents=True, exist_ok=True)
    by_month = {}
    for thread in digest["threads"]:
        msgs = thread.get("messages", [])
        month = month_of(msgs[-1].get("date", "")) if msgs else "unknown"
        by_month.setdefault(month, []).append(thread)
    months = sorted(by_month, reverse=True)
    for month, threads in by_month.items():
        (deploy_dir / f"{month}.json").write_text(
            json.dumps({"date": date_str, "month": month,
                        "thread_count": len(threads), "threads": threads},
                       ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8")
    (deploy_dir / "index.json").write_text(
        json.dumps({"date": date_str, "generated_at": digest.get("generated_at"),
                    "message_count": digest["message_count"],
                    "thread_count": digest["thread_count"],
                    "months": months},
                   ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8")
    (out_dir / "latest.json").write_text(
        json.dumps(digest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8")
    # Outbound RSS feed. Written to data/deploy/feed.xml and, when
    # feed_path is given (main passes site/public/feed.xml), into the
    # Vite public dir so the build copies it to dist/feed.xml -- the
    # workflow needs no extra copy step for it. Gitignored either way.
    env = os.environ if env is None else env
    feed_xml = build_feed_xml(
        digest, env.get("EPICS_DIGEST_SITE_URL", DEFAULT_SITE_URL))
    (deploy_dir / "feed.xml").write_text(feed_xml, encoding="utf-8")
    if feed_path is not None:
        feed_path = Path(feed_path)
        feed_path.parent.mkdir(parents=True, exist_ok=True)
        feed_path.write_text(feed_xml, encoding="utf-8")
    print(f"{date_str}: {len(new_ids)} new, {len(updated_ids)} refreshed, "
          f"{digest['message_count']} stored, "
          f"{digest['thread_count']} threads -> {out_dir}")
    return {"digest": digest, "new_message_count": len(new_ids),
            "updated_message_count": len(updated_ids),
            "messages_changed": messages_changed, "ai": stats}


def main(argv) -> int:
    if "--test" in argv:
        return run_tests()
    out_dir = Path("data")
    if "--out" in argv:
        out_dir = Path(argv[argv.index("--out") + 1])
    date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if "--date" in argv:
        date_str = argv[argv.index("--date") + 1]
    site_public = Path(__file__).resolve().parent.parent / "site" / "public"
    run_pipeline(fetch_items(), out_dir, date_str,
                 feed_path=site_public / "feed.xml")
    return 0


def run_tests() -> int:
    """Offline checks only: no network, no API key, fake AI transport."""
    assert normalise_subject("Re: mrfioc2 2.8.0 released") == "mrfioc2 2.8.0 released"
    assert normalise_subject("Re: [Ext]Re: CALC Out question...") == "calc out question..."
    assert classify("CA Gateway 2.2.0 released", "") == "Release"
    assert classify("Survey - Challenges in AI/ML at Accelerators", "") == "Survey"
    assert "PVA/CA" in tag("Secure PVA end-to-end security", "embedded PVA/CA IOCs")
    assert new_content("> quoted\nReal new text\n-- \nSig") == "Real new text"
    mhonarc = (
        "<!-- MHonArc v2.6.18 -->\n<!--X-Subject: Hi -->\n"
        "<table><tr><td><em>Subject</em>:</td><td><b>Hi</b></td></tr></table>\n"
        "<!--X-Body-of-Message-->\n<p>Hello &amp; welcome &#x2014; "
        "the motor homes correctly now.</p>\n<p>&gt; quoted old line</p>\n"
        "<!--X-Body-of-Message-End-->\n<!--X-User-Footer-->\nfooter junk")
    cleaned = new_content(mhonarc)
    assert cleaned.startswith("Hello & welcome"), cleaned
    assert "MHonArc" not in cleaned and "Subject" not in cleaned
    assert "quoted old line" not in cleaned and "footer junk" not in cleaned
    d = build_digest(items_to_messages([{
        "id": "a", "title": "mrfioc2 2.8.0 released", "author": "X",
        "date": "Wed, 02 Dec 2026 14:48:31 GMT", "link": "https://example.invalid/1",
        "body": "mrfioc2 2.8.0 is out. See the release notes for details.",
    }, {
        "id": "b", "title": "Re: mrfioc2 2.8.0 released", "author": "Y",
        "date": "Thu, 03 Dec 2026 06:32:56 GMT", "link": "https://example.invalid/2",
        "body": "> mrfioc2 2.8.0 is out.\nThanks, it works here now on our system.",
    }]), "2026-12-03")
    assert d["message_count"] == 2 and d["thread_count"] == 1, d
    assert d["threads"][0]["messages"][1]["summary_no_ai"].startswith("Thanks")

    # --- AI option: model guard, parsing, cache, budget, fallback ---
    assert ai_enabled({"EPICS_DIGEST_AI": "sandbase"})
    assert not ai_enabled({})
    assert resolve_ai_model({}) == SANDBASE_FREE_MODEL
    try:
        resolve_ai_model({"SANDBASE_MODEL": "deepseek/deepseek-v4.1-flash"})
        raise AssertionError("paid model must be refused by default")
    except AiError:
        pass
    assert resolve_ai_model({
        "SANDBASE_MODEL": "deepseek/deepseek-v4.1-flash",
        "EPICS_DIGEST_ALLOW_PAID": "1",
    }) == "deepseek/deepseek-v4.1-flash"

    ai_obj = {
        "title": {lang: f"title-{lang}" for lang in AI_LANGUAGES},
        "summary": {lang: f"summary-{lang}" for lang in AI_LANGUAGES},
        "messages": [
            {"i": 1, "summary": {lang: f"msg1-{lang}" for lang in AI_LANGUAGES}},
            {"i": 2, "summary": {lang: f"msg2-{lang}" for lang in AI_LANGUAGES}},
        ],
        "category": "Release", "tags": ["mrfioc2"],
        "status": "announced", "outcome": {lang: "2.8.0 is out." for lang in AI_LANGUAGES},
    }
    parsed = parse_ai_response("```json\n" + json.dumps(ai_obj) + "\n```")
    assert parsed["summary"]["zh"] == "summary-zh"
    assert parsed["title"]["zh"] == "title-zh"
    assert parsed["message_summaries"][1]["summary"]["zh"] == "msg2-zh"
    assert parsed["summary_mt_languages"] == ["ja", "ko", "fr", "de", "ru"]
    try:
        parse_ai_response('{"summary": {"en": "only english"}}')
        raise AssertionError("missing languages must be rejected")
    except AiError:
        pass
    assert is_daily_limit_error(429, "Free model daily limit reached")
    assert not is_daily_limit_error(429, "Free model rate limit reached")

    import tempfile
    calls = {"n": 0}

    def fake_ok(url, headers, data, timeout):
        calls["n"] += 1
        assert url == f"{SANDBASE_BASE_URL}/chat/completions"
        assert headers["Authorization"] == "Bearer test-key-not-real"
        payload = json.loads(data)
        assert payload["model"] == SANDBASE_FREE_MODEL
        assert payload["model"].endswith(":free")
        return 200, json.dumps({"choices": [{"message": {
            "content": json.dumps(ai_obj)}}]})

    env = {"EPICS_DIGEST_AI": "sandbase", "SANDBASE_API_KEY": "test-key-not-real",
           "EPICS_DIGEST_AI_DELAY_SECONDS": "0"}
    with tempfile.TemporaryDirectory() as tmp:
        stats = enrich_digest_with_ai(d, Path(tmp), env=env,
                                      transport=fake_ok, sleep=lambda s: None)
        assert stats == {"enabled": True, "calls": 1, "cached": 0, "fallback": 0}, stats
        assert d["threads"][0]["ai_status"] == "ok"
        assert d["threads"][0]["ai"]["title"]["zh"] == "title-zh"
        assert d["threads"][0]["ai"]["message_summaries"]["b"]["zh"] == "msg2-zh"
        assert d["threads"][0]["ai"]["summary"]["en"] == "summary-en"
        # Second run over the same thread must hit the cache: no new call.
        d2 = build_digest(items_to_messages([{
            "id": "a", "title": "mrfioc2 2.8.0 released", "author": "X",
            "date": "Wed, 02 Dec 2026 14:48:31 GMT", "link": "https://example.invalid/1",
            "body": "mrfioc2 2.8.0 is out. See the release notes for details.",
        }, {
            "id": "b", "title": "Re: mrfioc2 2.8.0 released", "author": "Y",
            "date": "Thu, 03 Dec 2026 06:32:56 GMT", "link": "https://example.invalid/2",
            "body": "> mrfioc2 2.8.0 is out.\nThanks, it works here now on our system.",
        }]), "2026-12-03")
        stats2 = enrich_digest_with_ai(d2, Path(tmp), env=env,
                                       transport=fake_ok, sleep=lambda s: None)
        assert stats2["calls"] == 0 and stats2["cached"] == 1, stats2
        assert calls["n"] == 1
        # No key: graceful fallback, digest still usable.
        d3 = build_digest(items_to_messages([{
            "id": "c", "title": "Device driver reporting", "author": "Z",
            "date": "Fri, 11 Dec 2026 00:11:35 GMT", "link": "https://example.invalid/3",
            "body": "How should the dset report routine be used in a driver?",
        }]), "2026-12-11")
        stats3 = enrich_digest_with_ai(
            d3, Path(tmp), env={"EPICS_DIGEST_AI": "sandbase"},
            transport=fake_ok, sleep=lambda s: None)
        assert stats3["calls"] == 0 and stats3["fallback"] == 1, stats3
        assert d3["threads"][0]["ai_status"] == "fallback_no_key"
        assert d3["threads"][0]["messages"][0]["summary_no_ai"]
        # Daily limit: one attempt, no retry storm, remaining threads fall back.
        def fake_daily(url, headers, data, timeout):
            calls["n"] += 1
            return 429, "Free model daily limit reached: 200/day"
        before = calls["n"]
        stats4 = enrich_digest_with_ai(d3, Path(tmp), env=env,
                                       transport=fake_daily, sleep=lambda s: None)
        assert stats4["calls"] == 1 and stats4["fallback"] == 1, stats4
        assert calls["n"] == before + 1

    # --- state-only commits: store accumulates, no-op run changes nothing ---
    assert display_subject("Re: [Ext]Re: CALC Out question...") == "CALC Out question..."
    item_old = {
        "id": "old", "title": "GALIL motor homing?", "author": "J",
        "date": "Sat, 12 Dec 2026 04:21:00 GMT",
        "link": "https://example.invalid/old",
        "body": "How do I home to the index switch and set that as zero?",
    }
    item_new = {
        "id": "new", "title": "Re: GALIL motor homing?", "author": "M",
        "date": "Sun, 13 Dec 2026 03:49:00 GMT",
        "link": "https://example.invalid/new",
        "body": "Use the motor record HOMF and HOMR fields, not HMX directly.",
    }
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp)
        r1 = run_pipeline([item_old], out, "2026-12-12", env={})
        assert r1["new_message_count"] == 1 and r1["messages_changed"]
        state1 = (out / "messages" / "2026-12.json").read_bytes()
        assert not (out / "messages.json").exists()  # sharded, no legacy
        # Same RSS window again: no new mail, state bytes identical, so the
        # workflow's git diff is empty and it skips commit + deploy.
        r2 = run_pipeline([item_old], out, "2026-12-13", env={})
        assert r2["new_message_count"] == 0 and not r2["messages_changed"]
        assert (out / "messages" / "2026-12.json").read_bytes() == state1
        # Old message rolled out of RSS, reply arrives: digest is built
        # from the store, so the full before/after chain still shows.
        r3 = run_pipeline([item_new], out, "2026-12-14", env={})
        assert r3["new_message_count"] == 1
        assert r3["digest"]["message_count"] == 2
        assert r3["digest"]["thread_count"] == 1
        chain = r3["digest"]["threads"][0]["messages"]
        assert [m["id"] for m in chain] == ["old", "new"]
        assert r3["digest"]["threads"][0]["thread"] == "GALIL motor homing?"
        # Deploy artifact exists; daily snapshot files are gone for good.
        assert (out / "latest.json").exists()
        index = json.loads((out / "deploy" / "index.json").read_text())
        assert index["months"] == ["2026-12"] and index["thread_count"] == 1
        month = json.loads((out / "deploy" / "2026-12.json").read_text())
        assert month["threads"][0]["thread"] == "GALIL motor homing?"
        feed = ET.fromstring((out / "deploy" / "feed.xml").read_text())
        item = feed.find("./channel/item")
        assert item.findtext("title") == "GALIL motor homing?"
        assert item.findtext("link").endswith("#thread/old"), item.findtext("link")
        assert item.findtext("guid") == "old:new"
        assert "example.invalid/new" in item.findtext("description")
        assert not list(out.glob("digest-*.json"))
        assert not (out / "threads.json").exists()
    print("all offline tests passed")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

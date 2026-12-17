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

AI option (multi-provider, OpenAI-compatible; SandBase default):
  EPICS_DIGEST_AI=sandbase SANDBASE_API_KEY=... python3 scripts/fetch_digest.py
  EPICS_DIGEST_AI=providers EPICS_DIGEST_AI_PROVIDERS='[
    {"name": "sandbase", "base_url": "https://api.sandbase.ai/v1",
     "model": "deepseek/deepseek-v4.1-flash:free",
     "key_env": "SANDBASE_API_KEY"},
    {"name": "openrouter", "base_url": "https://openrouter.ai/api/v1",
     "model": "<model id>", "key_env": "OPENROUTER_API_KEY"}]'
    python3 scripts/fetch_digest.py

  * Providers are tried per thread by descending "priority"
    (default 0, ties keep JSON order); any failure
    (401/402/429/5xx, timeout, invalid JSON) falls through to the next
    provider, and only when every provider fails does the thread use
    the no-AI summary. A provider that reports a daily limit is skipped
    for the rest of the run. Without EPICS_DIGEST_AI_PROVIDERS the
    single default provider is SandBase (model overridable via
    SANDBASE_MODEL), exactly as before.
  * Each provider carries its key inline ("api_key") or names an
    environment variable holding it ("key_env"). The intended setup
    is the whole EPICS_DIGEST_AI_PROVIDERS JSON stored as ONE GitHub
    Actions secret, so adding a provider edits that secret only and
    never the workflow YAML. Keys are never logged and never written
    to any output file. Which models to use --
    free or paid -- is the operator's choice in config; the script
    imposes no model restriction. (SandBase note, verified live
    2026-12-14: a $0 spending limit on its key blocks even its free
    model with 402, so keep that key's limit small but nonzero.)
  * One successful API call per thread, returning every language at
    once (en/zh tier 0, ja/ko/fr/de/ru tier 1). Results are cached
    sharded under data/ai/ keyed by the thread's message IDs and are
    provider-independent: switching providers never regenerates
    unchanged threads.
  * Calls are sequential with a per-provider delay (delay_seconds in
    config, else EPICS_DIGEST_AI_DELAY_SECONDS, default 3.2) and a
    per-run attempt budget (EPICS_DIGEST_AI_MAX_CALLS_PER_RUN,
    default 20) shared across providers. "timeout" is per attempt
    and transient failures retry up to 3 attempts by default, so a
    hanging provider costs timeout x 3 before fallback; set
    "max_attempts": 1 on such a provider to fall through after a
    single try (config-only, in the same secret).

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
import random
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
    """An AI call failed in a way the caller should fall back from.

    kind separates failure classes that need different handling
    (Ren, 2026-12-18):
      config      key/model/balance invalid -- retrying cannot help,
                  the secret needs fixing
      rate_limit  429 (daily limit is flagged via status/body)
      transient   network error, 5xx, inactivity timeout
      deadline    total runtime limit exceeded (separate from the
                  per-read inactivity timeout)
      bad_content HTTP 200 but unusable output (invalid JSON, schema
                  mismatch, empty content) -- the model is
                  probabilistic, so retrying the same provider can
                  succeed
    """

    def __init__(self, message, status=None, body="", kind="transient"):
        super().__init__(message)
        self.status = status
        self.body = body or ""
        self.kind = kind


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
    # Preserve paragraph breaks for the site's original-text view;
    # wrapped lines inside a paragraph join with a space.
    paragraphs = []
    for para in re.split(r"\n\s*\n", text):
        joined = WS_RE.sub(" ", para).strip()
        if joined:
            paragraphs.append(joined)
    return "\n\n".join(paragraphs)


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
            "new_content": clean[:8000] + ("…" if len(clean) > 8000 else ""),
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
            m["new_content"] = clean[:8000] + ("…" if len(clean) > 8000 else "")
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


# --- AI providers (optional, OpenAI-compatible) ------------------------------
#
# Design rules, in order of importance:
#   1. Never break the digest: every failure falls back to summary_no_ai.
#   2. Never lock into one provider: config-order fallback chain.
#   3. Never waste quota: one successful call per thread, cache by
#      message IDs, sequential calls, per-run attempt budget.

def ai_enabled(env=None) -> bool:
    env = os.environ if env is None else env
    if str(env.get("EPICS_DIGEST_AI_PROVIDERS") or "").strip():
        return True
    return str(env.get("EPICS_DIGEST_AI", "")).strip().lower() in {
        "sandbase", "providers", "multi", "1", "true", "yes",
    }


def resolve_ai_model(env=None) -> str:
    """Legacy single-provider model (SandBase default, env override)."""
    env = os.environ if env is None else env
    return str(env.get("SANDBASE_MODEL") or SANDBASE_FREE_MODEL).strip()


def parse_ai_providers(env=None) -> list:
    """Ordered provider chain from EPICS_DIGEST_AI_PROVIDERS (JSON list
    of {name, base_url, model, api_key|key_env[, priority,
    delay_seconds, timeout, max_attempts, headers]}), or the legacy
    single SandBase
    provider when
    unset. api_key carries the key inline -- intended for when the
    whole JSON lives in one GitHub Actions secret, so adding a
    provider means editing that secret only, never the workflow.
    key_env names an environment variable holding the key instead.
    Providers are tried by descending priority (default 0); equal
    priorities keep JSON order. Raises AiError on malformed config
    so the caller falls back to no-AI instead of guessing."""
    env = os.environ if env is None else env
    raw = str(env.get("EPICS_DIGEST_AI_PROVIDERS") or "").strip()
    if not raw:
        return [{
            "name": "sandbase",
            "base_url": SANDBASE_BASE_URL,
            "model": resolve_ai_model(env),
            "key_env": "SANDBASE_API_KEY",
        }]
    try:
        items = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise AiError(f"EPICS_DIGEST_AI_PROVIDERS is not valid JSON: {exc}") from exc
    if not isinstance(items, list) or not items:
        raise AiError("EPICS_DIGEST_AI_PROVIDERS must be a non-empty JSON list")
    providers = []
    for i, item in enumerate(items):
        if not isinstance(item, dict):
            raise AiError(f"AI provider #{i + 1} is not an object")
        provider = {}
        for field in ("name", "base_url", "model"):
            value = str(item.get(field) or "").strip()
            if not value:
                raise AiError(f"AI provider #{i + 1} is missing {field!r}")
            provider[field] = value
        for field in ("api_key", "key_env"):
            value = str(item.get(field) or "").strip()
            if value:
                provider[field] = value
        if "api_key" not in provider and "key_env" not in provider:
            raise AiError(
                f"AI provider #{i + 1} needs 'api_key' or 'key_env'")
        provider["base_url"] = provider["base_url"].rstrip("/")
        try:
            provider["priority"] = float(item.get("priority") or 0)
        except (TypeError, ValueError) as exc:
            raise AiError(
                f"AI provider {provider['name']!r}: bad priority") from exc
        for field in ("delay_seconds", "timeout"):
            if item.get(field) is not None:
                try:
                    provider[field] = float(item[field])
                except (TypeError, ValueError) as exc:
                    raise AiError(
                        f"AI provider {provider['name']!r}: bad {field}") from exc
        if item.get("max_attempts") is not None:
            try:
                attempts = int(item["max_attempts"])
            except (TypeError, ValueError) as exc:
                raise AiError(
                    f"AI provider {provider['name']!r}: bad max_attempts"
                ) from exc
            if attempts < 1 or attempts != item["max_attempts"]:
                raise AiError(
                    f"AI provider {provider['name']!r}: bad max_attempts")
            provider["max_attempts"] = attempts
        headers = item.get("headers")
        if isinstance(headers, dict):
            provider["headers"] = {str(k): str(v) for k, v in headers.items()}
        providers.append(provider)
    # Descending priority; Python's sort is stable, so equal
    # priorities keep their JSON order.
    providers.sort(key=lambda pr: -pr["priority"])
    return providers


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


def _default_transport(url, headers, data, timeout, total_timeout=None):
    """POST and read the whole body. `timeout` is the socket
    inactivity timeout (no data for that long); `total_timeout` is a
    separate wall-clock cap on the whole call -- a provider that
    keeps trickling data can otherwise run far past `timeout`
    (seen live 2026-12-18: 112s under a 60s timeout)."""
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    started = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            chunks = []
            while True:
                chunk = resp.read(65536)
                if not chunk:
                    break
                chunks.append(chunk)
                if total_timeout and time.monotonic() - started > total_timeout:
                    raise TimeoutError(
                        f"total runtime limit {total_timeout:g}s exceeded")
            return (resp.status, b"".join(chunks).decode("utf-8", "replace"),
                    dict(resp.headers))
    except urllib.error.HTTPError as exc:
        return (exc.code, exc.read().decode("utf-8", "replace"),
                dict(exc.headers or {}))


def _unpack_transport(result):
    """Transports return (status, body) or (status, body, headers)."""
    if len(result) == 3:
        return result
    return result[0], result[1], {}


def parse_retry_after(headers) -> float | None:
    """Retry-After as seconds (delta or HTTP-date), else None."""
    raw = None
    for key, value in (headers or {}).items():
        if key.lower() == "retry-after":
            raw = str(value).strip()
            break
    if not raw:
        return None
    try:
        return max(0.0, float(raw))
    except ValueError:
        pass
    try:
        from email.utils import parsedate_to_datetime
        when = parsedate_to_datetime(raw)
        return max(0.0, when.timestamp() - time.time())
    except Exception:
        return None


def jittered_backoff(attempt: int) -> float:
    """Exponential backoff with +/-50% jitter so clients that were
    throttled together do not all retry in the same instant."""
    base = min(2 ** attempt, 30)
    return round(base * (0.5 + random.random()), 2)


def call_provider(thread, provider, api_key, transport=None,
                  sleep=time.sleep, max_retries=None) -> dict:
    """One thread -> one OpenAI-compatible chat call -> validated AI
    dict. Raises AiError. Retries transient failures (network, 429
    rate limit, 5xx) with backoff; key/balance/request errors and
    daily limits raise immediately so the caller can try the next
    provider."""
    name = provider.get("name", "?")
    if not api_key:
        raise AiError(f"no API key for provider {name!r}")
    transport = transport or _default_transport
    payload = json.dumps({
        "model": provider["model"],
        "messages": build_ai_prompt(thread),
        "temperature": 0.2,
    }).encode("utf-8")
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        **provider.get("headers", {}),
    }
    url = f"{provider['base_url']}/chat/completions"
    timeout = provider.get("timeout", 120)
    total_timeout = provider.get("total_timeout", 180)
    if max_retries is None:
        # "timeout" is per attempt: without max_attempts a hanging
        # first provider burns timeout x 3 (+ backoff) before the
        # chain falls through. max_attempts: 1 caps that at one try.
        max_retries = provider.get("max_attempts", 3)
    print(f"AI call {name}: model={provider['model']} "
          f"base_url={provider['base_url']} timeout={timeout}s/attempt "
          f"max_attempts={max_retries} total_timeout={total_timeout:g}s "
          f"payload={len(payload)}B",
          file=sys.stderr)
    last_error = None
    for attempt in range(max_retries):
        started = time.monotonic()
        print(f"AI call {name}: attempt {attempt + 1}/{max_retries} ...",
              file=sys.stderr)
        try:
            if transport is _default_transport:
                status, body, resp_headers = _unpack_transport(
                    transport(url, headers, payload, timeout,
                              total_timeout=total_timeout))
            else:
                status, body, resp_headers = _unpack_transport(
                    transport(url, headers, payload, timeout))
        except Exception as exc:  # network error etc.: retry, then fall back
            elapsed = time.monotonic() - started
            kind = ("deadline" if "total runtime limit" in str(exc)
                    else "transient")
            last_error = AiError(f"{kind} error calling {name}: {exc}",
                                 kind=kind)
            if attempt + 1 < max_retries:
                wait = jittered_backoff(attempt)
                print(f"AI call {name}: attempt {attempt + 1}/{max_retries} "
                      f"{kind} error after {elapsed:.1f}s: {exc}; "
                      f"retrying in {wait}s", file=sys.stderr)
                sleep(wait)
                continue
            print(f"AI call {name}: attempt {attempt + 1}/{max_retries} "
                  f"{kind} error after {elapsed:.1f}s: {exc}; "
                  f"no attempts left, giving up on this provider",
                  file=sys.stderr)
            raise last_error from exc
        elapsed = time.monotonic() - started
        if status == 200:
            try:
                envelope = json.loads(body)
                content = envelope["choices"][0]["message"]["content"]
            except Exception as exc:
                last_error = AiError(
                    f"unexpected {name} response shape", kind="bad_content")
                if attempt + 1 < max_retries:
                    print(f"AI call {name}: attempt {attempt + 1}/{max_retries} "
                          f"HTTP 200 in {elapsed:.1f}s but unexpected "
                          f"response shape (bad content); retrying",
                          file=sys.stderr)
                    continue
                print(f"AI call {name}: attempt {attempt + 1}/{max_retries} "
                      f"HTTP 200 in {elapsed:.1f}s but unexpected response "
                      f"shape (bad content); no attempts left",
                      file=sys.stderr)
                raise last_error from exc
            usage = envelope.get("usage") or {}
            print(f"AI call {name}: attempt {attempt + 1}/{max_retries} "
                  f"HTTP 200 in {elapsed:.1f}s, "
                  f"content={len(content or '')} chars"
                  + (f", usage={usage}" if usage else ""),
                  file=sys.stderr)
            try:
                return parse_ai_response(content)
            except AiError as exc:
                # Bad content is probabilistic: the same provider may
                # well produce valid JSON on the next attempt, unlike
                # a config/auth error where retrying cannot help.
                exc.kind = "bad_content"
                last_error = exc
                if attempt + 1 < max_retries:
                    print(f"AI call {name}: response did not validate "
                          f"(bad content): {exc}; retrying same provider",
                          file=sys.stderr)
                    continue
                print(f"AI call {name}: response did not validate "
                      f"(bad content): {exc}; no attempts left",
                      file=sys.stderr)
                raise
        # Non-200: decide retry vs. give up. The body never contains our key.
        kind = ("rate_limit" if status == 429 else
                "config" if status in (401, 402, 400, 403, 404) else
                "overloaded" if status in (502, 503, 504) else
                "transient")
        error = AiError(f"{name} returned HTTP {status}",
                        status=status, body=body[:500], kind=kind)
        if is_daily_limit_error(status, body):
            print(f"AI call {name}: attempt {attempt + 1}/{max_retries} "
                  f"HTTP {status} in {elapsed:.1f}s (daily limit); "
                  f"not retrying, provider skipped for this run "
                  f"-- {body[:300].strip()}", file=sys.stderr)
            raise error  # lasts until reset; retrying sooner cannot help
        if status in (401, 402, 400, 403, 404):
            print(f"AI call {name}: attempt {attempt + 1}/{max_retries} "
                  f"HTTP {status} in {elapsed:.1f}s (key/balance/request "
                  f"error, config); not retrying, fix the secret "
                  f"-- {body[:300].strip()}",
                  file=sys.stderr)
            raise error  # key / balance / request problem: try next provider
        last_error = error
        retry_after = parse_retry_after(resp_headers)
        if retry_after is not None and retry_after > 30:
            # Server asks for a long wait: fail over instead of
            # sitting idle while another provider could answer.
            print(f"AI call {name}: attempt {attempt + 1}/{max_retries} "
                  f"HTTP {status} in {elapsed:.1f}s ({kind}, "
                  f"Retry-After {retry_after:g}s > 30s); "
                  f"failing over -- {body[:300].strip()}",
                  file=sys.stderr)
            raise error
        if attempt + 1 < max_retries:
            wait = (retry_after if retry_after is not None
                    else jittered_backoff(attempt))
            print(f"AI call {name}: attempt {attempt + 1}/{max_retries} "
                  f"HTTP {status} in {elapsed:.1f}s ({kind}"
                  + (f", Retry-After {retry_after:g}s"
                     if retry_after is not None else "")
                  + f"); retrying in {wait:g}s "
                  f"-- {body[:300].strip()}", file=sys.stderr)
            sleep(wait)
        else:
            print(f"AI call {name}: attempt {attempt + 1}/{max_retries} "
                  f"HTTP {status} in {elapsed:.1f}s; no attempts left, "
                  f"giving up on this provider -- {body[:300].strip()}",
                  file=sys.stderr)
    raise last_error or AiError(f"{name} call failed")


def call_sandbase(thread, api_key, model=SANDBASE_FREE_MODEL,
                  transport=None, sleep=time.sleep, max_retries=3,
                  timeout=120) -> dict:
    """Legacy single-provider entry point, kept for compatibility."""
    provider = {"name": "sandbase", "base_url": SANDBASE_BASE_URL,
                "model": model, "key_env": "SANDBASE_API_KEY",
                "timeout": timeout}
    return call_provider(thread, provider, api_key, transport=transport,
                         sleep=sleep, max_retries=max_retries)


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


# --- provider probe -------------------------------------------------------
# A ping ("reply ok") only proves the key works; it does not prove the
# provider can do the digest's actual job. Seen live 2026-12-18:
# SandBase pinged in 3s then timed out generating, while another
# provider ping-timed-out yet generated (with invalid JSON). So the
# probe is a miniature of the real task: summarise a fixed technical
# snippet into en/zh/ja JSON and validate the structure. That tests
# generation, JSON compliance and multilingual output in one call.

PROBE_TEXT = (
    "The IOC rebooted after the record database was reloaded, and the "
    "motor record homed to the index switch before reporting ready.")
PROBE_PROMPT = (
    "Summarise the following text in one short sentence in each of "
    "English, Chinese and Japanese. Reply with ONLY a JSON object of "
    'the form {"en": "...", "zh": "...", "ja": "..."} and no other '
    f"text.\n\n{PROBE_TEXT}")


def probe_provider(provider, api_key, transport=None) -> dict:
    """One miniature-summary probe. Returns a result dict with
    ok/kind/elapsed/detail/usage; never raises, never prints the key."""
    name = provider.get("name", "?")
    transport = transport or _default_transport
    payload = json.dumps({
        "model": provider["model"],
        "messages": [{"role": "user", "content": PROBE_PROMPT}],
        "temperature": 0,
        # Reasoning models spend tokens thinking before content
        # appears; too small a cap starves them into empty content.
        "max_tokens": 1024,
    }).encode("utf-8")
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        **provider.get("headers", {}),
    }
    url = f"{provider['base_url']}/chat/completions"
    timeout = min(float(provider.get("timeout", 60)), 45)
    total_timeout = min(float(provider.get("total_timeout", 180)), 60)
    started = time.monotonic()
    try:
        if transport is _default_transport:
            status, body, _h = _unpack_transport(
                transport(url, headers, payload, timeout,
                          total_timeout=total_timeout))
        else:
            status, body, _h = _unpack_transport(
                transport(url, headers, payload, timeout))
    except Exception as exc:
        kind = ("deadline" if "total runtime limit" in str(exc)
                else "transient")
        return {"name": name, "ok": False, "kind": kind,
                "elapsed": time.monotonic() - started,
                "detail": str(exc), "usage": {}}
    elapsed = time.monotonic() - started
    if status != 200:
        kind = ("rate_limit" if status == 429 else
                "config" if status in (401, 402, 400, 403, 404) else
                "overloaded" if status in (502, 503, 504) else
                "transient")
        return {"name": name, "ok": False, "kind": kind,
                "elapsed": elapsed, "status": status,
                "detail": f"HTTP {status} -- {body[:300].strip()}",
                "usage": {}}
    try:
        envelope = json.loads(body)
        choice = envelope["choices"][0]
        content = choice["message"]["content"]
        parsed = json.loads(
            content[content.index("{"):content.rindex("}") + 1])
        missing = [lang for lang in ("en", "zh", "ja")
                   if not str(parsed.get(lang) or "").strip()]
        if missing:
            raise ValueError(f"probe JSON missing/empty: {missing}")
    except Exception as exc:
        return {"name": name, "ok": False, "kind": "bad_content",
                "elapsed": elapsed,
                "detail": f"HTTP 200 but probe output unusable: {exc}",
                "usage": {}}
    return {"name": name, "ok": True, "kind": "ok", "elapsed": elapsed,
            "detail": f"en={parsed['en'][:60]!r}",
            "finish_reason": choice.get("finish_reason"),
            "returned_model": envelope.get("model"),
            "usage": envelope.get("usage") or {}}


def probe_providers(providers, transport=None) -> list:
    """Probe all providers in parallel; results in config order."""
    from concurrent.futures import ThreadPoolExecutor
    if not providers:
        return []
    with ThreadPoolExecutor(max_workers=len(providers)) as pool:
        return list(pool.map(
            lambda pr: probe_provider(pr, pr["_key"], transport=transport),
            providers))


def enrich_digest_with_ai(digest, out_dir, env=None, transport=None,
                          sleep=time.sleep) -> dict:
    """Attach thread["ai"] where possible; fall back per-thread otherwise.

    Providers are tried in config order; a provider that reports a
    daily limit is skipped for the rest of the run. Returns stats.
    Mutates digest in place. Never raises for AI problems.
    """
    env = os.environ if env is None else env
    stats = {"enabled": False, "calls": 0, "cached": 0, "fallback": 0,
             "by_provider": {}}
    if not ai_enabled(env):
        return stats
    stats["enabled"] = True
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    cache = load_sharded(out_dir, "ai", "ai-cache.json")
    try:
        providers = parse_ai_providers(env)
    except AiError as exc:
        for thread in digest.get("threads", []):
            key = thread_cache_key(thread)
            if key in cache:
                thread["ai"] = cache[key]
                thread["ai_status"] = "cached"
                stats["cached"] += 1
            else:
                thread["ai_status"] = "fallback_config"
                stats["fallback"] += 1
        print(f"AI provider config invalid: {exc}; "
              "using cached/no-AI summaries", file=sys.stderr)
        prune_and_write_ai_cache(digest, out_dir, cache)
        return stats
    for provider in providers:
        provider["_key"] = provider.get("api_key") or str(
            env.get(provider.get("key_env", "")) or "").strip()
    usable = [pr for pr in providers if pr["_key"]]
    if not usable:
        for thread in digest.get("threads", []):
            key = thread_cache_key(thread)
            if key in cache:
                thread["ai"] = cache[key]
                thread["ai_status"] = "cached"
                stats["cached"] += 1
            else:
                thread["ai_status"] = "fallback_no_key"
                stats["fallback"] += 1
        names = ", ".join(pr.get("key_env", pr["name"]) for pr in providers)
        print(f"AI enabled but no provider key is set ({names}); "
              "using cached/no-AI summaries", file=sys.stderr)
        prune_and_write_ai_cache(digest, out_dir, cache)
        return stats
    try:
        max_calls = int(env.get("EPICS_DIGEST_AI_MAX_CALLS_PER_RUN") or 20)
    except ValueError:
        max_calls = 20
    max_calls = max(0, min(max_calls, 200))
    try:
        default_delay = float(env.get("EPICS_DIGEST_AI_DELAY_SECONDS") or 3.2)
    except ValueError:
        default_delay = 3.2
    exhausted = set()   # provider names that hit a daily limit this run
    called = set()      # provider names already called (for spacing)
    needs_ai = any(thread_cache_key(t) not in cache
                   for t in digest.get("threads", []))
    if needs_ai and env.get("EPICS_DIGEST_AI_PROBE", "1") != "0":
        print(f"AI probe: miniature-summary probe of "
              f"{len(usable)} provider(s) in parallel ...",
              file=sys.stderr)
        results = probe_providers(usable, transport=transport)
        for pr, res in zip(usable, results):
            print(f"AI probe {res['name']}: "
                  f"{'OK' if res['ok'] else 'FAIL'} "
                  f"kind={res['kind']} {res['elapsed']:.1f}s "
                  f"{res['detail']}"
                  + (f" usage={res['usage']}" if res.get("usage") else ""),
                  file=sys.stderr)
        healthy = [pr for pr, r in zip(usable, results) if r["ok"]]
        if healthy:
            # Priority order is kept within healthy providers; the
            # rest stay as last-resort fallback, except config errors
            # which cannot succeed until the secret is fixed.
            rest = [pr for pr, r in zip(usable, results)
                    if not r["ok"] and r["kind"] != "config"]
            for pr, r in zip(usable, results):
                if not r["ok"] and r["kind"] == "config":
                    print(f"AI probe {pr['name']}: config error, "
                          f"skipping this run -- fix the secret",
                          file=sys.stderr)
            usable = healthy + rest
            print(f"AI probe: provider order for this run: "
                  f"{[pr['name'] for pr in usable]}", file=sys.stderr)
        else:
            print("AI probe: no provider passed; trying in configured "
                  "order anyway (probe failure != generation failure)",
                  file=sys.stderr)
    for thread in digest.get("threads", []):
        key = thread_cache_key(thread)
        if key in cache:
            thread["ai"] = cache[key]
            thread["ai_status"] = "cached"
            stats["cached"] += 1
            # Cache entries from before multi-provider support have
            # no provider field; they all came from SandBase.
            cached_provider = cache[key].get("provider") or (
                "sandbase (pre-multi-provider cache)"
                if "deepseek" in str(cache[key].get("model", ""))
                else "?")
            print(f"AI cached: {thread.get('thread', '?')!r} "
                  f"(provider={cached_provider}, "
                  f"model={cache[key].get('model', '?')})",
                  file=sys.stderr)
            continue
        print(f"AI needed: {thread.get('thread', '?')!r} "
              f"({len(thread.get('messages', []))} messages); "
              f"provider order: "
              f"{[pr['name'] for pr in usable]}", file=sys.stderr)
        result = None
        used = None
        errors = []
        for provider in usable:
            if provider["name"] in exhausted:
                print(f"AI skip {provider['name']}: daily limit already "
                      f"hit this run", file=sys.stderr)
                continue
            if stats["calls"] >= max_calls:
                print(f"AI budget exhausted: {stats['calls']}/{max_calls} "
                      f"provider calls used this run", file=sys.stderr)
                break
            delay = provider.get("delay_seconds", default_delay)
            if provider["name"] in called and delay > 0:
                print(f"AI spacing: waiting {delay}s before calling "
                      f"{provider['name']} again", file=sys.stderr)
                sleep(delay)
            called.add(provider["name"])
            stats["calls"] += 1
            try:
                result = call_provider(thread, provider, provider["_key"],
                                       transport=transport, sleep=sleep)
                used = provider
                break
            except AiError as exc:
                errors.append((provider["name"], exc))
                if is_daily_limit_error(exc.status, exc.body):
                    exhausted.add(provider["name"])
        if result is None:
            if errors:
                thread["ai_status"] = "fallback_error"
                for name, exc in errors:
                    # Provider error body never contains our key; a bare
                    # "HTTP 402" does not say whether it is balance or a
                    # key spending limit, and that decides the fix.
                    detail = f" -- {exc.body[:300]}" if exc.body else ""
                    print(f"AI fallback ({name}) for "
                          f"{thread.get('thread', '?')!r}: {exc}{detail}",
                          file=sys.stderr)
            elif all(pr["name"] in exhausted for pr in usable):
                thread["ai_status"] = "fallback_daily_limit"
            else:
                thread["ai_status"] = "fallback_budget"
            stats["fallback"] += 1
            continue
        # Key per-message summaries by message id so the site can match
        # them regardless of order; drop the list form from the cache.
        by_id = {}
        msgs = thread.get("messages", [])
        for entry in result.pop("message_summaries", []):
            idx = entry.get("i")
            if isinstance(idx, int) and 1 <= idx <= len(msgs) and entry.get("summary"):
                by_id[msgs[idx - 1]["id"]] = entry["summary"]
        result = {**result, "message_summaries": by_id,
                  "provider": used["name"], "model": used["model"],
                  "generated_at": datetime.now(timezone.utc).isoformat()}
        cache[key] = result
        thread["ai"] = result
        thread["ai_status"] = "ok"
        stats["by_provider"][used["name"]] = \
            stats["by_provider"].get(used["name"], 0) + 1
        if errors:
            print(f"AI summary via {used['name']} for "
                  f"{thread.get('thread', '?')!r}", file=sys.stderr)
            for name, exc in errors:
                detail = f" -- {exc.body[:300]}" if exc.body else ""
                print(f"  earlier failure ({name}): {exc}{detail}",
                      file=sys.stderr)
    try:
        prune_and_write_ai_cache(digest, out_dir, cache)
    except Exception as exc:
        print(f"could not write AI cache: {exc}", file=sys.stderr)
    digest["ai"] = {
        "providers": [pr["name"] for pr in providers],
        "provider": providers[0]["name"],
        "model": providers[0]["model"],
        **stats,
    }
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
        by = ", ".join(f"{k}:{v}" for k, v in
                       sorted(stats.get("by_provider", {}).items()))
        print(f"AI: {stats['calls']} calls, {stats['cached']} cached, "
              f"{stats['fallback']} fallback"
              + (f" (by provider: {by})" if by else ""))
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


def test_ai_providers(env=None, transport=None) -> int:
    """Probe every configured AI provider in parallel with a miniature
    of the real task (en/zh/ja JSON summary) and report OK/FAIL per
    provider, in the order the digest would try them. For validating
    the EPICS_DIGEST_AI_PROVIDERS secret by hand (see
    .github/workflows/ai-test.yml). Never prints keys. Exit 0 when at
    least one provider passes, 1 otherwise."""
    env = os.environ if env is None else env
    transport = transport or _default_transport
    try:
        providers = parse_ai_providers(env)
    except AiError as exc:
        print(f"config error: {exc}")
        return 1
    print(f"{len(providers)} provider(s) configured, in try order: "
          f"{[pr.get('name', '?') for pr in providers]}")
    print("Probe = miniature real task: summarise a fixed snippet "
          "into en/zh/ja JSON, validated structurally. One attempt "
          "per provider, in parallel; the digest itself retries "
          "transient/bad-content failures up to max_attempts.")
    for provider in providers:
        provider["_key"] = provider.get("api_key") or str(
            env.get(provider.get("key_env", "")) or "").strip()
    usable = [pr for pr in providers if pr["_key"]]
    for provider in providers:
        label = f"{provider.get('name', '?')} ({provider.get('model', '?')})"
        key_source = ("inline api_key" if provider.get("api_key")
                      else f"key_env={provider.get('key_env', '-')}")
        print(f"--- {label}: base_url={provider.get('base_url', '?')} "
              f"priority={provider.get('priority', 0):g} "
              f"timeout={provider.get('timeout', 60)}s "
              f"total_timeout={provider.get('total_timeout', 180)}s "
              f"max_attempts={provider.get('max_attempts', 3)} "
              f"delay_seconds={provider.get('delay_seconds', 'default')} "
              f"key={key_source}")
        if not provider["_key"]:
            print(f"SKIP {label}: no API key configured")
    results = {r["name"]: r for r in probe_providers(usable, transport)}
    ok = 0
    for provider in usable:
        label = f"{provider.get('name', '?')} ({provider.get('model', '?')})"
        res = results[provider["name"]]
        if res["ok"]:
            ok += 1
            print(f"OK   {label}: probe 1/1, {res['elapsed']:.1f}s, "
                  f"finish_reason={res.get('finish_reason')!r}, "
                  f"returned_model={res.get('returned_model')!r}"
                  + (f", usage={res['usage']}" if res.get("usage") else "")
                  + f", {res['detail']}")
        else:
            print(f"FAIL {label}: probe 1/1, kind={res['kind']}, "
                  f"{res['elapsed']:.1f}s, {res['detail']}")
    print(f"{ok}/{len(providers)} provider(s) OK")
    return 0 if ok else 1

def main(argv) -> int:
    if "--test" in argv:
        return run_tests()
    if "--test-ai" in argv:
        return test_ai_providers()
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

    # --- AI option: providers, parsing, cache, budget, fallback ---
    assert ai_enabled({"EPICS_DIGEST_AI": "sandbase"})
    assert ai_enabled({"EPICS_DIGEST_AI_PROVIDERS": "[]"})
    assert not ai_enabled({})
    assert resolve_ai_model({}) == SANDBASE_FREE_MODEL
    # No model restriction: config decides, free or paid.
    assert resolve_ai_model(
        {"SANDBASE_MODEL": "deepseek/deepseek-v4.1-flash"}
    ) == "deepseek/deepseek-v4.1-flash"
    legacy = parse_ai_providers({})
    assert legacy == [{"name": "sandbase", "base_url": SANDBASE_BASE_URL,
                       "model": SANDBASE_FREE_MODEL,
                       "key_env": "SANDBASE_API_KEY"}], legacy
    chain = parse_ai_providers({"EPICS_DIGEST_AI_PROVIDERS": json.dumps([
        {"name": "a", "base_url": "https://a.example/v1/", "model": "m-a",
         "key_env": "A_KEY", "delay_seconds": 0},
        {"name": "b", "base_url": "https://b.example/v1", "model": "m-b",
         "key_env": "B_KEY"},
    ])})
    assert [pr["name"] for pr in chain] == ["a", "b"]
    assert chain[0]["base_url"] == "https://a.example/v1"  # slash trimmed
    prio = parse_ai_providers({"EPICS_DIGEST_AI_PROVIDERS": json.dumps([
        {"name": "low", "base_url": "https://x.example/v1", "model": "m",
         "api_key": "k", "priority": 1},
        {"name": "high-a", "base_url": "https://x.example/v1", "model": "m",
         "api_key": "k", "priority": 10},
        {"name": "default", "base_url": "https://x.example/v1", "model": "m",
         "api_key": "k"},
        {"name": "high-b", "base_url": "https://x.example/v1", "model": "m",
         "api_key": "k", "priority": 10},
    ])})
    # Higher priority first; ties keep JSON order; unset counts as 0.
    assert [pr["name"] for pr in prio] == \
        ["high-a", "high-b", "low", "default"], prio
    inline = parse_ai_providers({"EPICS_DIGEST_AI_PROVIDERS": json.dumps([
        {"name": "a", "base_url": "https://a.example/v1", "model": "m-a",
         "api_key": "key-a-not-real"}])})
    assert inline[0]["api_key"] == "key-a-not-real"
    for bad in ("not json", "[]", '[{"name": "x"}]'):
        try:
            parse_ai_providers({"EPICS_DIGEST_AI_PROVIDERS": bad})
            raise AssertionError(f"bad provider config accepted: {bad}")
        except AiError:
            pass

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

    def probe_reply(data):
        if b"AI_PROBE" in data or PROBE_TEXT.encode() in data:
            return 200, json.dumps({"choices": [{"message": {"content":
                json.dumps({"en": "ok", "zh": "好", "ja": "よい"})}}],
                "model": "probe-model", "usage": {"total_tokens": 10}})
        return None

    def fake_ok(url, headers, data, timeout):
        pr = probe_reply(data)
        if pr: return pr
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
        assert stats == {"enabled": True, "calls": 1, "cached": 0,
                         "fallback": 0, "by_provider": {"sandbase": 1}}, stats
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
            pr = probe_reply(data)
            if pr: return pr
            calls["n"] += 1
            return 429, "Free model daily limit reached: 200/day"
        before = calls["n"]
        stats4 = enrich_digest_with_ai(d3, Path(tmp), env=env,
                                       transport=fake_daily, sleep=lambda s: None)
        assert stats4["calls"] == 1 and stats4["fallback"] == 1, stats4
        assert calls["n"] == before + 1

        # Provider chain: first provider 500s, second succeeds; the
        # thread is summarised by the second and cached provider-free.
        d5 = build_digest(items_to_messages([{
            "id": "e", "title": "SNC/Sequencer 2.2.10 released",
            "author": "W", "date": "Tue, 15 Dec 2026 14:28:19 GMT",
            "link": "https://example.invalid/5",
            "body": "Sequencer 2.2.10 is out with bug fixes.",
        }]), "2026-12-15")
        seen = []

        def fake_chain(url, headers, data, timeout):
            pr = probe_reply(data)
            if pr and not url.startswith("https://a.example/"):
                return pr
            if pr:
                return 402, "API key spending limit exceeded"
            seen.append(url)
            if url.startswith("https://a.example/"):
                # 500 is retryable: max_attempts 1 must still mean
                # exactly one call before falling through to b.
                return 500, "upstream unavailable"
            assert headers["Authorization"] == "Bearer key-b-not-real"
            return 200, json.dumps({"choices": [{"message": {
                "content": json.dumps(ai_obj)}}]})

        env5 = {"EPICS_DIGEST_AI": "providers",
                "EPICS_DIGEST_AI_PROVIDERS": json.dumps([
                    {"name": "a", "base_url": "https://a.example/v1",
                     "model": "m-a", "key_env": "A_KEY", "delay_seconds": 0,
                     "max_attempts": 1},
                    {"name": "b", "base_url": "https://b.example/v1",
                     "model": "m-b", "api_key": "key-b-not-real",
                     "delay_seconds": 0},
                    {"name": "nokey", "base_url": "https://c.example/v1",
                     "model": "m-c", "key_env": "C_KEY", "delay_seconds": 0},
                ]),
                "A_KEY": "key-a-not-real"}
        stats5 = enrich_digest_with_ai(d5, Path(tmp), env=env5,
                                       transport=fake_chain,
                                       sleep=lambda s: None)
        # Probe catches a's config error (402) up front, so the real
        # call goes straight to b: one generation call, no wasted try.
        assert stats5["calls"] == 1 and stats5["fallback"] == 0, stats5
        assert stats5["by_provider"] == {"b": 1}, stats5
        assert d5["threads"][0]["ai_status"] == "ok"
        assert d5["threads"][0]["ai"]["provider"] == "b"
        assert seen == ["https://b.example/v1/chat/completions"], seen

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
    # --- provider ping (--test-ai): one tiny call per provider ---
    def fake_ping(url, headers, data, timeout):
        assert json.loads(data)["max_tokens"] == 1024
        if url.startswith("https://a.example/"):
            return 402, "API key spending limit exceeded"
        if url.startswith("https://d.example/"):
            # Reasoning model out of budget: 200, content None.
            return 200, json.dumps({"choices": [{
                "message": {"content": None}, "finish_reason": "length"}]})
        return probe_reply(data)
    ping_env = {"EPICS_DIGEST_AI_PROVIDERS": json.dumps([
        {"name": "a", "base_url": "https://a.example/v1", "model": "m-a",
         "api_key": "key-a-not-real", "priority": 10},
        {"name": "b", "base_url": "https://b.example/v1", "model": "m-b",
         "api_key": "key-b-not-real"},
        {"name": "nokey", "base_url": "https://c.example/v1",
         "model": "m-c", "key_env": "C_KEY"},
    ])}
    assert test_ai_providers(ping_env, transport=fake_ping) == 0
    # Empty content alone is not OK: no summary could come from it.
    assert test_ai_providers(
        {"EPICS_DIGEST_AI_PROVIDERS": json.dumps([
            {"name": "d", "base_url": "https://d.example/v1",
             "model": "m-d", "api_key": "key-d-not-real"}])},
        transport=fake_ping) == 1
    assert test_ai_providers(
        {"EPICS_DIGEST_AI_PROVIDERS": "not json"},
        transport=fake_ping) == 1
    # Bad content retries the same provider; config errors do not.
    attempts = {"n": 0}
    def fake_bad_then_good(url, headers, data, timeout):
        attempts["n"] += 1
        content = "not json at all" if attempts["n"] == 1 else json.dumps(ai_obj)
        return 200, json.dumps({"choices": [{"message": {"content": content}}]})
    thread = {"thread": "t", "messages": [{"id": "x", "title": "t",
              "author": "a", "date": "Wed, 02 Dec 2026 14:48:31 GMT",
              "link": "https://example.invalid/x", "new_content": "body"}]}
    prov = {"name": "p", "base_url": "https://p.example/v1", "model": "m",
            "max_attempts": 2}
    got = call_provider(thread, prov, "k", transport=fake_bad_then_good,
                        sleep=lambda s: None)
    assert attempts["n"] == 2 and got["summary"]["zh"] == "summary-zh"
    def fake_401(url, headers, data, timeout):
        attempts["n"] += 1
        return 401, "invalid api key"
    attempts["n"] = 0
    try:
        call_provider(thread, prov, "k", transport=fake_401,
                      sleep=lambda s: None)
        raise AssertionError("401 must raise")
    except AiError as exc:
        assert exc.kind == "config" and attempts["n"] == 1, (exc.kind, attempts)
    # Paragraph breaks survive cleaning for the original-text view.
    assert new_content("para one line\nstill one\n\npara two") == \
        "para one line still one\n\npara two"
    # Retry-After: short wait is honoured, long wait fails over.
    waits = []
    seq = {"n": 0}
    def fake_429_then_ok(url, headers, data, timeout):
        seq["n"] += 1
        if seq["n"] == 1:
            return 429, "slow down", {"Retry-After": "7"}
        return 200, json.dumps({"choices": [{"message": {
            "content": json.dumps(ai_obj)}}]})
    got = call_provider(thread, prov, "k", transport=fake_429_then_ok,
                        sleep=waits.append)
    assert waits == [7.0] and got["summary"]["zh"] == "summary-zh", waits
    def fake_429_long(url, headers, data, timeout):
        seq["n"] += 1
        return 429, "slow down", {"Retry-After": "600"}
    seq["n"] = 0
    try:
        call_provider(thread, prov, "k", transport=fake_429_long,
                      sleep=lambda s: None)
        raise AssertionError("long Retry-After must fail over")
    except AiError as exc:
        assert exc.kind == "rate_limit" and seq["n"] == 1
    assert parse_retry_after({"retry-after": "3"}) == 3.0
    assert parse_retry_after({}) is None
    assert 0.5 <= jittered_backoff(0) <= 1.5
    print("all offline tests passed")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

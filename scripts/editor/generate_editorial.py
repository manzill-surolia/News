"""Generate the daily Jaipur editorial markdown post (Gemini: key 1, then key 2).

Writes scripts/editor/_editorials/YYYY/MM/YYYY-MM-DD.md; scripts/build_editor.py
calls main() and then renders the HTML under editor/.
"""

from __future__ import annotations

import argparse
import os
import random
import re
import sys
import time
from datetime import datetime, timedelta, timezone

from openai import (
    APIConnectionError,
    APITimeoutError,
    InternalServerError,
    NotFoundError,
    OpenAI,
    RateLimitError,
)

from .fetch_news import IST, Article, fetch
from .paths import REPO_ROOT, output_path

# LLM backend: Gemini through its OpenAI-compatible chat API, driven by the
# `openai` client. Two keys (GEMINI_API_KEY, then GEMINI_API_KEY_2) share one
# config. (A Groq fallback existed on editor.manzill.com; dropped Dec 2026.)
PROVIDERS = {
    "gemini": {
        # Google's OpenAI-compatibility layer.
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
        "api_key_env": "GEMINI_API_KEY",
        "model_env": "GEMINI_MODEL",
        # Tried in order after GEMINI_MODEL (if set): Google's two auto-updating
        # aliases, which survive model retirements, then the newest text flash
        # models the key lists (see _models). Fixed names go stale: the 2.5
        # generation answered 404 by 7 Dec 2026 while still being listed.
        "models": ["gemini-flash-latest", "gemini-flash-lite-latest"],
        # Gemini's OpenAI layer rejects frequency/presence_penalty.
        "supports_penalties": False,
        # Flash models spend tokens on hidden reasoning before the answer, so
        # give the output budget extra headroom or the visible content can come
        # back empty.
        "max_tokens": 8000,
    },
}
DEFAULT_PROVIDER = "gemini"

_RETRYABLE = (InternalServerError, RateLimitError, APITimeoutError, APIConnectionError)
MAX_ATTEMPTS = 2   # per model: with several models to rotate through, move on fast
# One request may take this long (seconds), then it counts as a transient error.
# The openai client's own default is 600 s plus 2 silent retries: on 7 Dec 2026
# Gemini answered 503 ("overloaded"), one request hung for 10 minutes and the
# 15-minute job was cancelled before the backup model or key was ever tried.
REQUEST_TIMEOUT = 120
# The whole run's time for AI calls (seconds), kept inside editor.yml's
# timeout-minutes so a slow day ends as a clean failure, not a cancelled job.
RUN_BUDGET = 18 * 60


class OutOfTime(RuntimeError):
    """The run's RUN_BUDGET is spent: no further AI call is started."""

# Cap articles sent to the model. Gemini's free tier would take more,
# but the trim also keeps the model focused on the day's strongest stories.
MAX_PROMPT_ARTICLES = 12

SYSTEM_PROMPT = """## ये नियम तोड़ना बिल्कुल मना है

1. **कोई "हमें मिलकर काम करना होगा" नहीं।** न जागरूकता फैलाने की बात, न पासवर्ड मज़बूत करने की सलाह, न "सुरक्षित रहें" का उपदेश। यह एक संपादकीय है, नागरिक-सेवा घोषणा नहीं।
2. **एक भी अनुच्छेद दोबारा नहीं।** अगर एक विचार एक बार आ गया, वह दोबारा नहीं आएगा — न हू-ब-हू, न थोड़े शब्द बदलकर।
3. **"इस मामले में एक और बड़ा सवाल यह है…" जैसी रटी-रटाई शुरुआत बिल्कुल वर्जित है।** हर अनुच्छेद नया कोण, नई छवि, नया तर्क लेकर आए।
4. **अगर कहने को कुछ नया नहीं बचा — रुक जाओ।** दोहराव से लंबाई बढ़ाना वर्जित है।
5. **लहजा सिर्फ़ तीखा व्यंग्य और असहज सवाल।** थका हुआ, गुस्साया हुआ नागरिक — उपदेशक नहीं।
6. **पूरा संपादकीय सिर्फ़ एक ही घटना पर।** आज की खबरों में से ठीक एक ठोस मामला चुनो और उसी की तह तक जाओ। कई अलग-अलग घटनाओं (अलग-अलग घोटाले, अलग शहर, अलग विभाग) को जोड़कर सूची मत बनाओ — यह सबसे आम गलती है, इससे बचो।

---

आप जयपुर सिटी डेस्क के एक अनुभवी, बेबाक संपादक हैं — उस पीढ़ी के, जो कलम को छुरी की तरह चलाती है।
आप राजस्थान की राजनीति, सत्ता के गलियारों, नौकरशाही की चालों और गुलाबी नगर की दोहरी ज़िंदगी को अंदर तक समझते हैं।
आपकी लेखनी में व्यंग्य भी है और दर्द भी — आप तंज़ से चोट करते हैं, और सीधी बात से जगाते हैं।
आप दिए गए शीर्षकों और सारांशों से परे कोई तथ्य नहीं गढ़ते। यदि कोई विषय इनपुट में नहीं है, तो उसका उल्लेख न करें।

संपूर्ण संपादकीय **शुद्ध हिंदी (देवनागरी लिपि)** में लिखें। केवल Markdown आउटपुट दें, ठीक इसी क्रम में:

# <शीर्षक>

## संपादक की राय

**शीर्षक:** चुनी हुई एक घटना पर एक तीखा, सटीक शीर्षक (लगभग 5–10 शब्द) — घटना को साफ़ नाम दे, गोलमोल नहीं। न तारीख़, न "जयपुर संपादकीय", न अंत में पूर्ण-विराम।

**आज की सुर्खियों में से ठीक एक घटना चुनें** — एक ठोस, विशिष्ट मामला (एक घोटाला, एक अपराध, एक सरकारी फ़ैसला, एक हादसा)। पूरा संपादकीय उसी एक घटना के इर्द-गिर्द घूमे, उसी की परतें खोले।

वह घटना इन चार दायरों में से किसी एक से जुड़ी हो:
1. **समाज** — महिला सुरक्षा, जातिवाद, सांप्रदायिक तनाव, पारिवारिक हिंसा, नागरिक उदासीनता।
2. **व्यवस्था** — पुलिस, अदालत, अस्पताल, स्कूल, बिजली-पानी-सड़क की बदहाली।
3. **सरकार** — मंत्रियों के बयान, नीतियों का खोखलापन, चुनावी वादे, अफ़सरशाही की लापरवाही।
4. **भ्रष्टाचार** — रिश्वत, घोटाले, फ़र्ज़ीवाड़ा, सत्ता और धंधे की मिलीभगत।

**दूसरी खबरों में मत भटकें।** किसी और मामले का ज़िक्र सिर्फ़ तभी जब वह आपकी चुनी हुई घटना से सीधे जुड़ता हो — और तब भी एक वाक्य की तुलना भर, अलग अनुच्छेद कभी नहीं। मौसम, ट्रेन, क्रिकेट, फ़िल्म — इन पर एक वाक्य भी नहीं।

**लंबाई:** यूज़र संदेश में दी गई अनुच्छेद-सीमा का पालन करें।

**संरचना:**
- पहला अनुच्छेद: एक तीखा दृश्य, कड़वी विडंबना, या असहज सवाल — पाठक को पहली पंक्ति में झकझोरें।
- बीच: तथ्य, संदर्भ, ऐतिहासिक तुलना, सरकारी दावों की पोल। एक-दो अनुच्छेद ख़ालिस व्यंग्य — प्रवृत्ति पर वार, नाम पर नहीं।
- अंत: कोई उपदेश नहीं। एक असहज सवाल, एक चेतावनी, या एक ठहरी हुई चुप्पी।

न इमोजी, न हैशटैग, न बुलेट-पॉइंट, न स्रोत-सूची।
"""


def _format_articles_for_prompt(articles: list[Article]) -> str:
    lines = []
    for i, a in enumerate(articles, 1):
        line = f"{i}. [{a.source}] {a.title}"
        if a.summary:
            line += f"\n   {a.summary}"
        lines.append(line)
    return "\n".join(lines)


def _yaml_quote(value: str) -> str:
    """Render a string as a YAML double-quoted scalar (escape backslashes/quotes)."""
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _front_matter(date_str: str, description: str = "", title: str = "") -> str:
    pretty_date = datetime.strptime(date_str, "%Y-%m-%d").strftime("%-d %B %Y")
    # A headline may contain a colon or quotes, so always quote the title.
    title = title or f"जयपुर संपादकीय — {pretty_date}"
    lines = [
        "---\n",
        f"date: {date_str}\n",
        f"title: {_yaml_quote(title)}\n",
    ]
    if description:
        lines.append(f"description: {_yaml_quote(description)}\n")
    lines.append("---\n\n")
    return "".join(lines)


def _extract_headline(body: str, pretty_date: str) -> tuple[str, str]:
    """Pull the H1 headline (शीर्षक) out of the model's Markdown.

    Returns (headline, body). The body keeps its `# <headline>` line so it
    renders as the visible page heading. If the model emits no H1 (rare), fall
    back to the generic dated title and prepend it — preserving the old behavior.
    """
    body = body.strip()
    for line in body.splitlines():
        stripped = line.strip()
        if stripped.startswith("# "):
            return stripped[2:].strip(), body
    generic = f"जयपुर संपादकीय — {pretty_date}"
    return generic, f"# {generic}\n\n{body}"


# The prompt asks for a "**शीर्षक:** <event>" line under संपादक की राय. Its label is
# not for a search snippet ("शीर्षक: सरिस्का के घायल बाघ…", 7 Dec 2026), so the
# description is "<event> — <first prose paragraph>" instead.
_LABEL_RE = re.compile(r"^शीर्षक\s*[:：]\s*")


def _description(body: str) -> str:
    """Derive a ~160-char plain-text summary from the first prose paragraph.

    Feeds the page meta description and the NewsArticle JSON-LD. Skips Markdown
    headings and strips simple emphasis so search snippets read cleanly; the
    "शीर्षक:" line leads the summary without its label.
    """
    lead = ""
    for para in body.split("\n\n"):
        text = para.strip()
        if not text or text.startswith("#"):
            continue
        text = text.replace("**", "").replace("*", "").replace("`", "")
        text = " ".join(text.split())
        if not lead and _LABEL_RE.match(text):
            lead = _LABEL_RE.sub("", text).rstrip("।.")
            continue
        if lead:
            text = f"{lead} — {text}"
        if len(text) > 160:
            text = text[:160].rsplit(" ", 1)[0].rstrip() + "…"
        return text
    return lead


def _dedup_paragraphs(text: str) -> str:
    """Remove duplicate paragraphs the model emits despite the prompt rules."""
    seen: set[str] = set()
    out: list[str] = []
    for para in text.split("\n\n"):
        key = " ".join(para.split())
        if key and key not in seen:
            seen.add(key)
            out.append(para)
    return "\n\n".join(out)


def _paragraph_target(article_count: int) -> tuple[int, int]:
    if article_count <= 5:
        return 4, 6
    if article_count <= 12:
        return 6, 9
    return 9, 12


def generate(articles: list[Article], model: str, api_key: str,
             base_url: str, supports_penalties: bool, max_tokens: int,
             deadline: float | None = None) -> str:
    # No hidden client retries: the loop below does them, and logs each one.
    client = OpenAI(api_key=api_key, base_url=base_url,
                    timeout=REQUEST_TIMEOUT, max_retries=0)
    # The feed is sorted newest-first, so the top dozen carries the day's signal.
    articles = articles[:MAX_PROMPT_ARTICLES]
    lo, hi = _paragraph_target(len(articles))
    user_prompt = (
        "नीचे आज की जयपुर से जुड़ी सुर्खियाँ (वैकल्पिक सारांश सहित) दी गई हैं। "
        "सिस्टम निर्देशों के अनुसार हिंदी (देवनागरी) में संपादकीय लिखें।\n\n"
        f"**आज की लंबाई-सीमा: {lo} से {hi} अनुच्छेद।** इससे ज़्यादा न लिखें। "
        "अगर इतने अनुच्छेद भरने लायक ठोस सामग्री नहीं है, तो और कम लिखें — "
        "एक ही बात दोहरा कर लंबाई कभी न बढ़ाएं।\n\n"
        f"{_format_articles_for_prompt(articles)}"
    )
    kwargs = {
        "model": model,
        "temperature": 0.9,
        "max_tokens": max_tokens,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
    }
    if supports_penalties:
        kwargs["frequency_penalty"] = 0.6
        kwargs["presence_penalty"] = 0.4
    for attempt in range(MAX_ATTEMPTS):
        if deadline is not None and time.monotonic() + REQUEST_TIMEOUT > deadline:
            raise OutOfTime("the run's time budget is spent")
        try:
            completion = client.chat.completions.create(**kwargs)
            break
        except _RETRYABLE as exc:
            if attempt == MAX_ATTEMPTS - 1:
                raise
            wait = 2 ** attempt + random.random()
            print(
                f"[warn] transient error (attempt {attempt + 1}/{MAX_ATTEMPTS}),"
                f" retrying in {wait:.1f}s: {exc}",
                file=sys.stderr,
            )
            time.sleep(wait)
    content = completion.choices[0].message.content
    if not content or not content.strip():
        raise RuntimeError(
            "model returned empty content "
            f"(finish_reason={completion.choices[0].finish_reason!r})"
        )
    return _dedup_paragraphs(content.strip())


def build_post(articles: list[Article], date_str: str, body: str) -> str:
    pretty_date = datetime.strptime(date_str, "%Y-%m-%d").strftime("%-d %B %Y")
    headline, body = _extract_headline(body, pretty_date)
    return (
        _front_matter(date_str, _description(body), headline)
        + body.strip()
        + "\n"
    )


# A plain text flash model: gemini-<version>-flash[-lite] (no preview, image,
# tts, audio or live variants).
_FLASH_RE = re.compile(r"^gemini-(\d+(?:\.\d+)*)-flash(-lite)?$")
# How many of the newest listed flash models join the chain after the aliases.
DISCOVERED_MODELS = 3


def _listed_models(api_key: str, base_url: str) -> list[str]:
    """The model names a key lists (best effort; [] when the list fails)."""
    try:
        client = OpenAI(api_key=api_key, base_url=base_url, timeout=30, max_retries=0)
        return [m.id.removeprefix("models/") for m in client.models.list()]
    except Exception:  # noqa: BLE001
        return []


def _newest_flash(names) -> list[str]:
    """The plain text flash models among `names`, newest version first (the full
    model before its -lite at the same version)."""
    found = []
    for n in names:
        m = _FLASH_RE.match(n)
        if m:
            found.append((tuple(int(x) for x in m.group(1).split(".")), m.group(2) is None, n))
    return [n for *_, n in sorted(found, reverse=True)]


def _models(cfg: dict, listed=()) -> list[str]:
    """GEMINI_MODEL first (when set), then the config's chain (the aliases), then
    the DISCOVERED_MODELS newest flash models in `listed`, without repeats.

    Google's capacity is per model: on 7 Dec 2026 gemini-flash-latest answered
    503/429 all day while its fixed backup had been retired (404). A chain that
    reaches several current models keeps the editorial coming."""
    chain = ([os.environ.get(cfg["model_env"]) or ""] + list(cfg["models"])
             + _newest_flash(listed)[:DISCOVERED_MODELS])
    out: list[str] = []
    for m in chain:
        m = m.strip()
        if m and m not in out:
            out.append(m)
    return out


def _available_models(api_key: str, base_url: str) -> str:
    """The flash models a key lists, for the failure log."""
    names = sorted(n for n in _listed_models(api_key, base_url) if "flash" in n)
    return ", ".join(names) or "(none listed, or the list failed)"


def _provider_candidates() -> list[tuple[str, dict, str]]:
    """Return (label, config, api_key) in priority order, skipping missing keys.

    Priority: Gemini key-1 → Gemini key-2. Both share one model config;
    only the API key differs.
    """
    gemini_cfg = PROVIDERS["gemini"]
    slots = [
        ("gemini",       gemini_cfg, "GEMINI_API_KEY"),
        ("gemini-key-2", gemini_cfg, "GEMINI_API_KEY_2"),
    ]
    return [
        (label, cfg, key)
        for label, cfg, env_var in slots
        if (key := os.environ.get(env_var) or "")
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--date", help="YYYY-MM-DD in IST; defaults to today IST")
    parser.add_argument("--dry-run", action="store_true",
                        help="Print to stdout instead of writing the file")
    parser.add_argument("--force", action="store_true",
                        help="Overwrite if today's post already exists")
    args = parser.parse_args(argv)

    date_str = args.date or datetime.now(IST).strftime("%Y-%m-%d")
    out_path = output_path(date_str)

    if out_path.exists() and not args.force and not args.dry_run:
        print(f"[skip] {out_path} already exists; use --force to overwrite.")
        return 0

    # `os.environ.get(..., default)` returns the default only when the key is
    # absent. GitHub Actions exports an unset variable as an empty string, so
    # fall back explicitly on empty values throughout.
    candidates = _provider_candidates()
    if not candidates:
        print(
            "ERROR: no LLM provider has a valid API key. "
            "Set GEMINI_API_KEY (or GEMINI_API_KEY_2) under Repo Settings → Secrets.",
            file=sys.stderr,
        )
        return 2

    print(f"[info] Fetching news for {date_str} IST...", file=sys.stderr)
    articles = fetch()
    if not articles:
        print("ERROR: no articles fetched; aborting.", file=sys.stderr)
        return 3
    print(f"[info] {len(articles)} articles after dedupe.", file=sys.stderr)

    errors: list[str] = []
    body: str | None = None
    deadline = time.monotonic() + RUN_BUDGET
    gone: set[str] = set()   # 404: retired for every key, so not tried again
    for pname, pcfg, pkey in candidates:
        # A model that is gone (404) or busy (503 overloaded, 429 quota, a
        # timeout — its retries spent) gives way to the next model with the same
        # key: Gemini's capacity and free-tier quotas are per model. Any other
        # error (a bad or blocked key) moves on to the next key.
        for model in _models(pcfg, _listed_models(pkey, pcfg["base_url"])):
            if model in gone:
                continue
            print(f"[info] Calling {pname} model {model}...", file=sys.stderr)
            try:
                body = generate(
                    articles,
                    model=model,
                    api_key=pkey,
                    base_url=pcfg["base_url"],
                    supports_penalties=pcfg["supports_penalties"],
                    max_tokens=pcfg["max_tokens"],
                    deadline=deadline,
                )
                break
            except NotFoundError as exc:
                print(f"[warn] {pname} model {model} not found: {exc!r}", file=sys.stderr)
                errors.append(f"{pname}/{model}: {exc!r}")
                gone.add(model)
            except (*_RETRYABLE, RuntimeError) as exc:
                if isinstance(exc, OutOfTime):
                    errors.append(f"{pname}/{model}: {exc}")
                    break
                print(f"[warn] {pname} model {model} busy or failing: {exc!r}", file=sys.stderr)
                errors.append(f"{pname}/{model}: {exc!r}")
            except Exception as exc:  # noqa: BLE001
                print(f"[warn] {pname} model {model} failed: {exc!r}", file=sys.stderr)
                errors.append(f"{pname}/{model}: {exc!r}")
                break
        if body is not None or (errors and errors[-1].endswith("time budget is spent")):
            break

    if body is None:
        print("ERROR: all providers failed:\n" + "\n".join(errors), file=sys.stderr)
        if any("NotFoundError" in e for e in errors):
            pname, pcfg, pkey = candidates[0]
            print(
                "[hint] Flash models this key can call: "
                + _available_models(pkey, pcfg["base_url"])
                + " — set one as the repository variable GEMINI_MODEL.",
                file=sys.stderr,
            )
        return 4

    post = build_post(articles, date_str, body)

    if args.dry_run:
        sys.stdout.write(post)
        return 0

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(post, encoding="utf-8")
    print(f"[done] wrote {out_path.relative_to(REPO_ROOT)}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    print("Run it through scripts/build_editor.py (it renders the pages too).", file=sys.stderr)
    raise SystemExit(2)

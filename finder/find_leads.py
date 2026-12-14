"""Daily finder for people who publicly asked for a freelance developer.

Sources (all public, free, no login):
  - Hacker News monthly "Freelancer? Seeking freelancer?" thread (SEEKING FREELANCER posts)
  - Hacker News monthly "Who is hiring?" thread (remote contract / freelance posts)
  - Remotive public API (freelance / contract / part-time remote software jobs)
  - Jobicy public API (contract / part-time / freelance remote engineering jobs)

For every new match it writes a short reply in your name with your page link,
then sends you a digest by Telegram and/or email. Nothing is ever sent to the
client by this script: you read the digest and tap to send each reply yourself.

Standard library only, so it runs anywhere with Python 3.9+.
"""
from __future__ import annotations

import html
import json
import os
import re
import smtplib
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path

HERE = Path(__file__).resolve().parent
CONFIG = json.loads((HERE / "config.json").read_text())
SEEN_FILE = HERE / "seen.json"
UA = "client-reach-lead-finder/1.0 (personal job alerts)"

HN_SEARCH = "https://hn.algolia.com/api/v1/search"
HN_SEARCH_DATE = "https://hn.algolia.com/api/v1/search_by_date"
REMOTIVE = "https://remotive.com/api/remote-jobs?category=software-dev"
JOBICY = "https://jobicy.com/api/jobs?count=100&industry=engineering"


# ---------------------------------------------------------------- helpers
def get_json(url: str, retries: int = 2):
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as e:  # network errors, 429, bad JSON
            if attempt == retries:
                print(f"  ! could not read {url.split('?')[0]}: {e}", file=sys.stderr)
                return None
            time.sleep(3 * (attempt + 1))


def clean_text(raw: str) -> str:
    """HTML from HN or job boards -> plain text."""
    t = raw or ""
    t = re.sub(r"<\s*(p|br|li|/li|div|/div|h\d|/h\d)[^>]*>", "\n", t, flags=re.I)
    t = re.sub(r"<[^>]+>", "", t)
    t = html.unescape(t)
    t = re.sub(r"[ \t]+", " ", t)
    t = re.sub(r"\n\s*\n+", "\n", t)
    return t.strip()


EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def find_email(text: str) -> str | None:
    t = text
    # common obfuscations: name [at] domain [dot] com, name (at) domain dot com
    t = re.sub(r"\s*[\[\(\{<]\s*at\s*[\]\)\}>]\s*", "@", t, flags=re.I)
    t = re.sub(r"\s*[\[\(\{<]\s*dot\s*[\]\)\}>]\s*", ".", t, flags=re.I)
    t = re.sub(r"(\w)\s+at\s+(\w[\w-]*)\s+dot\s+(\w+)", r"\1@\2.\3", t, flags=re.I)
    m = EMAIL_RE.search(t)
    if not m:
        return None
    email = m.group(0).rstrip(".")
    if email.lower().endswith((".png", ".jpg", ".gif")):
        return None
    return email


def _hits(text: str, words: list[str]) -> list[str]:
    low = " " + text.lower() + " "
    return [kw for kw in words
            if re.search(r"(?<![a-z0-9])" + re.escape(kw.lower()) + r"(?![a-z0-9])", low)]


def skill_hits(text: str) -> list[str]:
    """Every skill of yours the post mentions, core skills first."""
    core = _hits(text, CONFIG["core_skills"])
    return core + [k for k in _hits(text, CONFIG["extra_skills"]) if k not in core]


def has_core(text: str) -> bool:
    return bool(_hits(text, CONFIG["core_skills"]))


def blocked(text: str) -> bool:
    low = text.lower()
    return any(re.search(p, low) for p in CONFIG["exclude_patterns"])


def parse_time(value) -> float | None:
    """Unix seconds from an epoch number or an ISO date like 2026-12-10T08:00:00."""
    if value in (None, ""):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    v = str(value).strip().replace("Z", "+00:00").replace(" ", "T", 1)
    try:
        dt = datetime.fromisoformat(v)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.timestamp()


def too_old(posted: float | None) -> bool:
    """Skip posts older than max_age_days. Posts with no date are kept."""
    if posted is None:
        return False
    return time.time() - posted > CONFIG.get("max_age_days", 3) * 86400


def age_text(posted: float | None) -> str:
    if posted is None:
        return ""
    hours = max(0, int((time.time() - posted) // 3600))
    if hours < 1:
        return "posted just now"
    if hours < 24:
        return f"posted {hours} hour{'s' if hours != 1 else ''} ago"
    days = hours // 24
    return f"posted {days} day{'s' if days != 1 else ''} ago"


def first_line(text: str, n: int = 140) -> str:
    line = text.split("\n", 1)[0].strip()
    return line if len(line) <= n else line[: n - 1].rstrip() + "…"


# ---------------------------------------------------------------- reply drafts
def email_reply(skills: list[str], source: str, name: str | None = None) -> tuple[str, str]:
    me = CONFIG["me"]
    need = ", ".join(skills[:3]) if skills else "development"
    subject = f"Re: your post on {source}"
    body = (
        f"Hi {name or 'there'},\n\n"
        f"I saw your post on {source} and I can help with the {need} work. "
        f"{me['pitch']}\n\n"
        f"My work and a WhatsApp chat button are here: {me['page']}\n\n"
        "If you share a little more about the scope and your deadline, "
        "I'll send you a fixed quote.\n\n"
        f"{me['first_name']}"
    )
    return subject, body


def apply_note(skills: list[str], company: str) -> str:
    me = CONFIG["me"]
    need = ", ".join(skills[:3]) if skills else "this role"
    return (
        f"Hi {company} team,\n\n"
        f"I'm applying for this contract role. I work with {need}, and {me['pitch_lower']}\n\n"
        f"My work is here: {me['page']}\n\n"
        f"{me['first_name']}"
    )


def mail_link(to: str, subject: str, body: str) -> str:
    """https link that opens the user's email app with the reply filled in
    (Telegram buttons can't open mailto: directly, so it goes through reply.html
    on the user's own GitHub Pages site)."""
    q = urllib.parse.urlencode({"to": to, "s": subject, "b": body}, quote_via=urllib.parse.quote)
    return CONFIG["me"]["page"].rstrip("/") + "/reply.html?" + q


# ---------------------------------------------------------------- sources
def latest_hn_story(title: str, hits=None):
    """Newest monthly thread whose title starts with `title`, e.g.
    'Ask HN: Who is hiring?' or 'Ask HN: Freelancer? Seeking freelancer?'.
    If two people posted that month's thread, take the busier one."""
    if hits is None:
        q = urllib.parse.quote('"' + title.replace("Ask HN: ", "") + '"')
        data = get_json(f"{HN_SEARCH_DATE}?tags=story&query={q}&hitsPerPage=20")
        hits = (data or {}).get("hits", [])
    hits = [h for h in hits if (h.get("title") or "").lower().startswith(title.lower())]
    if not hits:
        return None
    newest = max(h.get("created_at_i", 0) for h in hits)
    month = [h for h in hits if newest - h.get("created_at_i", 0) < 20 * 86400]
    return max(month, key=lambda h: (h.get("num_comments") or 0, h.get("created_at_i", 0)))


def hn_top_comments(story_id: str):
    out, page = [], 0
    while True:
        data = get_json(f"{HN_SEARCH}?tags=comment,story_{story_id}&hitsPerPage=1000&page={page}")
        if not data:
            break
        for h in data.get("hits", []):
            if str(h.get("parent_id")) == str(story_id):
                out.append(h)
        page += 1
        if page >= data.get("nbPages", 1):
            break
    return out


def hn_freelancer_leads(comments=None):
    """'SEEKING FREELANCER' posts in the monthly freelancer thread."""
    if comments is None:
        story = latest_hn_story("Ask HN: Freelancer? Seeking freelancer?")
        if not story:
            return []
        comments = hn_top_comments(story["objectID"])
    leads = []
    for c in comments:
        text = clean_text(c.get("comment_text", ""))
        posted = parse_time(c.get("created_at_i"))
        if too_old(posted):
            continue
        head = text[:200].upper()
        if "SEEKING FREELANCER" not in head or head.lstrip().startswith("SEEKING WORK"):
            continue
        skills = skill_hits(text)
        if not skills or blocked(text):
            continue
        url = f"https://news.ycombinator.com/item?id={c['objectID']}"
        email = find_email(text)
        lead = {
            "id": f"hn:{c['objectID']}",
            "posted": posted,
            "source": "Hacker News",
            "title": first_line(text),
            "url": url,
            "skills": skills,
            "email": email,
        }
        subject, body = email_reply(skills, "Hacker News", c.get("author"))
        lead["reply_subject"], lead["reply_body"] = subject, body
        if email:
            lead["reply_link"] = mail_link(email, subject, body)
        leads.append(lead)
    return leads


def hn_hiring_leads(comments=None):
    """Remote contract / freelance posts in the monthly 'Who is hiring?' thread."""
    if comments is None:
        story = latest_hn_story("Ask HN: Who is hiring?")
        if not story:
            return []
        comments = hn_top_comments(story["objectID"])
    leads = []
    for c in comments:
        text = clean_text(c.get("comment_text", ""))
        posted = parse_time(c.get("created_at_i"))
        if too_old(posted):
            continue
        head = text[:400].lower()
        if not re.search(r"contract|freelance|part[- ]time", head):
            continue
        if not re.search(r"remote", head) or re.search(r"no remote|onsite only|on-site only", head):
            continue
        skills = skill_hits(text)
        if not has_core(text) or blocked(text):
            continue
        email = find_email(text)
        subject, body = email_reply(skills, "Hacker News", c.get("author"))
        lead = {
            "id": f"hn:{c['objectID']}",
            "posted": posted,
            "source": "Hacker News (Who is hiring)",
            "title": first_line(text),
            "url": f"https://news.ycombinator.com/item?id={c['objectID']}",
            "skills": skills,
            "email": email,
            "reply_subject": subject,
            "reply_body": body,
        }
        if email:
            lead["reply_link"] = mail_link(email, subject, body)
        leads.append(lead)
    return leads


def geo_ok(geo: str) -> bool:
    g = (geo or "").lower()
    if not g:
        return True
    return any(w in g for w in CONFIG["ok_locations"])


def remotive_leads(data=None):
    if data is None:
        data = get_json(REMOTIVE)
    if not data:
        return []
    leads = []
    for j in data.get("jobs", []):
        if (j.get("job_type") or "").lower() not in ("freelance", "contract", "part_time"):
            continue
        if not geo_ok(j.get("candidate_required_location", "")):
            continue
        posted = parse_time(j.get("publication_date"))
        if too_old(posted):
            continue
        text = (j.get("title") or "") + "\n" + clean_text(j.get("description", ""))
        skills = skill_hits(text)
        if not has_core(text) or blocked(text):
            continue
        company = j.get("company_name") or "hiring"
        leads.append({
            "id": f"remotive:{j.get('id')}",
            "posted": posted,
            "source": "Remotive",
            "title": f"{j.get('title')} at {company} ({j.get('job_type')}, {j.get('candidate_required_location') or 'anywhere'})",
            "url": j.get("url"),
            "skills": skills,
            "email": None,
            "apply_note": apply_note(skills, company),
        })
    return leads


def jobicy_leads(data=None):
    if data is None:
        data = get_json(JOBICY)
    if not data:
        return []
    leads = []
    for j in data.get("jobs", []):
        types = [t.lower() for t in (j.get("jobTypeSlugs") or j.get("jobType") or [])]
        if not any(t in ("contract", "part-time", "freelance", "temporary") for t in types):
            continue
        if not geo_ok(j.get("jobGeo", "")):
            continue
        posted = parse_time(j.get("pubDate"))
        if too_old(posted):
            continue
        text = (j.get("jobTitle") or "") + "\n" + clean_text(j.get("jobDescription") or j.get("jobExcerpt") or "")
        skills = skill_hits(text)
        if not has_core(text) or blocked(text):
            continue
        company = j.get("companyName") or "hiring"
        leads.append({
            "id": f"jobicy:{j.get('id')}",
            "posted": posted,
            "source": "Jobicy",
            "title": f"{j.get('jobTitle')} at {company} ({', '.join(types)}, {j.get('jobGeo') or 'anywhere'})",
            "url": j.get("url"),
            "skills": skills,
            "email": None,
            "apply_note": apply_note(skills, company),
        })
    return leads


# ---------------------------------------------------------------- state
def load_seen() -> list[str]:
    try:
        return json.loads(SEEN_FILE.read_text())
    except Exception:
        return []


def save_seen(seen: list[str]) -> None:
    SEEN_FILE.write_text(json.dumps(seen[-3000:], indent=0) + "\n")


# ---------------------------------------------------------------- delivery
def telegram_send(token: str, chat_id: str, text: str, buttons=None) -> bool:
    payload = {"chat_id": chat_id, "text": text, "parse_mode": "HTML", "disable_web_page_preview": True}
    if buttons:
        payload["reply_markup"] = json.dumps({"inline_keyboard": [buttons]})
    data = urllib.parse.urlencode(payload).encode()
    req = urllib.request.Request(f"https://api.telegram.org/bot{token}/sendMessage", data=data,
                                 headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read()).get("ok", False)
    except Exception as e:
        print(f"  ! Telegram send failed: {e}", file=sys.stderr)
        return False


def telegram_message(lead: dict) -> tuple[str, list]:
    e = html.escape
    lines = [f"<b>{e(lead['source'])}</b>: {e(lead['title'])}",
             f"Matches: {e(', '.join(lead['skills'][:5]))}"
             + (f" · {age_text(lead.get('posted'))}" if lead.get("posted") else "")]
    buttons = [{"text": "Open post", "url": lead["url"]}]
    if lead.get("reply_link"):
        lines.append(f"Email: {e(lead['email'])}. Tap Reply to open your email with the message ready.")
        buttons.insert(0, {"text": "Reply by email", "url": lead["reply_link"]})
    elif lead.get("apply_note"):
        lines.append("Apply on the post. Note to paste (tap to copy):")
        lines.append(f"<code>{e(lead['apply_note'])}</code>")
    else:
        lines.append("No email in the post. Reply on the post with (tap to copy):")
        lines.append(f"<code>{e(lead['reply_body'])}</code>")
    return "\n".join(lines), buttons


def email_digest(leads: list[dict]) -> str:
    e = html.escape
    parts = [f"<p>{len(leads)} new posts from people looking for a developer.</p>"]
    for l in leads:
        parts.append("<hr>")
        parts.append(f"<p><b>{e(l['source'])}</b>: {e(l['title'])}<br>Matches: {e(', '.join(l['skills'][:5]))}"
                     + (f" · {e(age_text(l.get('posted')))}" if l.get("posted") else "") + "</p>")
        if l.get("email"):
            mailto = "mailto:" + l["email"] + "?" + urllib.parse.urlencode(
                {"subject": l["reply_subject"], "body": l["reply_body"]}, quote_via=urllib.parse.quote)
            parts.append(f'<p><a href="{e(mailto)}">Reply by email to {e(l["email"])}</a> · <a href="{e(l["url"])}">Open post</a></p>')
        else:
            note = l.get("apply_note") or l.get("reply_body")
            parts.append(f'<p><a href="{e(l["url"])}">Open post</a>. Note to paste:</p><pre style="white-space:pre-wrap">{e(note)}</pre>')
    return "\n".join(parts)


def gmail_send(address: str, app_password: str, subject: str, html_body: str) -> bool:
    msg = MIMEMultipart("alternative")
    msg["Subject"], msg["From"], msg["To"] = subject, address, address
    msg.attach(MIMEText(html_body, "html", "utf-8"))
    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as s:
            s.login(address, app_password)
            s.sendmail(address, [address], msg.as_string())
        return True
    except Exception as e:
        print(f"  ! Email send failed: {e}", file=sys.stderr)
        return False


# ---------------------------------------------------------------- main
def collect() -> list[dict]:
    leads = []
    for name, fn in (("HN freelancer thread", hn_freelancer_leads),
                     ("HN who is hiring", hn_hiring_leads),
                     ("Remotive", remotive_leads),
                     ("Jobicy", jobicy_leads)):
        found = fn()
        print(f"{name}: {len(found)} matching posts")
        leads.extend(found)
    return leads


def main() -> int:
    seen = load_seen()
    seen_set = set(seen)
    all_leads = collect()
    new = [l for l in all_leads if l["id"] not in seen_set]
    # emails first: those are one tap to answer
    new.sort(key=lambda l: (l.get("email") is None, -(l.get("posted") or 0)))
    new = new[: CONFIG.get("max_per_run", 15)]
    print(f"New since last run: {len(new)}")

    tg_token, tg_chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    gm_addr, gm_pass = os.environ.get("GMAIL_ADDRESS"), os.environ.get("GMAIL_APP_PASSWORD")
    if not (tg_token and tg_chat) and not (gm_addr and gm_pass):
        print("No Telegram or Gmail secrets set, so nothing was sent. Leads found:")
        for l in new:
            print(f"- [{l['source']}] {l['title']} -> {l['url']}")
        return 0

    delivered = False
    if new and tg_token and tg_chat:
        telegram_send(tg_token, tg_chat, f"<b>{len(new)} new people looking for a developer</b>")
        ok = all(telegram_send(tg_token, tg_chat, *telegram_message(l)) for l in new)
        delivered = delivered or ok
    if new and gm_addr and gm_pass:
        ok = gmail_send(gm_addr, gm_pass, f"{len(new)} new people looking for a developer", email_digest(new))
        delivered = delivered or ok

    if new and delivered:
        save_seen(seen + [l["id"] for l in new])
    elif not new:
        print("Nothing new today.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

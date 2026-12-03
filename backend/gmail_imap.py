"""Read Gmail over IMAP (read-only)."""
import imaplib
import re
from datetime import datetime, timedelta, timezone
from email import message_from_bytes
from email.header import decode_header, make_header
from email.utils import parsedate_to_datetime

import config

HOST = "imap.gmail.com"

# Cheap pre-filter so we only spend Gemini quota on likely job mail.
JOB_KEYWORDS = re.compile(
    r"applic|apply|applied|interview|assessment|coding test|hackerrank|codility|"
    r"offer|candidate|recruit|hiring|position|vacancy|role|career|job|resume|"
    r"\bcv\b|unfortunately|next steps|shortlist|talent|screening|follow.?up",
    re.I,
)


# Senders that are never application mail (alerts, newsletters, social). Saves Gemini quota.
# Note: jobs-noreply@linkedin.com ("your application was sent") is intentionally NOT listed.
NOISE_SENDERS = re.compile(
    r"jobalerts-noreply@linkedin|newsletters?-noreply@linkedin|invitations@linkedin|"
    r"messages-noreply@linkedin|updates-noreply@linkedin|@duolingo|accounts\.google\.com|"
    r"noreply-accounts@google|\bvia LinkedIn\b",
    re.I,
)

# OTP / verification / password mails are never application progress.
OTP_SUBJECT = re.compile(
    r"\botp\b|one[- ]time (password|passcode|code)|verification code|verify your|"
    r"confirm your (email|account)|security code|password reset|reset your password|"
    r"activate your account",
    re.I,
)


def _decode(value: str | None) -> str:
    if not value:
        return ""
    try:
        return str(make_header(decode_header(value)))
    except Exception:
        return value


def _body(msg) -> str:
    text, html = "", ""
    for part in msg.walk():
        if part.get_content_maintype() != "text":
            continue
        if "attachment" in str(part.get("Content-Disposition", "")):
            continue
        try:
            payload = part.get_payload(decode=True) or b""
            s = payload.decode(part.get_content_charset() or "utf-8", errors="replace")
        except Exception:
            continue
        if part.get_content_type() == "text/plain":
            text += s
        elif part.get_content_type() == "text/html":
            html += s
    if not text and html:
        text = re.sub(r"<(script|style).*?</\1>", " ", html, flags=re.S | re.I)
        text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def connect() -> imaplib.IMAP4_SSL:
    user, pwd = config.get("GMAIL_ADDRESS"), config.get("GMAIL_APP_PASSWORD")
    if not user or not pwd:
        raise RuntimeError("GMAIL_ADDRESS / GMAIL_APP_PASSWORD not set")
    m = imaplib.IMAP4_SSL(HOST)
    m.login(user, pwd.replace(" ", ""))
    m.select('"[Gmail]/All Mail"', readonly=True)
    return m


def _msgid(raw_header: bytes) -> str:
    msg = message_from_bytes(raw_header)
    return (msg.get("Message-ID") or "").strip()


def list_recent(m: imaplib.IMAP4_SSL, days: int) -> list[tuple[bytes, str]]:
    """Return [(uid, message_id)] for mail in the last `days` days (excluding sent/drafts)."""
    since = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%d-%b-%Y")
    typ, data = m.uid("search", None, f"SINCE {since}")
    if typ != "OK" or not data or not data[0]:
        return []
    uids = data[0].split()
    out = []
    for i in range(0, len(uids), 200):
        chunk = b",".join(uids[i : i + 200])
        typ, resp = m.uid("fetch", chunk, "(BODY.PEEK[HEADER.FIELDS (MESSAGE-ID)])")
        if typ != "OK":
            continue
        for item in resp:
            if isinstance(item, tuple):
                uid = re.search(rb"UID (\d+)", item[0])
                mid = _msgid(item[1])
                if uid and mid:
                    out.append((uid.group(1), mid))
    return out


def fetch_email(m: imaplib.IMAP4_SSL, uid: bytes, message_id: str) -> dict | None:
    typ, resp = m.uid("fetch", uid, "(BODY.PEEK[])")
    if typ != "OK" or not resp or not isinstance(resp[0], tuple):
        return None
    msg = message_from_bytes(resp[0][1])
    try:
        received = parsedate_to_datetime(msg.get("Date"))
        if received.tzinfo is None:
            received = received.replace(tzinfo=timezone.utc)
    except Exception:
        received = datetime.now(timezone.utc)
    me = config.get("GMAIL_ADDRESS").lower()
    sender = _decode(msg.get("From"))
    return {
        "message_id": message_id,
        "received_at": received,
        "sender": sender,
        "subject": _decode(msg.get("Subject")),
        "body": _body(msg)[:4000],
        "from_me": me in sender.lower(),
    }


def looks_job_related(e: dict) -> bool:
    if NOISE_SENDERS.search(e["sender"]):
        return False
    if OTP_SUBJECT.search(e["subject"]):
        return False
    return bool(JOB_KEYWORDS.search(f"{e['subject']} {e['body'][:1500]}"))

"""Fetch new mail, analyse it once, store in Supabase."""
import time

import analyzer
import config
import db
import gmail_imap

# Free tier is rate limited (~10-15 requests/min); stay under it.
GEMINI_DELAY_SECONDS = 5


def run_sync(progress=None, force: bool = False, days: int | None = None) -> dict:
    """Returns counts. `progress(msg)` is an optional callback.

    force=True re-analyses every email in the window and overwrites stored rows.
    """
    say = progress or (lambda _m: None)
    days = days or config.get_int("LOOKBACK_DAYS", 28)
    cap = 10**6 if force else config.get_int("MAX_ANALYZE_PER_SYNC", 40)
    save = db.upsert_email if force else db.save_email
    stats = {"scanned": 0, "new": 0, "analyzed": 0, "skipped_filter": 0, "errors": 0, "deferred": 0}

    db.init_db()
    m = gmail_imap.connect()
    try:
        say("Listing recent emails...")
        listing = gmail_imap.list_recent(m, days)
        stats["scanned"] = len(listing)
        known = set() if force else db.known_ids([mid for _, mid in listing])
        # Newest first: recent applications matter most if the quota cap defers the rest.
        todo = [(u, mid) for u, mid in reversed(listing) if mid not in known]
        stats["new"] = len(todo)

        used = 0
        for i, (uid, mid) in enumerate(todo, 1):
            say(f"Processing {i}/{len(todo)}")
            email = gmail_imap.fetch_email(m, uid, mid)
            if not email:
                continue
            base = {
                "message_id": mid,
                "received_at": email["received_at"],
                "sender": email["sender"],
                "subject": email["subject"],
                "is_job": False,
                "company": None,
                "role": None,
                "status": None,
                "summary": None,
            }
            if email["from_me"] or not gmail_imap.looks_job_related(email):
                save(base)  # remembered, never re-analysed
                stats["skipped_filter"] += 1
                continue
            if used >= cap:
                stats["deferred"] += 1  # picked up on the next sync
                continue
            try:
                if used:
                    time.sleep(GEMINI_DELAY_SECONDS)
                used += 1
                base.update(analyzer.analyze(email))
                save(base)
                stats["analyzed"] += 1
            except Exception as exc:  # quota / transient: not saved, retried next sync
                stats["errors"] += 1
                stats["last_error"] = str(exc)[:300]
                say(f"Gemini error: {exc}")
    finally:
        try:
            m.logout()
        except Exception:
            pass
    stats["companies_merged"] = db.normalize_companies()
    return stats

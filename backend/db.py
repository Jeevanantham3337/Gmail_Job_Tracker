"""Supabase Postgres storage (schema: gmail_tracker)."""
from contextlib import contextmanager

import pandas as pd
import psycopg2
import psycopg2.extras

import config

SCHEMA_SQL = """
CREATE SCHEMA IF NOT EXISTS gmail_tracker;
CREATE TABLE IF NOT EXISTS gmail_tracker.emails (
    message_id   TEXT PRIMARY KEY,
    received_at  TIMESTAMPTZ NOT NULL,
    sender       TEXT,
    subject      TEXT,
    is_job       BOOLEAN NOT NULL DEFAULT FALSE,
    company      TEXT,
    role         TEXT,
    status       TEXT,
    summary      TEXT,
    analyzed_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS emails_received_idx ON gmail_tracker.emails (received_at DESC);
"""


@contextmanager
def conn():
    url = config.get("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL is not set")
    c = psycopg2.connect(url, connect_timeout=15)
    try:
        yield c
        c.commit()
    except Exception:
        c.rollback()
        raise
    finally:
        c.close()


def init_db() -> None:
    with conn() as c, c.cursor() as cur:
        cur.execute(SCHEMA_SQL)


def known_ids(ids: list[str]) -> set[str]:
    if not ids:
        return set()
    with conn() as c, c.cursor() as cur:
        cur.execute(
            "SELECT message_id FROM gmail_tracker.emails WHERE message_id = ANY(%s)",
            (ids,),
        )
        return {r[0] for r in cur.fetchall()}


def save_email(row: dict) -> None:
    with conn() as c, c.cursor() as cur:
        cur.execute(
            """
            INSERT INTO gmail_tracker.emails
              (message_id, received_at, sender, subject, is_job, company, role, status, summary)
            VALUES (%(message_id)s, %(received_at)s, %(sender)s, %(subject)s, %(is_job)s,
                    %(company)s, %(role)s, %(status)s, %(summary)s)
            ON CONFLICT (message_id) DO NOTHING
            """,
            row,
        )


def upsert_email(row: dict) -> None:
    """Insert or overwrite (used when reprocessing)."""
    with conn() as c, c.cursor() as cur:
        cur.execute(
            """
            INSERT INTO gmail_tracker.emails
              (message_id, received_at, sender, subject, is_job, company, role, status, summary)
            VALUES (%(message_id)s, %(received_at)s, %(sender)s, %(subject)s, %(is_job)s,
                    %(company)s, %(role)s, %(status)s, %(summary)s)
            ON CONFLICT (message_id) DO UPDATE SET
              is_job = EXCLUDED.is_job, company = EXCLUDED.company, role = EXCLUDED.role,
              status = EXCLUDED.status, summary = EXCLUDED.summary, analyzed_at = now()
            """,
            row,
        )


def normalize_companies() -> int:
    """Give every spelling of the same company one display name. Returns rows changed."""
    from collections import Counter, defaultdict

    from analyzer import company_key

    with conn() as c, c.cursor() as cur:
        cur.execute("SELECT message_id, company FROM gmail_tracker.emails WHERE is_job AND company IS NOT NULL")
        rows = cur.fetchall()
        groups = defaultdict(Counter)
        for _, name in rows:
            groups[company_key(name)][name.strip()] += 1
        best = {k: sorted(v.items(), key=lambda kv: (-kv[1], len(kv[0])))[0][0] for k, v in groups.items()}
        changed = 0
        for mid, name in rows:
            target = best[company_key(name)]
            if target != name:
                cur.execute("UPDATE gmail_tracker.emails SET company = %s WHERE message_id = %s", (target, mid))
                changed += 1
        return changed


def load_job_emails() -> pd.DataFrame:
    with conn() as c:
        df = pd.read_sql_query(
            """
            SELECT message_id, received_at, sender, subject, company, role, status, summary
            FROM gmail_tracker.emails WHERE is_job ORDER BY received_at DESC
            """,
            c,
        )
    if not df.empty:
        df["received_at"] = pd.to_datetime(df["received_at"], utc=True)
        df["company"] = df["company"].fillna("Unknown")
    return df

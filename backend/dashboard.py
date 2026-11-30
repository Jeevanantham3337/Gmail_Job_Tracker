"""Aggregate stored job emails into dashboard data."""
import pandas as pd

import config
import db

FUNNEL = ["Applied", "Acknowledged", "Assessment", "Interview", "Offer"]


def _iso(ts) -> str | None:
    return None if pd.isna(ts) else ts.isoformat()


def build() -> dict:
    followup_days = config.get_int("FOLLOWUP_DAYS", 7)
    df = db.load_job_emails()
    empty = {
        "kpis": {"applications": 0, "interviews": 0, "offers": 0, "rejected": 0, "waiting": 0},
        "funnel": [{"stage": s, "count": 0} for s in FUNNEL],
        "weekly": [],
        "applications": [],
        "emails": [],
        "followup_days": followup_days,
        "statuses": config.STATUSES,
    }
    if df.empty:
        return empty

    df["role"] = df["role"].fillna("")
    df = df.sort_values("received_at")
    grp = (
        df.groupby(["company", "role"], as_index=False)
        .agg(
            status=("status", "last"),
            last_email=("received_at", "max"),
            first_email=("received_at", "min"),
            emails=("message_id", "count"),
            summary=("summary", "last"),
        )
    )
    now = pd.Timestamp.now(tz="UTC")
    grp["days_since"] = (now - grp["last_email"]).dt.days
    grp["waiting"] = grp["status"].isin(["Applied", "Acknowledged"]) & (grp["days_since"] >= followup_days)

    reached = df.groupby(["company", "role"])["status"].agg(set)
    funnel = []
    for i, stage in enumerate(FUNNEL):
        n = sum(1 for sset in reached if any(x in FUNNEL and FUNNEL.index(x) >= i for x in sset))
        funnel.append({"stage": stage, "count": n})

    weeks = grp["first_email"].dt.tz_localize(None).dt.to_period("W").dt.start_time
    weekly = (
        weeks.dt.strftime("%Y-%m-%d").value_counts().sort_index().rename_axis("week").reset_index(name="count")
    )

    apps = [
        {
            "company": r.company,
            "role": r.role,
            "status": r.status,
            "last_email": _iso(r.last_email),
            "emails": int(r.emails),
            "summary": r.summary if isinstance(r.summary, str) else None,
            "days_since": int(r.days_since),
            "waiting": bool(r.waiting),
        }
        for r in grp.sort_values("last_email", ascending=False).itertuples()
    ]
    emails = [
        {
            "received_at": _iso(r.received_at),
            "company": r.company,
            "role": r.role or None,
            "status": r.status,
            "subject": r.subject,
            "sender": r.sender,
        }
        for r in df.sort_values("received_at", ascending=False).itertuples()
    ]
    return {
        "kpis": {
            "applications": len(grp),
            "interviews": int((grp["status"] == "Interview").sum()),
            "offers": int((grp["status"] == "Offer").sum()),
            "rejected": int((grp["status"] == "Rejected").sum()),
            "waiting": int(grp["waiting"].sum()),
        },
        "funnel": funnel,
        "weekly": weekly.to_dict("records"),
        "applications": apps,
        "emails": emails,
        "followup_days": followup_days,
        "statuses": config.STATUSES,
    }

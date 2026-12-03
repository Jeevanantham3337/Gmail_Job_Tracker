"""Classify an email with the free Gemini API."""
import json
import re

from google import genai
from google.genai import types

import config

_SUFFIXES = re.compile(
    r"\b(inc|incorporated|ltd|limited|pvt|private|llp|llc|corp|corporation|co|company|"
    r"technologies|technology|solutions|services|india|global|group)\b",
    re.I,
)


def company_key(name: str | None) -> str:
    """Canonical key so 'Infosys', 'INFOSYS Ltd.' and 'Infosys Limited' group together."""
    if not name:
        return ""
    k = re.sub(r"[^a-z0-9 ]", " ", name.lower())
    k = _SUFFIXES.sub(" ", k)
    return re.sub(r"\s+", " ", k).strip() or name.lower().strip()

PROMPT = """You analyse emails for a job seeker's application tracker.
Decide whether the email is about a job application the user made or is progressing
(application confirmation, recruiter reply, interview, assessment, offer, rejection, follow-up).
Newsletters, job alerts, ads and generic job-board digests are NOT job application emails.

Strict rules:
- Customer-support / helpdesk / ticket emails (ticket raised, ticket number, "we have received your query",
  issue resolution, portal login or registration problems, technical difficulty submitting an application)
  are NOT job application emails: set is_job=false, even if a company name or job portal is mentioned.
- Use status "Applied" ONLY if the email explicitly confirms an application was successfully submitted
  (e.g. "thank you for applying", "your application has been received/submitted").
- If the user tried but failed to apply, or the email only acknowledges a support request, is_job=false.
- Account-creation, OTP, verification-code, email-verification, password-reset, and "complete your profile" emails
  are NOT job application emails (is_job=false). They must never be "Follow-up needed".
- When unsure whether an application actually exists, prefer is_job=false over guessing "Applied".
- company must be the short official hiring-company name WITHOUT legal suffixes (Inc, Ltd, Limited, Pvt, LLC,
  Technologies, Solutions) and with normal capitalisation, e.g. "Infosys" not "INFOSYS LIMITED".

Return JSON with keys:
- is_job: boolean
- company: string or null (hiring company, not the job board)
- role: string or null
- status: one of {statuses}
  Applied = user's application was submitted/confirmed; Acknowledged = company says received/under review;
  Interview = interview invite/scheduling; Assessment = test/take-home; Offer = job offer;
  Rejected = declined; Follow-up needed = company asks the user to reply/provide documents/details for an EXISTING application (not OTP, verification or login help); Other = related but none of these.
- summary: one short sentence

Email from: {sender}
Subject: {subject}
Body: {body}
"""

_client = None


def _get_client():
    global _client
    if _client is None:
        key = config.get("GEMINI_API_KEY")
        if not key:
            raise RuntimeError("GEMINI_API_KEY not set")
        _client = genai.Client(api_key=key)
    return _client


def analyze(email: dict) -> dict:
    """Raises on API failure so the caller can skip and retry on the next sync."""
    prompt = PROMPT.format(
        statuses=", ".join(config.STATUSES),
        sender=email["sender"],
        subject=email["subject"],
        body=email["body"][:3000],
    )
    resp = _get_client().models.generate_content(
        model=config.get("GEMINI_MODEL", "gemini-2.5-flash"),
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json", temperature=0
        ),
    )
    data = json.loads(resp.text)
    if isinstance(data, list):
        data = data[0] if data else {}
    status = data.get("status")
    if status not in config.STATUSES:
        status = "Other"
    return {
        "is_job": bool(data.get("is_job")),
        "company": (data.get("company") or None),
        "role": (data.get("role") or None),
        "status": status if data.get("is_job") else None,
        "summary": data.get("summary"),
    }

"""Settings from environment / .env (looks in Gmail_tracker/ and Gmail_tracker/backend/)."""
import os

from dotenv import load_dotenv

_here = os.path.dirname(__file__)
load_dotenv(os.path.join(_here, "..", ".env"))
load_dotenv(os.path.join(_here, ".env"))


def get(name: str, default: str = "") -> str:
    return os.environ.get(name) or default


def get_int(name: str, default: int) -> int:
    try:
        return int(get(name, str(default)))
    except ValueError:
        return default


STATUSES = [
    "Applied",
    "Acknowledged",
    "Interview",
    "Assessment",
    "Offer",
    "Rejected",
    "Follow-up needed",
    "Other",
]

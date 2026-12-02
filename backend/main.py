import threading

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

import config
import dashboard
import db
from sync import run_sync

app = FastAPI(title="Job Email Tracker")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"]
    + [o.strip() for o in config.get("FRONTEND_ORIGINS").split(",") if o.strip()],
    allow_methods=["*"],
    allow_headers=["*"],
)

_state = {"running": False, "message": "", "stats": None, "error": None}
_lock = threading.Lock()


def _job() -> None:
    try:
        stats = run_sync(progress=lambda m: _state.update(message=m))
        _state.update(stats=stats, error=None, message="Sync complete")
    except Exception as exc:
        _state.update(error=str(exc), message="")
    finally:
        _state["running"] = False


@app.on_event("startup")
def _startup() -> None:
    try:
        db.init_db()
    except Exception as exc:
        _state["error"] = f"Database: {exc}"


@app.post("/api/sync")
def start_sync():
    with _lock:
        if _state["running"]:
            return {"started": False, **_state}
        _state.update(running=True, error=None, message="Starting...")
    threading.Thread(target=_job, daemon=True).start()
    return {"started": True, **_state}


@app.get("/api/sync/status")
def sync_status():
    return _state


@app.get("/api/dashboard")
def get_dashboard():
    try:
        return dashboard.build()
    except Exception as exc:
        raise HTTPException(500, f"Database error: {exc}")

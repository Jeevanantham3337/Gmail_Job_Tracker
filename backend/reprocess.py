"""Re-analyse all emails in the lookback window and overwrite stored results.

Usage (from backend/):  python reprocess.py [--days 28]
"""
import argparse

from sync import run_sync

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=None, help="override LOOKBACK_DAYS")
    args = ap.parse_args()
    print(run_sync(progress=print, force=True, days=args.days))

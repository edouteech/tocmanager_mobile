import argparse
import json
from pathlib import Path
import sys

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.core.database import SessionLocal
from app.services.clip_retention_service import (
    purge_expired_clips,
    purge_expired_clips_all_boutiques,
)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Purge expired surveillance video clips from storage and mark events expired."
    )
    parser.add_argument("--days", type=int, default=None, help="Override retention days.")
    parser.add_argument("--dry-run", action="store_true", help="Count candidates without deleting.")
    parser.add_argument("--boutique-id", type=str, default=None, help="Target a single boutique ID.")
    args = parser.parse_args()

    db = SessionLocal()
    try:
        if args.boutique_id:
            summary = purge_expired_clips(
                db,
                args.boutique_id,
                retention_days=args.days,
                dry_run=args.dry_run,
            )
        else:
            summary = purge_expired_clips_all_boutiques(
                db,
                retention_days=args.days,
                dry_run=args.dry_run,
            )
        print(json.dumps(summary, default=str))
        return 1 if summary.get("storage_errors", 0) > 0 else 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())

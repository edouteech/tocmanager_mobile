import argparse
import json
from pathlib import Path
import sys
from app.core.config import settings
from app.core.database import SessionLocal, Base, engine
from app.core.security import get_password_hash
from app.models import User
from app.services.clip_analysis_service import analyze_clip_bytes, build_pos_prompt, parse_vlm_response
from app.services.subscription_lifecycle import sync_subscriptions_lifecycle
from app.services.video_frame_extractor import compute_frame_timestamps, extract_frames_from_video_bytes
from app.services.video_storage_service import validate_mp4_bytes
from app.services.vlm_providers import get_vlm_provider


def create_superadmin(username: str, email: str, password: str, full_name: str) -> int:
    if len(password) < 8:
        print("Error: password must be at least 8 characters long.", file=sys.stderr)
        return 1

    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        norm_username = username.strip()
        norm_email = email.strip().lower()
        existing = (
            db.query(User)
            .filter((User.username == norm_username) | (User.email == norm_email))
            .first()
        )
        if existing:
            print(
                f"Error: user already exists with username '{existing.username}' or email '{existing.email}'.",
                file=sys.stderr,
            )
            return 1

        user = User(
            username=norm_username,
            email=norm_email,
            full_name=full_name.strip() or "Super Administrateur Plateforme",
            hashed_password=get_password_hash(password),
            role="superadmin",
            permissions=["*"],
            is_active=True,
        )
        db.add(user)
        db.commit()
        print(f"Superadmin '{user.username}' created successfully.")
        return 0
    finally:
        db.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="TocManager backend CLI utilities.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    sa_parser = subparsers.add_parser("create-superadmin", help="Create a platform superadmin account.")
    sa_parser.add_argument("--username", required=True)
    sa_parser.add_argument("--email", required=True)
    sa_parser.add_argument("--password", required=True)
    sa_parser.add_argument("--full-name", default="Super Administrateur Plateforme")

    subparsers.add_parser("sync-subscriptions", help="Advance subscription trial/past_due lifecycle.")

    clip_parser = subparsers.add_parser("analyze-clip", help="Analyze a local MP4 clip via VLM.")
    clip_parser.add_argument("--file", required=True, help="Path to local .mp4 clip")
    clip_parser.add_argument("--event-type", required=True, help="POS event type (e.g. sale_refund)")
    clip_parser.add_argument("--context", default="{}", help="Optional JSON POS context")
    clip_parser.add_argument("--provider", default=None, help="VLM provider (mock|gemini|claude|local_ollama|local_openai)")
    clip_parser.add_argument("--offset-seconds", type=float, default=0.0, help="Timestamp offset inside recording (seconds)")

    args = parser.parse_args()
    if args.command == "create-superadmin":
        return create_superadmin(args.username, args.email, args.password, args.full_name)
    if args.command == "sync-subscriptions":
        Base.metadata.create_all(bind=engine)
        db = SessionLocal()
        try:
            print(sync_subscriptions_lifecycle(db))
            return 0
        finally:
            db.close()
    if args.command == "analyze-clip":
        mp4_path = Path(args.file)
        if not mp4_path.is_file():
            print(f"Error: file not found: {mp4_path}", file=sys.stderr)
            return 1
        raw_bytes = mp4_path.read_bytes()
        validate_mp4_bytes(raw_bytes, "video/mp4")
        ctx_data = json.loads(args.context)
        prov = get_vlm_provider(args.provider)
        result = None
        if hasattr(prov, "analyze_frames"):
            ts_list = compute_frame_timestamps(args.offset_seconds, frames_count=settings.SURVEILLANCE_VLM_FRAMES_COUNT)
            frames = extract_frames_from_video_bytes(raw_bytes, ts_list, max_width=settings.SURVEILLANCE_VLM_FRAME_WIDTH)
            if frames:
                raw_reply = prov.analyze_frames(frames, build_pos_prompt(args.event_type, ctx_data), settings.SURVEILLANCE_VLM_TIMEOUT_S)
                result = parse_vlm_response(raw_reply)
        if result is None:
            result = analyze_clip_bytes(raw_bytes, args.event_type, ctx_data, provider=prov)
        if result is None:
            print("Error: VLM analysis failed or clip exceeded limit.", file=sys.stderr)
            return 1
        print(json.dumps({"summary": result.summary, "confidence": result.confidence, "category": result.category}, ensure_ascii=False))
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())

"""Explicit CLI migration helper to attach unclaimed legacy pre-auth data to an owner account.

Usage:
    backend\.venv\Scripts\python.exe scripts\claim_legacy_workspace.py --email you@example.com
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.database import SessionLocal, init_db
from app.models.entities import (
    Application,
    CareEvaluation,
    DiscoveryRun,
    EmailDraft,
    GmailAccount,
    InboxMessage,
    InterviewPrep,
    OutcomeFeedback,
    Resume,
    SendLog,
    User,
    UserProfile,
)
from app.services.auth_service import LEGACY_OWNER_EMAIL


def main() -> None:
    parser = argparse.ArgumentParser(description="Transfer quarantined legacy workspace rows to a registered user.")
    parser.add_argument("--email", required=True, help="Registered account email that should own legacy data.")
    args = parser.parse_args()

    init_db()
    db = SessionLocal()
    try:
        target = db.query(User).filter(User.email == args.email.strip().lower()).first()
        if not target or target.role == "legacy_locked":
            print(f"ERROR: Active user '{args.email}' not found. Register first in the web app.")
            sys.exit(1)
        legacy = db.query(User).filter(User.email == LEGACY_OWNER_EMAIL).first()
        if not legacy:
            print("No quarantined legacy workspace exists.")
            return

        moved = {}
        for model in (
            Resume,
            Application,
            EmailDraft,
            GmailAccount,
            SendLog,
            DiscoveryRun,
            CareEvaluation,
            InboxMessage,
            InterviewPrep,
            OutcomeFeedback,
        ):
            cnt = db.query(model).filter(model.owner_user_id == legacy.id).update({"owner_user_id": target.id})
            moved[model.__tablename__] = cnt

        target.role = "owner"
        # Copy profile fields only if target profile is empty
        leg_prof = db.query(UserProfile).filter(UserProfile.user_id == legacy.id).first()
        tgt_prof = db.query(UserProfile).filter(UserProfile.user_id == target.id).first()
        if leg_prof and tgt_prof and not tgt_prof.onboarding_completed:
            tgt_prof.education = tgt_prof.education or leg_prof.education
            tgt_prof.university = tgt_prof.university or leg_prof.university
            tgt_prof.graduation_year = tgt_prof.graduation_year or leg_prof.graduation_year
            tgt_prof.preferred_domains_json = leg_prof.preferred_domains_json
            tgt_prof.preferred_locations_json = leg_prof.preferred_locations_json
            tgt_prof.preferred_work_modes_json = leg_prof.preferred_work_modes_json
            tgt_prof.availability = tgt_prof.availability or leg_prof.availability
        db.commit()
        print(f"Successfully transferred legacy workspace to {target.email}: {moved}")
    finally:
        db.close()


if __name__ == "__main__":
    main()

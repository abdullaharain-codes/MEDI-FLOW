"""CLI for P0.3 staff identity foundation operations."""

from __future__ import annotations

import argparse
from collections.abc import Sequence

from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from mediflow.core.config import Settings, get_settings
from mediflow.core.db import create_db_engine
from mediflow.core.logging import configure_logging
from mediflow.core.security import Crypto
from mediflow.modules.identity.service import IdentityService


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="MediFlow identity administration.")
    commands = parser.add_subparsers(dest="command", required=True)

    invite = commands.add_parser("invite", help="Invite a staff member by email.")
    invite.add_argument("--email", required=True)

    disable = commands.add_parser("disable", help="Disable an account and revoke its sessions.")
    disable.add_argument("--email", required=True)
    return parser


def run(args: argparse.Namespace, settings: Settings) -> int:
    """Execute one command in a single transaction; never commits on failure."""

    crypto = Crypto.from_hex(settings.app_encryption_key)
    engine = create_db_engine(settings)
    try:
        with Session(engine) as session:
            service = IdentityService(session, crypto, settings.app_origin)
            try:
                if args.command == "invite":
                    service.invite_staff(args.email)
                    session.commit()
                    print("Invite queued.")
                    return 0
                if args.command == "disable":
                    revoked = service.disable_account(args.email)
                    session.commit()
                    print(f"Account processed; {revoked} session(s) revoked.")
                    return 0
                raise ValueError("Unknown command")
            except ValueError as exc:
                session.rollback()
                print(str(exc))
                return 2
            except IntegrityError:
                session.rollback()
                print("Account could not be created (duplicate email or public ID).")
                return 1
    finally:
        engine.dispose()


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    try:
        settings = get_settings()
    except ValidationError:
        print("Invalid settings: APP_ENCRYPTION_KEY must be 64 hex characters.")
        return 2
    configure_logging(settings.log_level)
    return run(args, settings)


if __name__ == "__main__":
    raise SystemExit(main())

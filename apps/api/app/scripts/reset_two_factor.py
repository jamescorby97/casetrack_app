"""Reset an adviser's 2FA after they lose their phone AND their recovery codes.

Only run this after checking who they are (for example a phone call to a
number we already have). It removes their authenticator setup and recovery
codes and logs out all their sessions; at their next login they set up 2FA
again. Run from apps/api:

    uv run python -m app.scripts.reset_two_factor someone@example.com
"""

import argparse

from sqlalchemy.orm import Session, sessionmaker

from app.core.clock import utcnow
from app.core.database import get_session_factory
from app.modules.identity import service


def main(
    argv: list[str] | None = None,
    session_factory: sessionmaker[Session] | None = None,  # tests pass their own
) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("email", help="the adviser's login email")
    args = parser.parse_args(argv)

    with (session_factory or get_session_factory()).begin() as db:
        adviser = service.reset_two_factor(db, email=args.email, now=utcnow())
        if adviser is None:
            print("No adviser with that email. Nothing changed.")
            return 1
        # IDs only, never personal details, in anything that might be logged.
        print(f"2FA reset for adviser {adviser.id}. They'll set it up at next login.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

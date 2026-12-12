"""Create the first administrator account (use in production, where demo accounts are never seeded).

    python -m app.create_admin --login admin@example.org --name "Pilot Admin"

The password is read interactively (or from ADMIN_PASSWORD for automated setups).
"""
import argparse
import getpass
import os
import sys

from sqlalchemy import select

from .db import SessionLocal
from .migrate import upgrade
from .models import Role, User
from .security import hash_password


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--login", required=True, help="Email or phone used to sign in")
    parser.add_argument("--name", required=True)
    args = parser.parse_args()

    password = os.environ.get("ADMIN_PASSWORD") or getpass.getpass("Password (min. 12 characters): ")
    if len(password) < 12:
        sys.exit("Password must be at least 12 characters.")
    upgrade()
    login = args.login.strip().lower()
    with SessionLocal() as db:
        if db.scalar(select(User).where(User.phone_or_email == login)):
            sys.exit(f"An account for {login} already exists.")
        db.add(User(name=args.name, phone_or_email=login, role=Role.admin.value, password_hash=hash_password(password)))
        db.commit()
    print(f"Administrator {login} created.")


if __name__ == "__main__":
    main()

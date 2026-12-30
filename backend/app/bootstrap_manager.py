import argparse
from getpass import getpass

from sqlalchemy.orm import Session

from app.db import SessionLocal
from app.main import seed_reference_data
from app.models import User, UserRole
from app.security import hash_password


def provision_manager(
    db: Session,
    username: str,
    password: str,
    *,
    reset_existing: bool = False,
) -> None:
    username = username.strip()
    if not username or len(username) > 100:
        raise ValueError("Username must contain 1 to 100 characters")
    if len(password) < 14:
        raise ValueError("Manager passwords must be at least 14 characters")

    seed_reference_data(db)
    manager = db.query(User).filter(
        User.username == username,
        User.role == UserRole.MANAGER,
    ).first()
    if reset_existing:
        if manager is None:
            raise ValueError("No manager account with that username exists")
        if not manager.active:
            raise ValueError("Cannot reset the password of an inactive manager")
        manager.password_hash = hash_password(password)
        return

    if db.query(User).filter(User.username == username).first() is not None:
        raise ValueError("That username is already in use")
    if db.query(User).filter(User.role == UserRole.MANAGER).first() is not None:
        raise ValueError("A manager already exists; use --reset-existing to rotate its password")

    db.add(User(
        username=username,
        password_hash=hash_password(password),
        role=UserRole.MANAGER,
        active=True,
    ))


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Create the first manager or securely rotate an existing manager password."
    )
    parser.add_argument(
        "--reset-existing",
        action="store_true",
        help="Reset an existing manager account instead of creating the first one.",
    )
    args = parser.parse_args()

    username = input("Manager username: ").strip()
    password = getpass("New manager password (14+ characters): ")
    confirmation = getpass("Confirm manager password: ")
    if password != confirmation:
        raise SystemExit("Passwords did not match.")

    with SessionLocal.begin() as db:
        provision_manager(db, username, password, reset_existing=args.reset_existing)
    print("Manager account is ready.")


if __name__ == "__main__":
    main()

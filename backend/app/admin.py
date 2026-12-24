"""Create a company and a user. The password is prompted, never taken from the command line.

    python -m app.admin "Company name" person@example.com approver
"""
import getpass
import sys

from .auth import hash_password
from .db import connect


def main(name: str, email: str, role: str) -> None:
    if role not in ("owner", "executive", "approver", "ca"):
        sys.exit("role must be owner, executive, approver or ca")
    pw = getpass.getpass("Password (at least 12 characters): ")
    if len(pw) < 12 or pw != getpass.getpass("Again: "):
        sys.exit("Passwords differ or are shorter than 12 characters.")
    with connect() as conn:
        conn.execute("insert into tenant (name) values (%s) on conflict do nothing", (name,))
        tid = conn.execute("select id from tenant where name = %s", (name,)).fetchone()["id"]
        conn.execute("insert into app_user (tenant_id, email, role, password_hash) values (%s,%s,%s,%s)", (tid, email.lower(), role, hash_password(pw)))
    print(f"Created {role} {email} for {name}.")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    main(*sys.argv[1:])

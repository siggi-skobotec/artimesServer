# SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG)
# SPDX-License-Identifier: GPL-3.0-or-later
# See NOTICE for attribution and LICENSE for the license terms.
"""Local administration commands invoked through the artimesctl launcher."""

import argparse
import getpass
import json
import os
import sys
import warnings

import auth
from daemon import status


def ask(role: str) -> dict:
    """Abort if the terminal cannot hide input. Only return the derived record."""
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        first = getpass.getpass(f"Neues Passwort für {role} (15–256 Zeichen): ")
        if first != getpass.getpass("Wiederholung: "):
            raise ValueError("Eingaben stimmen nicht überein")
        return auth.password_record(first)


def main() -> int:
    """Keep initial setup repeatable and require an explicit reset for any change."""
    parser = argparse.ArgumentParser(prog="artimesctl")
    parser.add_argument("command", choices=["status", "init", "password"])
    parser.add_argument("arguments", nargs="*")
    args = parser.parse_args()
    if os.geteuid() != 0:
        parser.error("Root-Rechte erforderlich")

    if args.command in ("status", "init") and args.arguments:
        parser.error("Keine weiteren Argumente erwartet")

    if args.command == "status":
        print(json.dumps(status(), ensure_ascii=False, indent=2))

    elif args.command == "init":
        # Upgrades validate existing accounts without prompting for passwords.
        if auth.ACCOUNTS.exists():
            auth.accounts()
        else:
            auth.save({role: ask(role) for role in auth.ROLES})

    elif args.command == "password":
        if len(args.arguments) != 2:
            parser.error("Erwartet: password reset admin|user")
        operation, role = args.arguments
        if operation != "reset" or role not in auth.ROLES:
            parser.error("Erwartet: password reset admin|user")

        import fcntl
        record = ask(role)

        # Lock the directory because saving replaces the account file itself.
        fd = os.open(auth.ACCOUNTS.parent, os.O_RDONLY)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            records = auth.accounts()
            records[role] = record
            auth.save(records)
        finally:
            os.close(fd)

    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, EOFError, ValueError, TypeError, getpass.GetPassWarning):
        sys.exit("ArtimesServer: Zugriff, Dienstzustand, Passwortlänge oder Kontendatei prüfen.")

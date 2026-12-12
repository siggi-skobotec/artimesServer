# SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG)
# SPDX-License-Identifier: GPL-3.0-or-later
# See NOTICE for attribution and LICENSE for the license terms.
import argparse
import getpass
import json
import os
import sys
import warnings

import auth
from daemon import status


def ask(role: str) -> dict:
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        first = getpass.getpass(f"Neues Passwort für {role} (15–256 Zeichen): ")
        if first != getpass.getpass("Wiederholung: "):
            raise ValueError("Eingaben stimmen nicht überein")
        return auth.password_record(first)


def main() -> int:
    parser = argparse.ArgumentParser(prog="artimesctl")
    parser.add_argument("command", choices=["status", "init", "password"])
    parser.add_argument("arguments", nargs="*")
    args = parser.parse_args()
    if os.geteuid() != 0:
        parser.error("Root-Rechte erforderlich")
    if args.command == "status" and not args.arguments:
        print(json.dumps(status(), ensure_ascii=False, indent=2))
    elif args.command == "init" and not args.arguments:
        if auth.ACCOUNTS.exists():
            auth.accounts()
        else:
            auth.save({role: ask(role) for role in auth.ROLES})
    elif (args.command == "password" and len(args.arguments) == 2
          and args.arguments[0] == "reset" and args.arguments[1] in auth.ROLES):
        import fcntl
        role = args.arguments[1]
        record = ask(role)
        fd = os.open(auth.ACCOUNTS.parent, os.O_RDONLY)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            records = auth.accounts()
            records[role] = record
            auth.save(records)
        finally:
            os.close(fd)
    else:
        parser.error("Erwartet: status oder password reset admin|user")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, EOFError, ValueError, TypeError, getpass.GetPassWarning):
        sys.exit("ArtimesServer: Zugriff, Dienstzustand, Passwortlänge oder Kontendatei prüfen.")

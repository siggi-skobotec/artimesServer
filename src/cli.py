# SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG)
# SPDX-License-Identifier: GPL-3.0-or-later
# See NOTICE for attribution and LICENSE for the license terms.
"""Local administration commands invoked through the artimesctl launcher."""

import argparse
import getpass
import json
import os
from pathlib import Path
import sys
import warnings

import auth
from daemon import status, storage_call
from inventory import disk_caption
from storage import StorageError


def ask(role: str) -> dict:
    """Retry input mistakes for this role only. Never echo a password."""
    # Explain the role before both initial setup and a later password reset.
    # Keep these messages on stderr alongside the hidden terminal prompts.
    print(f"\n--- Webkonto {role} ---", file=sys.stderr)
    if role == "admin":
        print("Mit diesem Passwort meldest du dich im Browser als admin an.", file=sys.stderr)
        print("Du siehst Seriennummern und kannst Datenträger für neue Speicherverbünde löschen.",
              file=sys.stderr)
        print("Das Passwort gilt nur für ArtimesServer. Dein Ubuntu-Passwort bleibt unverändert.",
              file=sys.stderr)
    else:
        print("Mit diesem Passwort meldest du dich im Browser als user an.", file=sys.stderr)
        print("Du siehst eine Übersicht zu Speicherplatz und Laufwerkszustand.", file=sys.stderr)

    print("Die Eingabe bleibt unsichtbar.\n", file=sys.stderr)

    limits = f"{auth.MIN_PASSWORD_LENGTH}–{auth.MAX_PASSWORD_LENGTH} Zeichen"
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        while True:
            first = getpass.getpass(f"Neues Passwort für {role} ({limits}): ")
            try:
                auth.check_password_length(first)
            except ValueError as error:
                print(f"Fehler bei {role}: {error}", file=sys.stderr)
                continue

            if first != getpass.getpass(f"Passwort für {role} wiederholen: "):
                print(f"Die Passwörter für {role} stimmen nicht überein. Bitte erneut eingeben.",
                      file=sys.stderr)
                continue

            # A hashing failure cannot be corrected by typing the password again.
            try:
                return auth.password_record(first)
            except (ValueError, MemoryError):
                sys.exit(f"Fehler: Passwort für {role} konnte nicht mit scrypt verarbeitet werden.")


def initialize_accounts() -> None:
    """Save both accounts together, only after both passwords are confirmed."""
    if auth.ACCOUNTS.exists():
        auth.accounts()
        print("Webkonten geprüft. Die bisherigen Passwörter bleiben gültig.", file=sys.stderr)
        return

    print("Lege je ein Passwort für admin und user fest.", file=sys.stderr)
    print("Das Konto user hat nur Lesezugriff. Schütze das Admin-Passwort.", file=sys.stderr)
    records = {}
    for role in auth.ROLES:
        records[role] = ask(role)

    auth.save(records)
    print("\nWebkonten admin und user gespeichert.", file=sys.stderr)


def storage_command(arguments: list[str]) -> int:
    """Always review the daemon's current plan, even for an existing JSON file."""
    if arguments in (["status"], ["resume"]):
        result = storage_call(arguments[0])
    elif arguments == ["cancel"]:
        # A manual fallback when the web interface is unavailable. Bind
        # confirmation to the exact failed attempt displayed in this terminal.
        status = storage_call("status")
        checkpoint = status.get("checkpoint")
        if not checkpoint:
            raise StorageError("Kein angehaltener Speicherauftrag.", 1504)
        job = status["job"]
        print("Auftrag", job["id"], "·", ", ".join(p["name"] for p in job["pools"]))
        print("Bereits erfolgte Änderungen bleiben bestehen. Gestoppte Dienste bleiben aus.")
        if not sys.stdin.isatty() or input("Zum Abbrechen ABBRECHEN eingeben: ") != "ABBRECHEN":
            raise StorageError("Auftrag bleibt angehalten.", 1505)
        result = storage_call("cancel", checkpoint=checkpoint, confirmed=True)
    elif len(arguments) == 2 and arguments[0] in ("plan", "apply"):
        items = json.loads(Path(arguments[1]).read_text(encoding="utf-8"))
        preview = storage_call("plan", pools=items)
        if not preview["pools"]:
            print("Keine Änderungen.")
            return 0
        print(preview["warning"])
        for pool in preview["pools"]:
            print(f"\n{pool['name']} · {pool['mode']} · {', '.join(pool['flags'])}")
            if pool["mode"] == "RAID0":
                print("RAID0 ist nicht redundant.")
            print(f"Brutto {pool['gross']} Byte · Netto geschätzt {pool['net']} Byte")
            for member in pool["members"]:
                print(member["path"], disk_caption(member), member["size"], "Byte",
                      member["serial"] or member["identity"], member["key"])
            print(*pool["mounts"].values(), sep="\n")
        if arguments[0] == "plan":
            return 0
        if not sys.stdin.isatty():
            raise StorageError("Bestätigung im interaktiven Terminal erforderlich.", 1501)
        if input("Für diesen Plan DATENVERLUST eingeben: ") != "DATENVERLUST":
            raise StorageError("Abgebrochen. Keine Datenträger geändert.", 1502)
        result = storage_call("apply", token=preview["token"], confirmed=True)
    else:
        raise StorageError("artimesctl storage status | plan DATEI | apply DATEI | resume | cancel", 1503)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def main() -> int:
    """Keep initial setup repeatable and require an explicit reset for any change."""
    parser = argparse.ArgumentParser(prog="artimesctl")
    parser.add_argument("command", choices=["status", "init", "password", "storage", "docker", "applications", "system", "network"])
    parser.add_argument("arguments", nargs="*")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    if os.geteuid() != 0:
        parser.error("Root-Rechte erforderlich")

    if args.command == "network":
        if args.arguments not in (["status"], ["dns"], ["https"]):
            parser.error("network status | dns | https")
        try:
            result = storage_call("network")
        except (StorageError, ValueError, OSError):
            parser.error("Netzwerkstatus derzeit nicht verfügbar.")
        fields = {"dns": ("dns","dns_domain","dns_checked","records","answers","dns_stale"),
                  "https": ("ready","service","admin","web","tls","paths","internal","public","external")}
        if args.arguments[0] in fields:
            result = {k:result.get(k) for k in (*fields[args.arguments[0]],"checked_at","stale")}
        print(json.dumps(result,ensure_ascii=False,indent=None if args.json else 2))
        return 0

    if args.command in ("applications", "system"):
        try:
            if args.command == "system" and args.arguments == ["metrics"]:
                result = storage_call("metrics")
            elif args.command == "applications" and args.arguments == ["setup"]:
                if not sys.stdout.isatty():
                    parser.error("Einrichtungspasswort nur am Terminal anzeigen.")
                report = storage_call("apps", action="reveal", package="nextcloud")
                print(report["setup"])
                return 0
            elif args.command == "applications" and args.arguments[:1] in (["list"], ["status"]):
                result = storage_call("health")
                apps = result["applications"]
                if args.arguments == ["list"]:
                    result = {key:app["operational_state"] for key,app in apps.items()}
                elif len(args.arguments) == 2 and args.arguments[0] == "status" and args.arguments[1] in apps:
                    result = apps[args.arguments[1]]
                elif args.arguments != ["status"]:
                    parser.error("Anwendung nicht registriert.")
            else:
                parser.error("applications list | status [Name] | setup oder system metrics")
            print(json.dumps(result, ensure_ascii=False))
        except StorageError as error:
            parser.error(str(error))
        return 0

    if args.command == "docker":
        if args.arguments not in (["status"], ["tick"]):
            parser.error("artimesctl docker status | tick")
        try:
            result = storage_call("apps", action=args.arguments[0], package="nextcloud")
            print(json.dumps(result, ensure_ascii=False, indent=2))
        except StorageError as error:
            parser.error(str(error))
        return 0

    if args.command == "storage":
        try:
            return storage_command(args.arguments)
        except (StorageError, ValueError, EOFError) as error:
            parser.error(str(error) or "Speicherauftrag abgebrochen.")

    if args.command in ("status", "init") and args.arguments:
        parser.error("Keine weiteren Argumente erwartet")

    if args.command == "status":
        print(json.dumps(status(), ensure_ascii=False, indent=2))

    elif args.command == "init":
        # Upgrades validate existing accounts without prompting for passwords.
        initialize_accounts()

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


def run() -> int:
    """Describe terminal and storage errors without displaying sensitive input."""
    try:
        return main()
    except KeyboardInterrupt:
        sys.exit("\nArtimesServer: Vorgang mit Strg+C abgebrochen.")
    except EOFError:
        sys.exit("\nFehler: Passworteingabe vorzeitig beendet. Bitte im Terminal erneut starten.")
    except getpass.GetPassWarning:
        sys.exit("Fehler: Verdeckte Passworteingabe fehlt. Bitte ein interaktives Terminal verwenden.")
    except OSError as error:
        location = f" ({error.filename})" if error.filename else ""
        sys.exit(f"ArtimesServer: {error.strerror or type(error).__name__}{location}")
    except (ValueError, TypeError):
        if sys.argv[1:2] == ["status"]:
            sys.exit("Fehler: Ungültige Antwort vom Inventardienst artimes-rctrl.")
        sys.exit(f"Fehler: Ungültige Kontodatei {auth.ACCOUNTS}. Bitte die Sicherung prüfen.")


if __name__ == "__main__":
    sys.exit(run())

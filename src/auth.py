# SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG)
# SPDX-License-Identifier: GPL-3.0-or-later
# See NOTICE for attribution and LICENSE for the license terms.
"""Root-managed credential file. The web service has read access only."""

import hashlib
import hmac
import json
import os
from pathlib import Path
import secrets
import tempfile

ACCOUNTS = Path("/etc/artimes/accounts.json")
ROLES = ("admin", "user")
MIN_PASSWORD_LENGTH = 10
MAX_PASSWORD_LENGTH = 256


def derive(password: str, salt: str) -> str:
    """Reproduce the stored scrypt value using the original cost and salt."""
    return hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**15,
                          r=8, p=3, maxmem=64*1024*1024, dklen=32).hex()


def check_password_length(password: str) -> None:
    """Share the same limits between interactive prompts and record creation."""
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"Passwort zu kurz. Mindestens {MIN_PASSWORD_LENGTH} Zeichen eingeben.")
    if len(password) > MAX_PASSWORD_LENGTH:
        raise ValueError(f"Passwort zu lang. Höchstens {MAX_PASSWORD_LENGTH} Zeichen eingeben.")


def password_record(password: str) -> dict:
    """Generate a fresh salt on every reset to invalidate existing sessions."""
    check_password_length(password)
    salt = secrets.token_hex(16)
    return {"salt": salt, "hash": derive(password, salt)}


def verify(records: dict, role: str, password: str) -> bool:
    """Run the same expensive derivation for unknown names and reject them afterwards."""
    record = records.get(role, records["user"])
    computed = derive(password, record["salt"])
    return hmac.compare_digest(computed, record["hash"]) and role in ROLES


def accounts() -> dict:
    """Validate both records before allowing a login or a partial password reset."""
    data = json.loads(ACCOUNTS.read_text())
    if not isinstance(data, dict):
        raise ValueError("Kontendatei ungültig")
    if set(data) != set(ROLES):
        raise ValueError("Kontendatei ungültig")

    for record in data.values():
        if not isinstance(record, dict):
            raise ValueError("Kontendatei ungültig")
        if set(record) != {"salt", "hash"}:
            raise ValueError("Kontendatei ungültig")

        # Compare byte lengths after decoding the hexadecimal representation.
        for key, length in (("salt", 16), ("hash", 32)):
            value = record[key]
            if not isinstance(value, str):
                raise ValueError("Kontendatei ungültig")
            if len(bytes.fromhex(value)) != length:
                raise ValueError("Kontendatei ungültig")

    return data


def save(records: dict) -> None:
    """Set ownership and flush the complete replacement before making it visible."""
    import grp
    with tempfile.NamedTemporaryFile(dir=ACCOUNTS.parent, mode="w", delete=False) as target:
        json.dump(records, target)
        target.flush()
        os.fchown(target.fileno(), 0, grp.getgrnam("artimes-web").gr_gid)
        os.fchmod(target.fileno(), 0o640)
        os.fsync(target.fileno())
    os.replace(target.name, ACCOUNTS)

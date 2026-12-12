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


def derive(password: str, salt: str) -> str:
    return hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**15,
                          r=8, p=3, maxmem=64*1024*1024, dklen=32).hex()


def password_record(password: str) -> dict:
    if not 15 <= len(password) <= 256:
        raise ValueError("Passwort muss 15 bis 256 Zeichen haben.")
    salt = secrets.token_hex(16)
    return {"salt": salt, "hash": derive(password, salt)}


def verify(records: dict, role: str, password: str) -> bool:
    record = records.get(role, records["user"])
    computed = derive(password, record["salt"])
    return hmac.compare_digest(computed, record["hash"]) and role in ROLES


def accounts() -> dict:
    data = json.loads(ACCOUNTS.read_text())
    if not isinstance(data, dict) or set(data) != set(ROLES):
        raise ValueError("Kontendatei ungültig")
    for record in data.values():
        if (not isinstance(record, dict) or set(record) != {"salt", "hash"}
                or len(bytes.fromhex(record["salt"])) != 16 or len(bytes.fromhex(record["hash"])) != 32):
            raise ValueError("Kontendatei ungültig")
    return data


def save(records: dict) -> None:
    import grp
    with tempfile.NamedTemporaryFile(dir=ACCOUNTS.parent, mode="w", delete=False) as target:
        json.dump(records, target)
        target.flush()
        os.fchown(target.fileno(), 0, grp.getgrnam("artimes-web").gr_gid)
        os.fchmod(target.fileno(), 0o640)
        os.fsync(target.fileno())
    os.replace(target.name, ACCOUNTS)

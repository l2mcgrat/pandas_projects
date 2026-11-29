"""The vault: pages and records the public repository and site hold only as ciphertext.

    records/vault/private/        git-ignored: key.json (content key, signing key), PASSPHRASE.txt, vault.db
    records/vault/keyring.json    public: the content key wrapped by the passphrase, and the public signing key
    records/vault/sealed/*.json   public: one encrypted HTML fragment per locked page
    records/vault/events.jsonl    public: encrypted, signed records from the time tracker and the connections web

The browser (site_content/web/vault.js) asks for the passphrase, unwraps the content key and
decrypts in place. Building the site needs none of this: the build copies ciphertext. Sealing
and reading need the `cryptography` package and the private folder, so they happen only on
the owner's computer.

    python -B -m site_content.vault init          create the keys and a passphrase (once)
    python -B -m site_content.vault passphrase    choose a new passphrase (sealed files are unchanged)
    python -B -m site_content.vault status        what exists, without printing any secret
    python -B -m site_content.vault materialize   decrypt the records into private/vault.db (SQLite)
"""

from __future__ import annotations

import argparse
import base64
from contextlib import closing
from datetime import date
import getpass
import hashlib
import hmac
import json
from pathlib import Path
import re
import secrets
import sqlite3
from typing import Any, Iterable

__all__ = [
    "EVENTS", "KEYRING", "PRIVATE", "SEALED", "current_records", "init_vault", "load_key", "materialize", "open_blob",
    "read_events", "read_sealed", "rewrap", "seal_blob", "seal_event", "seal_page", "sealed_names", "slug",
]

PRIVATE = Path("records/vault/private")
KEYRING = Path("records/vault/keyring.json")
SEALED = Path("records/vault/sealed")
EVENTS = Path("records/vault/events.jsonl")
EVENTS_URL = "https://raw.githubusercontent.com/l2mcgrat/pandas_projects/main/records/vault/events.jsonl"
ITERATIONS = 600_000
_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"  # no i, l, o, 0 or 1


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def unb64(text: str) -> bytes:
    return base64.b64decode(text, validate=True)


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def _aesgcm(key: bytes):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    return AESGCM(key)


def seal_blob(key: bytes, plaintext: bytes, aad: str, *, iv: bytes | None = None) -> dict[str, str]:
    """AES-256-GCM. Without an iv, one is derived from the key and the plaintext, so sealing the
    same content twice gives the same file and a rebuild that changes nothing leaves no diff."""
    if iv is None:
        iv = hmac.new(key, b"iv\0" + aad.encode("utf-8") + b"\0" + plaintext, hashlib.sha256).digest()[:12]
    return {"iv": b64(iv), "ct": b64(_aesgcm(key).encrypt(iv, plaintext, aad.encode("utf-8")))}


def open_blob(key: bytes, blob: dict[str, Any], aad: str) -> bytes:
    """Raises cryptography.exceptions.InvalidTag when the key, the aad or the content is wrong."""
    return _aesgcm(key).decrypt(unb64(blob["iv"]), unb64(blob["ct"]), aad.encode("utf-8"))


def _kek(passphrase: str, salt: bytes, iterations: int) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", passphrase.strip().encode("utf-8"), salt, iterations, 32)


def new_passphrase() -> str:
    return "-".join("".join(secrets.choice(_ALPHABET) for _ in range(5)) for _ in range(4))


def load_key(root: Path) -> bytes | None:
    path = root / PRIVATE / "key.json"
    return unb64(json.loads(path.read_text(encoding="utf-8"))["key"]) if path.is_file() else None


def _signing_key(root: Path):
    from cryptography.hazmat.primitives.serialization import load_der_private_key

    stored = json.loads((root / PRIVATE / "key.json").read_text(encoding="utf-8"))
    return load_der_private_key(unb64(stored["signingPkcs8"]), None)


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def _write_keyring(root: Path, key: bytes, pkcs8: bytes, point: bytes, passphrase: str, topic: str) -> None:
    salt = secrets.token_bytes(16)
    _write_json(root / KEYRING, {
        "v": 1,
        "kdf": {"name": "PBKDF2", "hash": "SHA-256", "iterations": ITERATIONS, "salt": b64(salt)},
        "wrappedKey": seal_blob(_kek(passphrase, salt, ITERATIONS), key, "keyring/wrappedKey", iv=secrets.token_bytes(12)),
        "signing": {"curve": "P-256", "public": b64(point), "sealedPrivate": seal_blob(key, pkcs8, "keyring/signing")},
        "events": {"topic": topic, "log": EVENTS_URL},
    })


def init_vault(root: Path, passphrase: str | None = None) -> bool:
    """Create the keys, the keyring and a passphrase. Does nothing, and returns False, when they exist."""
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat, PublicFormat

    private = root / PRIVATE
    if (private / "key.json").is_file() and (root / KEYRING).is_file():
        return False
    if (private / "key.json").is_file() or (root / KEYRING).is_file():
        raise FileExistsError("Half a vault exists (key.json or keyring.json is missing). Restore the missing file; "
                              "creating new keys would make everything already sealed unreadable.")
    key = secrets.token_bytes(32)
    signing = ec.generate_private_key(ec.SECP256R1())
    pkcs8 = signing.private_bytes(Encoding.DER, PrivateFormat.PKCS8, NoEncryption())
    point = signing.public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)
    generated = passphrase is None
    passphrase = passphrase or new_passphrase()
    private.mkdir(parents=True, exist_ok=True)
    _write_json(private / "key.json", {"key": b64(key), "signingPkcs8": b64(pkcs8)})
    if generated:
        (private / "PASSPHRASE.txt").write_text(
            f"{passphrase}\n\nThe line above unlocks the vault on the website (Finances, work time, the time tracker,\n"
            "the connections web). Type it exactly, hyphens included. To choose your own, run:\n"
            "    python -B -m site_content.vault passphrase\n"
            "This folder is ignored by git. Keep a copy of key.json somewhere safe: without it and\n"
            "the passphrase, sealed content cannot be recovered.\n", encoding="utf-8")
    _write_keyring(root, key, pkcs8, point, passphrase, "liam_vault_" + secrets.token_hex(8))
    return True


def rewrap(root: Path, passphrase: str) -> None:
    """Wrap the same content key with a new passphrase. Sealed pages and records stay valid."""
    if len(passphrase.strip()) < 12:
        raise ValueError("Use at least 12 characters: the wrapped key is public, so a short passphrase can be guessed offline.")
    stored = json.loads((root / PRIVATE / "key.json").read_text(encoding="utf-8"))
    ring = json.loads((root / KEYRING).read_text(encoding="utf-8"))
    _write_keyring(root, unb64(stored["key"]), unb64(stored["signingPkcs8"]), unb64(ring["signing"]["public"]),
                   passphrase, ring["events"]["topic"])
    note = root / PRIVATE / "PASSPHRASE.txt"
    note.write_text(f"The passphrase was chosen by the owner on {date.today().isoformat()} and is not stored here.\n", encoding="utf-8")


def unwrap(root: Path, passphrase: str) -> bytes:
    """The content key, from the public keyring and a passphrase; raises InvalidTag when the passphrase is wrong."""
    ring = json.loads((root / KEYRING).read_text(encoding="utf-8"))
    kdf = ring["kdf"]
    return open_blob(_kek(passphrase, unb64(kdf["salt"]), int(kdf["iterations"])), ring["wrappedKey"], "keyring/wrappedKey")


def seal_page(root: Path, name: str, html: str) -> Path:
    """Encrypt one HTML fragment as records/vault/sealed/<slug>.json."""
    key = load_key(root)
    if key is None:
        raise FileNotFoundError("No vault key. Run python -B -m site_content.vault init first.")
    path = root / SEALED / f"{slug(name)}.json"
    _write_json(path, {"v": 1, "name": name, **seal_blob(key, html.encode("utf-8"), f"page/{name}")})
    return path


def sealed_names(root: Path) -> dict[str, str]:
    """name -> file name, for every sealed page that is committed."""
    folder = root / SEALED
    if not folder.is_dir():
        return {}
    return {json.loads(path.read_text(encoding="utf-8"))["name"]: path.name for path in sorted(folder.glob("*.json"))}


def read_sealed(root: Path, name: str) -> str:
    blob = json.loads((root / SEALED / f"{slug(name)}.json").read_text(encoding="utf-8"))
    return open_blob(load_key(root), blob, f"page/{name}").decode("utf-8")


def event_message(line: dict[str, Any]) -> bytes:
    return f"{line['id']}.{line['iv']}.{line['ct']}".encode("utf-8")


def seal_event(root: Path, record: dict[str, Any]) -> dict[str, str]:
    """One signed, encrypted line for events.jsonl. record needs id, at, dev, kind, key, op and data."""
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec, utils

    plaintext = json.dumps(record, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    line = {"id": record["id"], **seal_blob(load_key(root), plaintext, f"event/{record['id']}", iv=secrets.token_bytes(12))}
    r, s = utils.decode_dss_signature(_signing_key(root).sign(event_message(line), ec.ECDSA(hashes.SHA256())))
    line["sig"] = b64(r.to_bytes(32, "big") + s.to_bytes(32, "big"))
    return line


def read_events(root: Path, key: bytes | None = None) -> list[dict[str, Any]]:
    """Every record that decrypts, oldest first. A line that does not decrypt is skipped."""
    from cryptography.exceptions import InvalidTag

    key = key or load_key(root)
    path = root / EVENTS
    records = []
    for text in path.read_text(encoding="utf-8").splitlines() if path.is_file() else []:
        try:
            line = json.loads(text)
            records.append(json.loads(open_blob(key, line, f"event/{line['id']}")))
        except (ValueError, KeyError, InvalidTag):
            continue
    return sorted(records, key=lambda r: (r.get("at", ""), r.get("id", "")))


def current_records(events: Iterable[dict[str, Any]]) -> dict[tuple[str, str], dict[str, Any]]:
    """The latest record per (kind, key); deleted records are left out."""
    latest: dict[tuple[str, str], dict[str, Any]] = {}
    for record in sorted(events, key=lambda r: (r.get("at", ""), r.get("id", ""))):
        latest[(record["kind"], record["key"])] = record
    return {where: record for where, record in latest.items() if record.get("op") != "del"}


_TABLES = {
    "time.entry": ("time_entries", ("date", "start", "minutes", "bucket", "activity", "detail", "alongside", "withWhom", "note")),
    "web.person": ("people", ("name", "group", "strength", "note")),
    "web.link": ("links", ("a", "b", "weight")),
    "web.note": ("notes", ("person", "date", "strength", "text")),
}


def materialize(root: Path) -> dict[str, int]:
    """Decrypt the records into private/vault.db so they can be queried with SQL. Returns rows per table."""
    events = read_events(root)
    path = root / PRIVATE / "vault.db"
    path.unlink(missing_ok=True)
    counts = {}
    with closing(sqlite3.connect(path)) as db, db:  # closing() releases the file; the inner "db" commits
        db.execute("CREATE TABLE events (id TEXT PRIMARY KEY, at TEXT, dev TEXT, kind TEXT, key TEXT, op TEXT)")
        db.executemany("INSERT OR IGNORE INTO events VALUES (?,?,?,?,?,?)",
                       [(r["id"], r.get("at"), r.get("dev"), r["kind"], r["key"], r.get("op")) for r in events])
        current = current_records(events)
        for kind, (table, fields) in _TABLES.items():
            columns = ", ".join(f'"{name}"' for name in fields)
            db.execute(f'CREATE TABLE {table} (key TEXT PRIMARY KEY, {columns}, updated_at TEXT)')
            rows = [(key, *[record.get("data", {}).get(name) for name in fields], record.get("at"))
                    for (record_kind, key), record in current.items() if record_kind == kind]
            db.executemany(f'INSERT INTO {table} VALUES ({", ".join("?" * (len(fields) + 2))})', rows)
            counts[table] = len(rows)
    counts["events"] = len(events)
    return counts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("init", "passphrase", "status", "materialize"))
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args(argv)
    root = args.root
    if args.command == "init":
        created = init_vault(root)
        print("Vault created. The passphrase is in records/vault/private/PASSPHRASE.txt." if created else "The vault already exists; nothing changed.")
    elif args.command == "passphrase":
        first = getpass.getpass("New vault passphrase (12 characters or more): ")
        if first != getpass.getpass("Type it again: "):
            raise SystemExit("The two entries differ; nothing changed.")
        rewrap(root, first)
        print("Passphrase changed. Commit records/vault/keyring.json and rebuild so the site uses it.")
    elif args.command == "status":
        events = (root / EVENTS).read_text(encoding="utf-8").count("\n") if (root / EVENTS).is_file() else 0
        print(f"Key on this computer: {'yes' if load_key(root) else 'no'}. Keyring: {'yes' if (root / KEYRING).is_file() else 'no'}. "
              f"Sealed pages: {len(sealed_names(root))}. Stored records: {events}.")
    else:
        print("Rows in private/vault.db: " + ", ".join(f"{name} {count}" for name, count in materialize(root).items()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

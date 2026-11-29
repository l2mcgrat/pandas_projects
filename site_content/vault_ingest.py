"""Store the vault's encrypted records in the repository.

The time tracker and the connections web post each change to ntfy as one encrypted, signed
line. ntfy keeps a message for 12 hours, so this runs hourly in GitHub Actions and appends
every new line with a valid signature to records/vault/events.jsonl. It holds only the
public signing key: it can tell that a line came from an unlocked browser, and cannot read it.

Standard library only (the P-256 check below is plain integer arithmetic), so the workflow
needs no install. ``python -B -m site_content.vault_ingest --dry-run`` reports and writes nothing.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
from pathlib import Path
import re
from typing import Any, Callable
from urllib import request as urllib_request

KEYRING = "records/vault/keyring.json"
EVENTS = "records/vault/events.jsonl"
NTFY = "https://ntfy.sh"
USER_AGENT = "LiamPortfolioVault/1.0"
MAX_LINE = 6000  # characters; ntfy itself refuses bodies over 4,096 bytes
MAX_NEW = 500  # lines accepted per run
_ID = re.compile(r"[0-9a-z]{8,12}-[0-9a-f]{8,16}")
_B64 = re.compile(r"[A-Za-z0-9+/]+={0,2}")

# NIST P-256
_P = 0xFFFFFFFF00000001000000000000000000000000FFFFFFFFFFFFFFFFFFFFFFFF
_N = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551
_B = 0x5AC635D8AA3A93E7B3EBBD55769886BC651D06B0CC53B0F63BCE3C3E27D2604B
_G = (0x6B17D1F2E12C4247F8BCE6E563A440F277037D812DEB33A0F4A13945D898C296,
      0x4FE342E2FE1A7F9B8EE7EB4A7C0F9E162BCE33576B315ECECBB6406837BF51F5)
Point = tuple[int, int] | None


def _add(a: Point, b: Point) -> Point:
    if a is None:
        return b
    if b is None:
        return a
    if a[0] == b[0]:
        if (a[1] + b[1]) % _P == 0:
            return None
        slope = (3 * a[0] * a[0] - 3) * pow(2 * a[1], -1, _P) % _P
    else:
        slope = (b[1] - a[1]) * pow(b[0] - a[0], -1, _P) % _P
    x = (slope * slope - a[0] - b[0]) % _P
    return x, (slope * (a[0] - x) - a[1]) % _P


def _mul(k: int, point: Point) -> Point:
    result: Point = None
    while k:
        if k & 1:
            result = _add(result, point)
        point = _add(point, point)
        k >>= 1
    return result


def verify(public: bytes, message: bytes, signature: bytes) -> bool:
    """ECDSA P-256 with SHA-256. public is the 65-byte uncompressed point; signature is r || s, 64 bytes."""
    if len(public) != 65 or public[0] != 4 or len(signature) != 64:
        return False
    x, y = int.from_bytes(public[1:33], "big"), int.from_bytes(public[33:], "big")
    r, s = int.from_bytes(signature[:32], "big"), int.from_bytes(signature[32:], "big")
    if not (0 < x < _P and 0 < y < _P and (y * y - (x * x * x - 3 * x + _B)) % _P == 0):
        return False
    if not (0 < r < _N and 0 < s < _N):
        return False
    digest = int.from_bytes(hashlib.sha256(message).digest(), "big")
    inverse = pow(s, -1, _N)
    point = _add(_mul(digest * inverse % _N, _G), _mul(r * inverse % _N, (x, y)))
    return point is not None and point[0] % _N == r


def parse_line(text: str, public: bytes) -> dict[str, str] | None:
    """The line as a dict when it has exactly the expected fields and a valid signature, else None."""
    if len(text) > MAX_LINE:
        return None
    try:
        line = json.loads(text)
    except ValueError:
        return None
    if not isinstance(line, dict) or set(line) != {"id", "iv", "ct", "sig"} or not all(isinstance(v, str) for v in line.values()):
        return None
    if not _ID.fullmatch(line["id"]) or not all(_B64.fullmatch(line[name]) for name in ("iv", "ct", "sig")):
        return None
    try:
        signature = base64.b64decode(line["sig"], validate=True)
    except ValueError:
        return None
    message = f"{line['id']}.{line['iv']}.{line['ct']}".encode("utf-8")
    return line if verify(public, message, signature) else None


def fetch_topic(topic: str) -> list[str]:
    """Message bodies ntfy holds for the topic from the last 12 hours."""
    request = urllib_request.Request(f"{NTFY}/{topic}/json?poll=1&since=12h", headers={"User-Agent": USER_AGENT})
    with urllib_request.urlopen(request, timeout=20) as response:
        envelopes = [json.loads(line) for line in response.read().decode("utf-8").splitlines() if line.strip()]
    return [str(e.get("message") or "") for e in envelopes if e.get("event") == "message"]


def run(root: Path, *, dry_run: bool = False, fetch: Callable[[str], list[str]] = fetch_topic,
        log: Callable[[str], None] = print) -> dict[str, int]:
    ring_path = root / KEYRING
    if not ring_path.is_file():
        log("No vault keyring in this repository; nothing to do.")
        return {"added": 0, "known": 0, "rejected": 0}
    ring: dict[str, Any] = json.loads(ring_path.read_text(encoding="utf-8"))
    public = base64.b64decode(ring["signing"]["public"])
    path = root / EVENTS
    existing = path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
    known = set()
    for text in existing:
        try:
            known.add(json.loads(text)["id"])
        except (ValueError, KeyError, TypeError):
            continue
    report = {"added": 0, "known": 0, "rejected": 0}
    fresh: dict[str, dict[str, str]] = {}
    for body in fetch(ring["events"]["topic"]):
        line = parse_line(body.strip(), public)
        if line is None:
            report["rejected"] += 1
        elif line["id"] in known or line["id"] in fresh:
            report["known"] += 1
        elif len(fresh) < MAX_NEW:
            fresh[line["id"]] = line
    report["added"] = len(fresh)
    if fresh and not dry_run:
        lines = existing + [json.dumps(fresh[key], separators=(",", ":")) for key in sorted(fresh)]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    log(f"Vault records{' (dry run)' if dry_run else ''}: {report['added']} added, {report['known']} already stored, "
        f"{report['rejected']} rejected (not signed by the vault).")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    run(Path(__file__).resolve().parents[1], dry_run=args.dry_run)


if __name__ == "__main__":
    main()

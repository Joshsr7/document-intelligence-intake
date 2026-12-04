"""Append only audit log with a hash chain.

Each entry stores the hash of the entry before it, so editing or deleting a past
entry breaks the chain and verify() reports exactly where.
"""

import hashlib
import json
import os
from datetime import datetime, timezone
from typing import List, Tuple

GENESIS = "0" * 64


def now() -> str:
    """Current UTC time as an ISO string."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _digest(entry: dict) -> str:
    body = {k: v for k, v in entry.items() if k != "hash"}
    return hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()


class AuditLog:
    def __init__(self, path: str):
        self.path = path
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)

    def _entries(self) -> List[dict]:
        if not os.path.exists(self.path):
            return []
        with open(self.path, encoding="utf-8") as f:
            return [json.loads(line) for line in f if line.strip()]

    def record(self, user: str, action: str, matter: str, outcome: str, detail: str = "") -> dict:
        """Append one entry. There is no update or delete method on purpose."""
        entries = self._entries()
        entry = {
            "seq": len(entries) + 1,
            "time": now(),
            "user": user,
            "action": action,
            "matter": matter,
            "outcome": outcome,
            "detail": detail,
            "prev": entries[-1]["hash"] if entries else GENESIS,
        }
        entry["hash"] = _digest(entry)
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")
        return entry

    def entries(self, matter: str = None) -> List[dict]:
        return [e for e in self._entries() if matter is None or e["matter"] == matter]

    def verify(self) -> Tuple[bool, str]:
        """Check every link in the chain."""
        prev = GENESIS
        for e in self._entries():
            if e["prev"] != prev or _digest(e) != e["hash"]:
                return False, f"chain broken at entry {e['seq']}"
            prev = e["hash"]
        return True, "chain intact"

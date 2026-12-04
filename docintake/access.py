"""Role and matter based access control. Every service call goes through check()."""

import json
from typing import Dict

from docintake.config import PERMISSIONS


class AccessDenied(Exception):
    pass


class AccessControl:
    def __init__(self, users_path: str):
        with open(users_path, encoding="utf-8") as f:
            self.users: Dict[str, dict] = json.load(f)

    def check(self, user: str, action: str, matter: str) -> dict:
        """Return the user record, or raise AccessDenied with the reason."""
        record = self.users.get(user)
        if record is None:
            raise AccessDenied(f"unknown user {user!r}")
        if record["role"] not in PERMISSIONS.get(action, set()):
            raise AccessDenied(f"role {record['role']} may not {action}")
        if matter not in record["matters"]:
            raise AccessDenied(f"{user} is not assigned to {matter}")
        return record

"""Saves each matter as a JSON file so the CLI keeps state between commands."""

import json
import os

from docintake.models import Matter


class MatterStore:
    def __init__(self, folder: str):
        self.folder = folder
        os.makedirs(folder, exist_ok=True)

    def _path(self, matter_id: str) -> str:
        return os.path.join(self.folder, f"{matter_id}.json")

    def exists(self, matter_id: str) -> bool:
        return os.path.exists(self._path(matter_id))

    def save(self, matter: Matter) -> None:
        with open(self._path(matter.id), "w", encoding="utf-8") as f:
            json.dump(matter.to_dict(), f, indent=2)

    def load(self, matter_id: str) -> Matter:
        if not self.exists(matter_id):
            raise KeyError(f"Matter {matter_id} has not been ingested")
        with open(self._path(matter_id), encoding="utf-8") as f:
            return Matter.from_dict(json.load(f))

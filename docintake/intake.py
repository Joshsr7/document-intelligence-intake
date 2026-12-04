"""Intake Service: register each document, split pages, classify type, catch unreadable files."""

import hashlib
import os
import re
from datetime import date
from typing import List, Tuple

from docintake.config import READABLE_SHARE
from docintake.models import Document

PAGE_MARK = re.compile(r"^-{3}\s*page\s+(\d+)\s*-{3}\s*$", re.I | re.M)

# First matching rule wins. Each rule is (document type, words that must appear).
TYPE_RULES = [
    ("court_filing", ["in the circuit court"]),
    ("intake_form", ["client intake form"]),
    ("incident_report", ["incident report"]),
    ("medical_note", ["diagnosis"]),
    ("insurer_letter", ["claim number"]),
    ("email", ["from:", "subject:"]),
]

ALLOWED_EXTENSIONS = {".txt"}


def split_pages(text: str) -> List[str]:
    """Split text on '--- page N ---' markers. No markers means one page."""
    parts = PAGE_MARK.split(text)
    if len(parts) == 1:
        return [text]
    return [parts[i + 1] for i in range(1, len(parts) - 1, 2)]


def classify(text: str) -> str:
    lowered = text.lower()
    for doc_type, words in TYPE_RULES:
        if all(w in lowered for w in words):
            return doc_type
    return "unknown"


def is_readable(text: str) -> bool:
    stripped = text.strip()
    if len(stripped) < 20:
        return False
    normal = sum(ch.isalnum() or ch.isspace() or ch in ".,:;-/#'()&" for ch in stripped)
    return normal / len(stripped) >= READABLE_SHARE


def register_bundle(matter_id: str, folder: str, source: str) -> Tuple[List[Document], List[str]]:
    """Register every file in a bundle folder. Returns (documents, rejected file messages)."""
    documents, rejected, seen = [], [], {}
    for name in sorted(os.listdir(folder)):
        path = os.path.join(folder, name)
        if not os.path.isfile(path):
            continue
        if os.path.splitext(name)[1].lower() not in ALLOWED_EXTENSIONS:
            rejected.append(f"{name}: only .txt files are accepted in the prototype")
            continue
        with open(path, encoding="utf-8", errors="replace") as f:
            text = f.read()
        digest = hashlib.sha256(text.encode()).hexdigest()
        doc_id = f"{matter_id}_D{len(documents) + 1:02d}"
        if digest in seen:
            status, doc_type, pages = "duplicate", "duplicate", []
        elif not is_readable(text):
            status, doc_type, pages = "unreadable", "unknown", []
        else:
            status, doc_type, pages = "registered", classify(text), split_pages(text)
        documents.append(Document(doc_id, matter_id, name, source, date.today().isoformat(),
                                  doc_type, status, digest, pages))
        seen.setdefault(digest, doc_id)
    return documents, rejected

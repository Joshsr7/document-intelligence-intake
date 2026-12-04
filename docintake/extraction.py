"""Extraction Service: pull source linked candidate facts out of registered documents.

The prototype uses explicit rules instead of a GenAI model so every result can be
reproduced and traced. It sits behind the same interface the design gave the GenAI
Extraction Service: registered documents in, candidate facts with source references out.
"""

import re
from datetime import datetime
from typing import List, Optional

from docintake.config import LABELED_CONFIDENCE, NARRATIVE_CONFIDENCE
from docintake.models import CandidateFact, Document, SourceReference

# Labels that introduce each field, as "Label: value".
LABELS = {
    "claimant_name": ["claimant name", "claimant", "client name", "patient", "injured party"],
    "incident_date": ["date of incident", "incident date", "date of loss", "date of accident"],
    "incident_location": ["incident location", "location of incident", "location"],
    "injury": ["reported injury", "injuries", "injury", "diagnosis"],
    "opposing_party": ["opposing party", "at fault party", "other driver", "property owner"],
    "insurer": ["insurance company", "insurer", "carrier"],
    "claim_number": ["claim number", "claim no", "claim #"],
}

MONTHS = "january|february|march|april|may|june|july|august|september|october|november|december"
DATE_TEXT = rf"(?:\d{{4}}-\d{{2}}-\d{{2}}|\d{{1,2}}/\d{{1,2}}/\d{{4}}|(?:{MONTHS})\s+\d{{1,2}},?\s+\d{{4}})"
NARRATIVE_DATE = re.compile(
    rf"\b(?:injured|hurt|fell|accident|collision|crash)\b[^.\n]*?\bon\s+({DATE_TEXT})", re.I)


def normalize_date(text: str) -> Optional[str]:
    """Turn any supported date format into YYYY-MM-DD, or None."""
    cleaned = re.sub(r"\s+", " ", text.replace(",", "")).strip()
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%B %d %Y"):
        try:
            return datetime.strptime(cleaned, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def normalize(field: str, value: str) -> str:
    """Comparison form of a value: dates in ISO, text lowercased without punctuation."""
    if field == "incident_date":
        return normalize_date(value) or value.strip().lower()
    if field == "claim_number":
        return re.sub(r"[^a-z0-9]", "", value.lower())
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", value.lower())).strip()


def _label_pattern(label: str) -> re.Pattern:
    return re.compile(rf"^\s*{re.escape(label)}\s*:\s*(.+?)\s*$", re.I)


PATTERNS = [(field, _label_pattern(label)) for field, labels in LABELS.items() for label in labels]


def extract_document(doc: Document, start_id: int) -> List[CandidateFact]:
    """Return every candidate fact found in one document."""
    facts: List[CandidateFact] = []

    def add(field: str, value: str, conf: float, method: str, page: int, line_no: int, line: str):
        facts.append(CandidateFact(
            id=f"F{start_id + len(facts):03d}", field=field, value=value,
            normalized=normalize(field, value), confidence=conf, method=method,
            source=SourceReference(doc.id, page, line_no, line.strip())))

    for page_no, page in enumerate(doc.pages, 1):
        for line_no, line in enumerate(page.splitlines(), 1):
            matched_field = None
            for field, pattern in PATTERNS:
                m = pattern.match(line)
                if m:
                    value = m.group(1)
                    if field == "incident_date" and normalize_date(value) is None:
                        break
                    add(field, value, LABELED_CONFIDENCE, "labeled", page_no, line_no, line)
                    matched_field = field
                    break
            if matched_field is None:
                m = NARRATIVE_DATE.search(line)
                if m:
                    add("incident_date", m.group(1), NARRATIVE_CONFIDENCE, "narrative",
                        page_no, line_no, line)
    return facts


def extract_matter(documents: List[Document]) -> List[CandidateFact]:
    """Extract from every registered document. Unreadable and duplicate files are skipped."""
    facts: List[CandidateFact] = []
    for doc in documents:
        if doc.status == "registered":
            facts.extend(extract_document(doc, len(facts) + 1))
    return facts

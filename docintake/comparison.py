"""Comparison and Flagging: missing, duplicate, conflicting, low confidence, and document problems.

Comparison rules
- Facts for the same field are compared on their normalized value.
- Same normalized value in two or more places: one duplicate flag that groups them.
  It is informational and closes when staff approve one of them.
- Different normalized values: one conflict flag linking every fact and document involved.
  It stays open until staff resolve it. On a high risk field it blocks readiness.
- A required field with no candidate at all: a missing flag, which becomes an open question.
- Confidence below the threshold: a low confidence flag on that fact.
The comparer never picks a winner on its own.
"""

from collections import defaultdict
from typing import List

from docintake.config import CONFIDENCE_THRESHOLD, HIGH_RISK_FIELDS, REQUIRED_FIELDS
from docintake.models import CandidateFact, Document, Flag


def build_flags(documents: List[Document], facts: List[CandidateFact]) -> List[Flag]:
    flags: List[Flag] = []

    def add(kind, field, fact_ids, doc_ids, message):
        flags.append(Flag(f"FL{len(flags) + 1:02d}", kind, field, fact_ids, doc_ids,
                          field in HIGH_RISK_FIELDS, message))

    for doc in documents:
        if doc.status == "unreadable":
            add("unreadable", None, [], [doc.id], f"{doc.filename} could not be read. Request a clearer copy.")
        elif doc.status == "duplicate":
            add("duplicate", None, [], [doc.id], f"{doc.filename} is an exact copy of another document and was not extracted.")
        elif doc.doc_type == "unknown":
            add("unknown_type", None, [], [doc.id], f"{doc.filename} has no recognized document type. Staff should label it.")

    by_field = defaultdict(list)
    for fact in facts:
        by_field[fact.field].append(fact)

    for field in REQUIRED_FIELDS:
        group = by_field.get(field, [])
        if not group:
            add("missing", field, [], [], f"No document gives the {field.replace('_', ' ')}. Open question for the client.")
            continue
        values = defaultdict(list)
        for fact in group:
            values[fact.normalized].append(fact)
        if len(values) > 1:
            shown = "; ".join(f"'{fs[0].value}' in {', '.join(sorted({f.source.document_id for f in fs}))}"
                              for fs in values.values())
            add("conflict", field, [f.id for f in group],
                sorted({f.source.document_id for f in group}),
                f"Documents disagree on {field.replace('_', ' ')}: {shown}")
        for fs in values.values():
            if len(fs) > 1:
                add("duplicate", field, [f.id for f in fs], sorted({f.source.document_id for f in fs}),
                    f"'{fs[0].value}' appears {len(fs)} times. Grouped as one fact.")

    for fact in facts:
        if fact.confidence < CONFIDENCE_THRESHOLD:
            add("low_confidence", fact.field, [fact.id], [fact.source.document_id],
                f"{fact.field.replace('_', ' ')} '{fact.value}' was read from a sentence, "
                f"confidence {fact.confidence:.2f}. Confirm before approving.")
    return flags

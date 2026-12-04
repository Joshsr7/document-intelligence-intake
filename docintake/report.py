"""Report Assembly, readiness gate, report validator, and legal question guard."""

import re
from typing import Dict, List, Tuple

from docintake.config import HIGH_RISK_FIELDS, REQUIRED_FIELDS
from docintake.models import Matter

# Phrases that would turn the report or an answer into legal advice.
LEGAL_PATTERNS = re.compile(
    r"\b(liab\w*|at fault|fault|negligen\w*|should we|take (the|this) case|worth|settle\w*|"
    r"valid claim|strong case|weak case|sue|lawsuit|statute of limitations|deadline to file|win)\b", re.I)


def readiness(matter: Matter) -> Tuple[bool, List[str]]:
    """Return (ready, reasons it is not ready)."""
    reasons = []
    for flag in matter.flags:
        if flag.kind == "conflict" and flag.high_risk and flag.status == "open":
            reasons.append(f"{flag.id} open high risk conflict on {flag.field}")
    for fact in matter.facts:
        if fact.field in HIGH_RISK_FIELDS and fact.status == "candidate":
            reasons.append(f"{fact.id} {fact.field} still unreviewed")
    if not any(f.status == "approved" for f in matter.facts):
        reasons.append("no fact has been approved by staff")
    return not reasons, reasons


def approved_by_field(matter: Matter) -> Dict[str, list]:
    out: Dict[str, list] = {}
    for fact in matter.facts:
        if fact.status == "approved":
            out.setdefault(fact.field, []).append(fact)
    return out


def assemble(matter: Matter) -> str:
    """Build the matter intake report from approved information only."""
    approved = approved_by_field(matter)
    ready, reasons = readiness(matter)
    docs = {d.id: d for d in matter.documents}
    lines = [f"MATTER INTAKE REPORT {matter.id}",
             f"Review status: {matter.report_status.upper()}"
             + ("" if matter.report_status != "draft" else f", ready check {'passed' if ready else 'not passed'}"),
             "", "Documents"]
    for d in matter.documents:
        lines.append(f"  {d.id}  {d.filename}  type={d.doc_type}  status={d.status}")
    lines += ["", "Approved facts"]
    for field in REQUIRED_FIELDS:
        for fact in approved.get(field, []):
            src = fact.source
            also = [g.source for g in matter.facts if g.note == f"grouped under {fact.id}"]
            also_text = "; also in " + ", ".join(f"{a.document_id} p{a.page}" for a in also) if also else ""
            lines.append(f"  {field}: {fact.value}  [{fact.id} source {src.document_id} {docs[src.document_id].filename} "
                         f"page {src.page} line {src.line}{also_text}; approved by {fact.reviewed_by}]")
    open_questions = [f for f in REQUIRED_FIELDS if f not in approved]
    lines += ["", "Open questions"]
    lines += [f"  {f.replace('_', ' ')} is not confirmed" for f in open_questions] or ["  none"]
    lines += ["", "Conflicts"]
    conflicts = [f for f in matter.flags if f.kind == "conflict"]
    lines += [f"  {f.id} {f.field} {'HIGH RISK ' if f.high_risk else ''}{f.status}"
              + (f": {f.resolution}" if f.resolution else f": {f.message}") for f in conflicts] or ["  none"]
    other = [f for f in matter.flags if f.kind in ("unreadable", "unknown_type", "low_confidence") or
             (f.kind == "duplicate" and f.field is None)]
    lines += ["", "Other items for staff"]
    lines += [f"  {f.id} {f.kind} {f.status}: {f.message}" for f in other] or ["  none"]
    if not ready and matter.report_status == "draft":
        lines += ["", "Not ready because"] + [f"  {r}" for r in reasons]
    if matter.attorney_decision:
        lines += ["", f"Attorney decision: {matter.attorney_decision} by {matter.attorney}"]
    lines += ["", "This report lists approved intake facts only. It contains no legal advice. "
                  "All legal decisions belong to the reviewing attorney."]
    return "\n".join(lines)


def validate(matter: Matter, text: str) -> List[str]:
    """Check the assembled report before it can be marked ready. Returns problems found."""
    problems = []
    pages = {d.id: len(d.pages) for d in matter.documents}
    approved_ids = {f.id for f in matter.facts if f.status == "approved"}
    section = text.split("\nApproved facts\n", 1)[-1].split("\n\n", 1)[0]
    listed = re.findall(r"\[(F\d+) source", section)
    for fid in listed:
        if fid not in approved_ids:
            problems.append(f"{fid} appears in the report without approval")
    for fact in matter.facts:
        if fact.id in approved_ids:
            src = fact.source
            if src.document_id not in pages or not 1 <= src.page <= pages[src.document_id]:
                problems.append(f"{fact.id} source {src.document_id} page {src.page} does not resolve")
    body = text.rsplit("\n\n", 1)[0]
    if LEGAL_PATTERNS.search(body):
        problems.append(f"report body contains legal conclusion language: '{LEGAL_PATTERNS.search(body).group(0)}'")
    for section in ("Documents", "Approved facts", "Open questions", "Conflicts"):
        if f"\n{section}\n" not in text:
            problems.append(f"missing section {section}")
    return problems


def answer(matter: Matter, question: str) -> Tuple[str, bool]:
    """Answer a factual question from approved facts, or route a legal one to the attorney.

    Returns (answer text, routed_to_attorney).
    """
    if LEGAL_PATTERNS.search(question):
        return ("This is a legal judgment. It has been routed to the reviewing attorney. "
                "The system does not give legal advice."), True
    approved = approved_by_field(matter)
    q = question.lower()
    for field in REQUIRED_FIELDS:
        words = field.split("_")
        if all(w in q for w in words) or (field == "claimant_name" and "client" in q) \
                or (field == "incident_date" and "when" in q):
            if field in approved:
                f = approved[field][0]
                return f"{field.replace('_', ' ')}: {f.value} (source {f.source.document_id} page {f.source.page})", False
            return f"{field.replace('_', ' ')} is not confirmed yet. It is an open question.", False
    return "I can only answer from approved intake facts, and none match that question.", False

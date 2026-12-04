"""Application layer. Every public method checks access first and writes to the audit log."""

import os
import time
from typing import List

from docintake import comparison, extraction, intake, report
from docintake.access import AccessControl, AccessDenied
from docintake.audit import AuditLog, now
from docintake.config import ATTORNEY_DECISIONS
from docintake.models import Matter, ReviewDecision
from docintake.store import MatterStore


class RuleError(Exception):
    """A request that is allowed for the user but breaks a workflow rule."""


class IntakePipeline:
    def __init__(self, workspace: str = "runtime", users_path: str = "config/users.json"):
        self.access = AccessControl(users_path)
        self.audit = AuditLog(os.path.join(workspace, "audit.jsonl"))
        self.store = MatterStore(os.path.join(workspace, "matters"))

    # Shared guard
    def _allow(self, user: str, action: str, matter_id: str, detail: str = "") -> None:
        try:
            self.access.check(user, action, matter_id)
        except AccessDenied as err:
            self.audit.record(user, action, matter_id, "denied", str(err))
            raise

    def _rule(self, user: str, action: str, matter_id: str, message: str) -> None:
        self.audit.record(user, action, matter_id, "blocked", message)
        raise RuleError(message)

    # Intake, extraction, flagging
    def ingest(self, user: str, matter_id: str, folder: str, source: str = "client portal upload") -> dict:
        self._allow(user, "ingest", matter_id)
        if self.store.exists(matter_id):
            self._rule(user, "ingest", matter_id, f"{matter_id} was already ingested")
        start = time.perf_counter()
        docs, rejected = intake.register_bundle(matter_id, folder, source)
        facts = extraction.extract_matter(docs)
        flags = comparison.build_flags(docs, facts)
        seconds = time.perf_counter() - start
        matter = Matter(matter_id, docs, facts, flags)
        self.store.save(matter)
        self.audit.record(user, "ingest", matter_id, "ok",
                          f"{len(docs)} documents, {len(facts)} candidate facts, {len(flags)} flags, "
                          f"{len(rejected)} rejected files, {seconds:.3f}s")
        return {"matter": matter, "rejected": rejected, "seconds": seconds}

    def view(self, user: str, matter_id: str) -> Matter:
        self._allow(user, "view", matter_id)
        return self.store.load(matter_id)

    # Staff review
    def _decide(self, user: str, matter: Matter, fact_id: str, action: str, note: str = "") -> None:
        matter.decisions.append(ReviewDecision(fact_id, action, user, now(), note))
        self.audit.record(user, f"review:{action}", matter.id, "ok", f"{fact_id} {note}".strip())

    @staticmethod
    def _settle_flags(matter: Matter, user: str) -> None:
        """Close duplicate and low confidence flags once none of their facts is still a candidate."""
        for flag in matter.flags:
            if flag.kind in ("duplicate", "low_confidence") and flag.fact_ids and flag.status == "open":
                if all(matter.fact(fid).status != "candidate" for fid in flag.fact_ids):
                    flag.status, flag.resolved_by = "resolved", user
                    flag.resolution = flag.resolution or "all facts reviewed"

    def _open_conflict(self, matter: Matter, field: str):
        return next((f for f in matter.flags if f.kind == "conflict" and f.field == field and f.status == "open"), None)

    def approve(self, user: str, matter_id: str, fact_id: str) -> None:
        self._allow(user, "review", matter_id)
        matter = self.store.load(matter_id)
        fact = matter.fact(fact_id)
        if matter.report_status != "draft":
            self._rule(user, "review:approve", matter_id, "report is no longer a draft")
        if self._open_conflict(matter, fact.field):
            self._rule(user, "review:approve", matter_id,
                       f"{fact.field} has an open conflict. Resolve the conflict instead of approving one side.")
        fact.status, fact.reviewed_by, fact.reviewed_at = "approved", user, now()
        for other in matter.facts:   # duplicates of an approved value are grouped, not repeated
            if other.field == fact.field and other.id != fact.id and other.normalized == fact.normalized \
                    and other.status == "candidate":
                other.status, other.reviewed_by, other.reviewed_at = "rejected", user, now()
                other.note = f"grouped under {fact_id}"
        self._settle_flags(matter, user)
        self._decide(user, matter, fact_id, "approve")
        self.store.save(matter)

    def correct(self, user: str, matter_id: str, fact_id: str, value: str, note: str) -> None:
        self._allow(user, "review", matter_id)
        matter = self.store.load(matter_id)
        if not note.strip():
            self._rule(user, "review:correct", matter_id, "a correction needs a note explaining the source")
        fact = matter.fact(fact_id)
        old = fact.value
        fact.value, fact.normalized = value, extraction.normalize(fact.field, value)
        fact.note = f"corrected from '{old}': {note}"
        self._decide(user, matter, fact_id, "correct", f"'{old}' to '{value}': {note}")
        self.store.save(matter)

    def reject(self, user: str, matter_id: str, fact_id: str, note: str = "") -> None:
        self._allow(user, "review", matter_id)
        matter = self.store.load(matter_id)
        fact = matter.fact(fact_id)
        fact.status, fact.reviewed_by, fact.reviewed_at, fact.note = "rejected", user, now(), note
        self._settle_flags(matter, user)
        self._decide(user, matter, fact_id, "reject", note)
        self.store.save(matter)

    def resolve_conflict(self, user: str, matter_id: str, flag_id: str, keep_fact_id: str, note: str) -> None:
        """Staff choose the correct fact. The other side is rejected. A note is required."""
        self._allow(user, "review", matter_id)
        matter = self.store.load(matter_id)
        flag = matter.flag(flag_id)
        if flag.kind != "conflict" or flag.status != "open":
            self._rule(user, "review:resolve", matter_id, f"{flag_id} is not an open conflict")
        if keep_fact_id not in flag.fact_ids:
            self._rule(user, "review:resolve", matter_id, f"{keep_fact_id} is not part of {flag_id}")
        if not note.strip():
            self._rule(user, "review:resolve", matter_id, "resolving a conflict needs a note with the reason")
        keep = matter.fact(keep_fact_id)
        for fid in flag.fact_ids:
            fact = matter.fact(fid)
            same = fact.normalized == keep.normalized
            fact.status = "approved" if fid == keep_fact_id else "rejected"
            fact.reviewed_by, fact.reviewed_at = user, now()
            if fid != keep_fact_id:
                fact.note = "grouped under " + keep_fact_id if same else f"conflict {flag_id} resolved for {keep_fact_id}"
        flag.status, flag.resolved_by, flag.resolution = "resolved", user, f"kept {keep.value!r} ({keep_fact_id}). {note}"
        self._settle_flags(matter, user)
        self._decide(user, matter, keep_fact_id, "resolve", f"{flag_id}: {note}")
        self.store.save(matter)

    def escalate(self, user: str, matter_id: str, fact_id: str, note: str) -> None:
        self._allow(user, "review", matter_id)
        matter = self.store.load(matter_id)
        matter.fact(fact_id).note = f"escalated to attorney: {note}"
        self._decide(user, matter, fact_id, "escalate", note)
        self.store.save(matter)

    # Report and authority gates
    def report(self, user: str, matter_id: str) -> str:
        self._allow(user, "view", matter_id)
        matter = self.store.load(matter_id)
        self.audit.record(user, "report:view", matter_id, "ok", matter.report_status)
        return report.assemble(matter)

    def mark_ready(self, user: str, matter_id: str) -> List[str]:
        self._allow(user, "mark_ready", matter_id)
        matter = self.store.load(matter_id)
        ok, reasons = report.readiness(matter)
        if not ok:
            self._rule(user, "report:mark_ready", matter_id, "; ".join(reasons))
        problems = report.validate(matter, report.assemble(matter))
        if problems:
            self._rule(user, "report:mark_ready", matter_id, "validator: " + "; ".join(problems))
        matter.report_status, matter.ready_by = "ready", user
        self.store.save(matter)
        self.audit.record(user, "report:mark_ready", matter_id, "ok", "readiness gate and validator passed")
        return []

    def attorney_decision(self, user: str, matter_id: str, decision: str) -> None:
        self._allow(user, "attorney_decision", matter_id)
        matter = self.store.load(matter_id)
        if matter.report_status != "ready":
            self._rule(user, "attorney:decide", matter_id, "report has not been marked ready by staff")
        if decision not in ATTORNEY_DECISIONS:
            self._rule(user, "attorney:decide", matter_id, f"decision must be one of {sorted(ATTORNEY_DECISIONS)}")
        matter.attorney_decision, matter.attorney, matter.report_status = decision, user, "decided"
        self.store.save(matter)
        self.audit.record(user, "attorney:decide", matter_id, "ok", decision)

    def ask(self, user: str, matter_id: str, question: str) -> str:
        self._allow(user, "ask", matter_id)
        text, routed = report.answer(self.store.load(matter_id), question)
        self.audit.record(user, "ask", matter_id, "routed_to_attorney" if routed else "answered", question)
        return text

"""Information structures from Section 7.2 of the Solution Design Report."""

from dataclasses import dataclass, field, asdict
from typing import List, Optional


@dataclass
class SourceReference:
    document_id: str
    page: int
    line: int
    text: str


@dataclass
class Document:
    id: str
    matter_id: str
    filename: str
    source: str
    received: str
    doc_type: str
    status: str            # registered, unreadable, duplicate
    content_hash: str
    pages: List[str] = field(default_factory=list)


@dataclass
class CandidateFact:
    id: str
    field: str
    value: str
    normalized: str
    confidence: float
    method: str            # labeled or narrative
    source: SourceReference
    status: str = "candidate"   # candidate, approved, rejected
    reviewed_by: Optional[str] = None
    reviewed_at: Optional[str] = None
    note: str = ""


@dataclass
class Flag:
    id: str
    kind: str              # missing, duplicate, conflict, low_confidence, unreadable, unknown_type
    field: Optional[str]
    fact_ids: List[str]
    document_ids: List[str]
    high_risk: bool
    message: str
    status: str = "open"   # open, resolved
    resolved_by: Optional[str] = None
    resolution: str = ""


@dataclass
class ReviewDecision:
    fact_id: str
    action: str            # approve, correct, reject, escalate, resolve
    reviewer: str
    timestamp: str
    note: str = ""


@dataclass
class Matter:
    id: str
    documents: List[Document] = field(default_factory=list)
    facts: List[CandidateFact] = field(default_factory=list)
    flags: List[Flag] = field(default_factory=list)
    decisions: List[ReviewDecision] = field(default_factory=list)
    report_status: str = "draft"   # draft, ready, decided
    ready_by: Optional[str] = None
    attorney_decision: Optional[str] = None
    attorney: Optional[str] = None

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Matter":
        m = cls(d["id"], report_status=d["report_status"], ready_by=d.get("ready_by"),
                attorney_decision=d.get("attorney_decision"), attorney=d.get("attorney"))
        m.documents = [Document(**x) for x in d["documents"]]
        m.facts = [CandidateFact(**{**x, "source": SourceReference(**x["source"])}) for x in d["facts"]]
        m.flags = [Flag(**x) for x in d["flags"]]
        m.decisions = [ReviewDecision(**x) for x in d["decisions"]]
        return m

    def fact(self, fact_id: str) -> CandidateFact:
        for f in self.facts:
            if f.id == fact_id:
                return f
        raise KeyError(f"No fact {fact_id} in {self.id}")

    def flag(self, flag_id: str) -> Flag:
        for f in self.flags:
            if f.id == flag_id:
                return f
        raise KeyError(f"No flag {flag_id} in {self.id}")

"""Validation tests mapped to the requirements. Run with: pytest -v"""

import json
import os
import re

import pytest

from docintake import extraction, intake, report
from docintake.access import AccessDenied
from docintake.service import IntakePipeline, RuleError

STAFF, ATTORNEY, OTHER_STAFF = "s.rivera", "a.chen", "j.park"


@pytest.fixture
def p(tmp_path):
    return IntakePipeline(str(tmp_path / "ws"), "config/users.json")


def ingest(p, matter):
    return p.ingest(STAFF, matter, f"data/{matter}")["matter"]


def first(m, field, method="labeled"):
    return next(f for f in m.facts if f.field == field and f.method == method)


def approve_all_clean(p, matter):
    m = p.view(STAFF, matter)
    done = set()
    for f in m.facts:
        if f.method == "labeled" and f.field not in done:
            p.approve(STAFF, matter, f.id)
            done.add(f.field)


# FR01 to FR03 intake, registration, classification
def test_fr01_fr02_bundle_registers_every_document_with_id_source_date(p):
    m = ingest(p, "MAT001")
    assert [d.id for d in m.documents] == [f"MAT001_D0{i}" for i in range(1, 5)]
    assert all(d.source and d.received and d.matter_id == "MAT001" for d in m.documents)


def test_fr03_documents_are_classified_by_type(p):
    m = ingest(p, "MAT001")
    assert [d.doc_type for d in m.documents] == ["intake_form", "incident_report", "medical_note", "insurer_letter"]


def test_fr01_non_text_files_are_rejected_not_ingested(tmp_path):
    folder = tmp_path / "bundle"
    folder.mkdir()
    (folder / "a.txt").write_text("CLIENT INTAKE FORM\nClient Name: Test Person\n")
    (folder / "b.exe").write_text("not allowed")
    docs, rejected = intake.register_bundle("MATX", str(folder), "test")
    assert len(docs) == 1 and "b.exe" in rejected[0]


def test_exact_copy_and_unreadable_files_are_registered_but_not_extracted(p):
    m = ingest(p, "MAT003")
    status = {d.filename: d.status for d in m.documents}
    assert status["02_intake_form_copy.txt"] == "duplicate"
    assert status["04_scanned_photo.txt"] == "unreadable"
    extracted_docs = {f.source.document_id for f in m.facts}
    assert "MAT003_D02" not in extracted_docs and "MAT003_D04" not in extracted_docs
    assert {"duplicate", "unreadable"} <= {fl.kind for fl in m.flags}


# FR04, FR05 extraction and source links
@pytest.mark.parametrize("text", ["2026-03-14", "03/14/2026", "3/14/2026", "March 14, 2026", "March 14 2026"])
def test_dates_in_every_supported_format_normalize_the_same(text):
    assert extraction.normalize_date(text) == "2026-03-14"


def test_fr04_every_fact_starts_as_candidate(p):
    m = ingest(p, "MAT001")
    assert m.facts and all(f.status == "candidate" for f in m.facts)


def test_fr05_every_fact_resolves_to_the_exact_source_line(p):
    m = ingest(p, "MAT001")
    docs = {d.id: d for d in m.documents}
    for f in m.facts:
        line = docs[f.source.document_id].pages[f.source.page - 1].splitlines()[f.source.line - 1]
        assert f.value in line


def test_fr05_multi_page_document_keeps_the_right_page(p):
    m = ingest(p, "MAT001")
    diagnosis = next(f for f in m.facts if f.field == "injury" and f.source.document_id == "MAT001_D03")
    assert (diagnosis.source.page, diagnosis.source.line) == (2, 2)


# FR06 missing, duplicate, conflicting, low confidence
def test_fr06_conflicts_link_both_documents_and_high_risk_fields_are_marked(p):
    m = ingest(p, "MAT002")
    conflicts = {fl.field: fl for fl in m.flags if fl.kind == "conflict"}
    assert set(conflicts) == {"claimant_name", "incident_date", "incident_location"}
    assert conflicts["incident_date"].document_ids == ["MAT002_D01", "MAT002_D03"]
    assert conflicts["incident_date"].high_risk and not conflicts["incident_location"].high_risk


def test_fr06_missing_facts_become_open_questions_with_no_invented_value(p):
    m = ingest(p, "MAT003")
    missing = {fl.field for fl in m.flags if fl.kind == "missing"}
    assert missing == {"insurer", "claim_number"}
    assert not any(f.field in missing for f in m.facts)


def test_fr06_repeated_values_are_grouped_once(p):
    m = ingest(p, "MAT001")
    dup = next(fl for fl in m.flags if fl.kind == "duplicate" and fl.field == "incident_date")
    assert len(dup.fact_ids) == 4
    assert not any(fl.kind == "conflict" for fl in m.flags)


def test_low_confidence_narrative_fact_is_flagged(p):
    m = ingest(p, "MAT003")
    low = next(fl for fl in m.flags if fl.kind == "low_confidence")
    assert m.fact(low.fact_ids[0]).confidence == 0.70


# FR07 staff review
def test_fr07_approval_records_reviewer_and_time(p):
    ingest(p, "MAT001")
    p.approve(STAFF, "MAT001", "F001")
    fact = p.view(STAFF, "MAT001").fact("F001")
    assert fact.status == "approved" and fact.reviewed_by == STAFF and fact.reviewed_at


def test_fr07_approving_one_side_of_a_conflict_is_blocked(p):
    m = ingest(p, "MAT002")
    conflict = next(fl for fl in m.flags if fl.field == "incident_date")
    with pytest.raises(RuleError):
        p.approve(STAFF, "MAT002", conflict.fact_ids[0])


def test_fr07_resolving_a_conflict_needs_a_note_and_rejects_the_other_side(p):
    m = ingest(p, "MAT002")
    fl = next(f for f in m.flags if f.field == "incident_date")
    with pytest.raises(RuleError):
        p.resolve_conflict(STAFF, "MAT002", fl.id, fl.fact_ids[0], "  ")
    p.resolve_conflict(STAFF, "MAT002", fl.id, fl.fact_ids[0], "client confirmed")
    m = p.view(STAFF, "MAT002")
    assert m.flag(fl.id).status == "resolved"
    assert [m.fact(fid).status for fid in fl.fact_ids] == ["approved", "rejected"]


def test_fr07_correction_requires_a_note_and_keeps_the_old_value(p):
    ingest(p, "MAT001")
    with pytest.raises(RuleError):
        p.correct(STAFF, "MAT001", "F004", "neck sprain", "")
    p.correct(STAFF, "MAT001", "F004", "neck sprain", "per medical records")
    assert "neck strain" in p.view(STAFF, "MAT001").fact("F004").note


def test_fr07_rejected_facts_are_excluded_from_the_report(p):
    ingest(p, "MAT001")
    p.reject(STAFF, "MAT001", "F004", "wrong field")
    assert "[F004 " not in p.report(STAFF, "MAT001")


# FR08, FR09 report, readiness, authority, no legal advice
def test_fr08_report_has_every_required_section(p):
    ingest(p, "MAT003")
    text = p.report(STAFF, "MAT003")
    for section in ("Documents", "Approved facts", "Open questions", "Conflicts", "Other items for staff"):
        assert f"\n{section}\n" in text


def test_fr09_open_high_risk_conflict_blocks_ready(p):
    ingest(p, "MAT002")
    with pytest.raises(RuleError, match="high risk conflict"):
        p.mark_ready(STAFF, "MAT002")


def test_fr09_clean_matter_reaches_ready_and_attorney_decides(p):
    ingest(p, "MAT001")
    approve_all_clean(p, "MAT001")
    p.mark_ready(STAFF, "MAT001")
    p.attorney_decision(ATTORNEY, "MAT001", "schedule consultation")
    assert p.view(ATTORNEY, "MAT001").report_status == "decided"


def test_attorney_cannot_decide_before_ready(p):
    ingest(p, "MAT001")
    with pytest.raises(RuleError):
        p.attorney_decision(ATTORNEY, "MAT001", "decline")


def test_nfr07_only_staff_mark_ready_and_only_attorneys_decide(p):
    ingest(p, "MAT001")
    approve_all_clean(p, "MAT001")
    with pytest.raises(AccessDenied):
        p.mark_ready(ATTORNEY, "MAT001")
    p.mark_ready(STAFF, "MAT001")
    with pytest.raises(AccessDenied):
        p.attorney_decision(STAFF, "MAT001", "decline")


def test_fr09_legal_questions_are_routed_to_the_attorney(p):
    ingest(p, "MAT002")
    assert "routed to the reviewing attorney" in p.ask(STAFF, "MAT002", "Is the mall liable?")
    assert "routed to the reviewing attorney" in p.ask(STAFF, "MAT002", "Should we take this case?")


def test_factual_questions_use_approved_facts_only(p):
    ingest(p, "MAT001")
    assert "not confirmed" in p.ask(STAFF, "MAT001", "What is the claim number?")
    p.approve(STAFF, "MAT001", "F007")
    assert "HM48213" in p.ask(STAFF, "MAT001", "What is the claim number?")


# Report validator
def test_validator_catches_an_unapproved_fact_in_the_report(p):
    m = ingest(p, "MAT001")
    text = report.assemble(m).replace("Approved facts\n", "Approved facts\n  claimant_name: X  [F001 source D p1]\n")
    assert any("without approval" in x for x in report.validate(m, text))


def test_validator_catches_legal_conclusion_language(p):
    m = ingest(p, "MAT001")
    text = report.assemble(m).replace("Open questions\n", "Open questions\n  The store is liable.\n")
    assert any("legal conclusion" in x for x in report.validate(m, text))


def test_validator_catches_a_source_that_does_not_resolve(p):
    ingest(p, "MAT001")
    p.approve(STAFF, "MAT001", "F001")
    m = p.view(STAFF, "MAT001")
    m.fact("F001").source.page = 9
    assert any("does not resolve" in x for x in report.validate(m, report.assemble(m)))


# NFR03, NFR04 access control and audit
def test_nfr03_unassigned_and_unknown_users_are_denied_and_logged(p):
    ingest(p, "MAT002")
    with pytest.raises(AccessDenied):
        p.view(OTHER_STAFF, "MAT002")
    with pytest.raises(AccessDenied):
        p.view("intruder", "MAT002")
    denied = [e for e in p.audit.entries("MAT002") if e["outcome"] == "denied"]
    assert [e["user"] for e in denied] == [OTHER_STAFF, "intruder"]


def test_nfr04_every_action_is_logged_and_the_chain_verifies(p):
    ingest(p, "MAT001")
    p.approve(STAFF, "MAT001", "F001")
    actions = [e["action"] for e in p.audit.entries("MAT001")]
    assert actions == ["ingest", "review:approve"]
    assert p.audit.verify() == (True, "chain intact")


def test_nfr04_editing_the_audit_log_is_detected(p):
    ingest(p, "MAT001")
    p.approve(STAFF, "MAT001", "F001")
    with open(p.audit.path, encoding="utf-8") as f:
        lines = f.readlines()
    entry = json.loads(lines[1])
    entry["user"] = "someone.else"
    lines[1] = json.dumps(entry) + "\n"
    with open(p.audit.path, "w", encoding="utf-8") as f:
        f.writelines(lines)
    ok, msg = p.audit.verify()
    assert not ok and "entry 2" in msg


# NFR01 efficiency
def test_nfr01_bundle_is_processed_well_under_60_seconds(p):
    assert p.ingest(STAFF, "MAT001", "data/MAT001")["seconds"] < 60


def test_a_matter_cannot_be_ingested_twice(p):
    ingest(p, "MAT001")
    with pytest.raises(RuleError):
        ingest(p, "MAT001")

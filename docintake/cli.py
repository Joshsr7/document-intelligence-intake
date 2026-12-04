"""Command line interface. Run `python -m docintake --help`."""

import argparse
import os
import shutil
import sys

from docintake.access import AccessDenied
from docintake.service import IntakePipeline, RuleError


def show_matter(m) -> None:
    print(f"Matter {m.id}  report status: {m.report_status}")
    print("Documents")
    for d in m.documents:
        print(f"  {d.id}  {d.filename:<26} type={d.doc_type:<15} status={d.status}  pages={len(d.pages)}")
    print("Candidate facts")
    for f in m.facts:
        print(f"  {f.id}  {f.field:<17} {f.value!r:<48} conf={f.confidence:.2f}  {f.status:<9} "
              f"src={f.source.document_id} p{f.source.page} l{f.source.line}")
    print("Flags")
    for fl in m.flags:
        risk = "HIGH " if fl.high_risk and fl.kind == "conflict" else ""
        print(f"  {fl.id}  {risk}{fl.kind:<14} {fl.status:<8} {fl.message}")


def run_demo(workspace: str, users: str) -> None:
    """Scripted end to end run over the three synthetic matters, normal and exception paths."""
    if os.path.exists(workspace):
        shutil.rmtree(workspace)
    p = IntakePipeline(workspace, users)

    def step(title, fn):
        print(f"\n>>> {title}")
        try:
            out = fn()
            if isinstance(out, str):
                print(out)
        except (AccessDenied, RuleError) as err:
            print(f"BLOCKED: {err}")

    print("=" * 78 + "\nMAT001 normal path: clean bundle, staff approve, report ready, attorney decides\n" + "=" * 78)
    step("s.rivera ingests data/MAT001", lambda: show_matter(p.ingest("s.rivera", "MAT001", "data/MAT001")["matter"]))
    m = p.view("s.rivera", "MAT001")
    firsts = {}
    for f in m.facts:
        if f.method == "labeled":
            firsts.setdefault(f.field, f.id)
    step(f"s.rivera approves the first labeled fact for each field {sorted(firsts.values())}",
         lambda: [p.approve("s.rivera", "MAT001", fid) for fid in firsts.values()] and None)
    step("a.chen tries to decide before the report is ready",
         lambda: p.attorney_decision("a.chen", "MAT001", "schedule consultation"))
    step("s.rivera marks the report ready", lambda: p.mark_ready("s.rivera", "MAT001") and None)
    step("Report", lambda: p.report("s.rivera", "MAT001"))
    step("a.chen records the attorney decision",
         lambda: p.attorney_decision("a.chen", "MAT001", "schedule consultation"))

    print("\n" + "=" * 78 + "\nMAT002 conflict path: documents disagree, readiness is blocked until staff resolve\n" + "=" * 78)
    step("s.rivera ingests data/MAT002", lambda: show_matter(p.ingest("s.rivera", "MAT002", "data/MAT002")["matter"]))
    m = p.view("s.rivera", "MAT002")
    conflicts = {fl.field: fl for fl in m.flags if fl.kind == "conflict"}
    step("s.rivera tries to approve one side of the incident date conflict",
         lambda: p.approve("s.rivera", "MAT002", conflicts["incident_date"].fact_ids[0]))
    step("s.rivera tries to mark the report ready with open high risk conflicts",
         lambda: p.mark_ready("s.rivera", "MAT002"))
    step("j.park, who is not assigned to MAT002, tries to view it", lambda: p.view("j.park", "MAT002"))
    step("Someone asks the system a legal question",
         lambda: p.ask("s.rivera", "MAT002", "Is the mall liable for her fall?"))
    d = conflicts["incident_date"]
    keep_date = next(fid for fid in d.fact_ids if m.fact(fid).normalized == "2026-05-02")
    n = conflicts["claimant_name"]
    keep_name = next(fid for fid in n.fact_ids if "souza" in m.fact(fid).normalized)
    loc = conflicts["incident_location"]
    step("s.rivera resolves all three conflicts after calling the client", lambda: (
        p.resolve_conflict("s.rivera", "MAT002", d.id, keep_date,
                           "Client confirmed May 2. Insurer letter used the report date."),
        p.resolve_conflict("s.rivera", "MAT002", n.id, keep_name,
                           "Spelling checked against client ID. Medical note misspelled."),
        p.resolve_conflict("s.rivera", "MAT002", loc.id, loc.fact_ids[0],
                           "Client confirmed level 2.")) and None)
    m = p.view("s.rivera", "MAT002")
    rest = {}
    for f in m.facts:
        if f.status == "candidate":
            rest.setdefault(f.field, f.id)
    step(f"s.rivera approves the remaining fields {sorted(rest.values())}",
         lambda: [p.approve("s.rivera", "MAT002", fid) for fid in rest.values()] and None)
    step("s.rivera marks the report ready", lambda: p.mark_ready("s.rivera", "MAT002") and None)
    step("Factual question answered only from approved facts",
         lambda: p.ask("a.chen", "MAT002", "When did the incident happen?"))
    step("Report", lambda: p.report("a.chen", "MAT002"))

    print("\n" + "=" * 78 + "\nMAT003 exception path: missing facts, duplicate file, unreadable file, low confidence\n" + "=" * 78)
    step("s.rivera ingests data/MAT003", lambda: show_matter(p.ingest("s.rivera", "MAT003", "data/MAT003")["matter"]))
    m = p.view("s.rivera", "MAT003")
    low = next(f for f in m.facts if f.confidence < 0.8)
    step(f"s.rivera approves {low.id}, the incident date read from the client email, after checking it",
         lambda: p.approve("s.rivera", "MAT003", low.id))
    names = [f for f in m.facts if f.field == "claimant_name"]
    step(f"s.rivera approves the claimant name {names[0].id}", lambda: p.approve("s.rivera", "MAT003", names[0].id))
    step("s.rivera tries to mark the report ready before reviewing every high risk fact",
         lambda: p.mark_ready("s.rivera", "MAT003"))
    m = p.view("s.rivera", "MAT003")
    rest = [f.id for f in m.facts if f.status == "candidate"]
    step(f"s.rivera approves the remaining facts {rest}",
         lambda: [p.approve("s.rivera", "MAT003", fid) for fid in rest] and None)
    step("s.rivera marks the report ready. Missing facts stay listed as open questions",
         lambda: p.mark_ready("s.rivera", "MAT003") and None)
    step("Report", lambda: p.report("s.rivera", "MAT003"))

    print("\n" + "=" * 78 + "\nAudit log\n" + "=" * 78)
    for e in p.audit.entries():
        print(f"  {e['seq']:>3} {e['user']:<9} {e['action']:<20} {e['matter']} {e['outcome']:<18} {e['detail'][:70]}")
    ok, msg = p.audit.verify()
    print(f"\nAudit chain check: {msg}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="docintake", description="Document Intelligence intake prototype")
    ap.add_argument("--user", default="s.rivera", help="acting user from config/users.json")
    ap.add_argument("--workspace", default="runtime", help="where matters and the audit log are stored")
    ap.add_argument("--users", default="config/users.json")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("demo", help="run the scripted end to end demonstration")
    s = sub.add_parser("ingest"); s.add_argument("matter"); s.add_argument("folder")
    s = sub.add_parser("show"); s.add_argument("matter")
    s = sub.add_parser("approve"); s.add_argument("matter"); s.add_argument("fact")
    s = sub.add_parser("reject"); s.add_argument("matter"); s.add_argument("fact"); s.add_argument("--note", default="")
    s = sub.add_parser("correct"); s.add_argument("matter"); s.add_argument("fact"); s.add_argument("value")
    s.add_argument("--note", required=True)
    s = sub.add_parser("resolve"); s.add_argument("matter"); s.add_argument("flag"); s.add_argument("keep")
    s.add_argument("--note", required=True)
    s = sub.add_parser("escalate"); s.add_argument("matter"); s.add_argument("fact"); s.add_argument("--note", required=True)
    s = sub.add_parser("report"); s.add_argument("matter")
    s = sub.add_parser("ready"); s.add_argument("matter")
    s = sub.add_parser("decide"); s.add_argument("matter"); s.add_argument("decision")
    s = sub.add_parser("ask"); s.add_argument("matter"); s.add_argument("question")
    sub.add_parser("audit", help="print the audit log and check the hash chain")
    args = ap.parse_args(argv)

    if args.cmd == "demo":
        run_demo(args.workspace, args.users)
        return 0
    p = IntakePipeline(args.workspace, args.users)
    try:
        if args.cmd == "ingest":
            out = p.ingest(args.user, args.matter, args.folder)
            show_matter(out["matter"])
            for r in out["rejected"]:
                print(f"REJECTED FILE: {r}")
        elif args.cmd == "show":
            show_matter(p.view(args.user, args.matter))
        elif args.cmd == "approve":
            p.approve(args.user, args.matter, args.fact); print(f"{args.fact} approved")
        elif args.cmd == "reject":
            p.reject(args.user, args.matter, args.fact, args.note); print(f"{args.fact} rejected")
        elif args.cmd == "correct":
            p.correct(args.user, args.matter, args.fact, args.value, args.note); print(f"{args.fact} corrected")
        elif args.cmd == "resolve":
            p.resolve_conflict(args.user, args.matter, args.flag, args.keep, args.note); print(f"{args.flag} resolved")
        elif args.cmd == "escalate":
            p.escalate(args.user, args.matter, args.fact, args.note); print(f"{args.fact} escalated")
        elif args.cmd == "report":
            print(p.report(args.user, args.matter))
        elif args.cmd == "ready":
            p.mark_ready(args.user, args.matter); print(f"{args.matter} marked ready")
        elif args.cmd == "decide":
            p.attorney_decision(args.user, args.matter, args.decision); print("decision recorded")
        elif args.cmd == "ask":
            print(p.ask(args.user, args.matter, args.question))
        elif args.cmd == "audit":
            for e in p.audit.entries():
                print(f"{e['seq']:>3} {e['time']} {e['user']:<9} {e['action']:<20} {e['matter']} {e['outcome']:<18} {e['detail']}")
            print(p.audit.verify()[1])
    except (AccessDenied, RuleError, KeyError) as err:
        print(f"BLOCKED: {err}", file=sys.stderr)
        return 1
    return 0

# Document Intelligence Pipeline for Matter Intake

A bounded prototype for a personal injury law office. It turns a new client's document bundle into a reviewable matter intake report. Every fact is linked to its source line, and disagreements between documents are flagged instead of guessed. Intake staff approve every fact, and the attorney keeps every legal decision.

CEN 4010 Final Project by Joshua Rocha. It continues the Assignment 1 requirements and the Assignment 2 solution design.

Repository: https://github.com/Joshsr7/document-intelligence-intake

![Architecture](docs/architecture.png)

## The problem

Before an attorney reviews a new matter, intake staff get two to four documents from the client, a clinic, an insurer, or the police. Staff read each one, retype the facts, and try to notice when documents leave something out or disagree. Nothing ties a fact back to where it came from, so a wrong date or a misspelled name can reach the attorney and cause rework.

## What the prototype does

| Step | What happens | Who decides |
|---|---|---|
| Ingest | Registers each file with an ID, source, date, and matter. Classifies the type and catches exact copies and unreadable files | System |
| Extract | Pulls 7 intake facts from each document, each with a document, page, and line reference and a confidence score | System |
| Flag | Raises missing, duplicate, conflict, and low confidence flags. Conflicts on high risk fields are marked HIGH | System |
| Review | Staff approve, correct, reject, resolve a conflict with a required note, or escalate | Intake staff |
| Report | Builds the report from approved facts only, with open questions and conflicts listed | System |
| Ready gate | Blocks while a high risk conflict is open or a high risk fact is unreviewed. A validator checks the report before it can be marked ready | Intake staff |
| Decide | The attorney records a decision, only after the report is ready | Attorney |

Access control checks the user's role and assigned matter on every call. Every action, including denied and blocked ones, goes to an append only audit log with a hash chain. If anyone edits a past entry, the chain check shows where. Questions that ask for a legal judgment, like "is the mall liable", are routed to the attorney instead of answered.

**High risk fields:** claimant name, incident date, opposing party, and claim number. They decide who the client is, which deadlines apply, who the claim is against, and which insurer file is involved. The rules live in [docintake/config.py](docintake/config.py).

## Quick start

Requires Python 3.9 or newer. The prototype uses only the standard library. pytest is for the tests, and matplotlib only redraws the figures.

```bash
git clone https://github.com/Joshsr7/document-intelligence-intake.git
cd document-intelligence-intake
pip install -r requirements.txt
python -m docintake demo        # scripted run of all three test matters
python -m pytest -v             # 36 validation tests
```

The demo resets the `runtime/` folder each time, so it always gives the same result. A saved copy of its output is in [docs/demo_run.txt](docs/demo_run.txt).

## Running it step by step

The default user is `s.rivera`, an intake staff member. Use `--user` to act as someone else. The users and their matters are in [config/users.json](config/users.json).

```bash
python -m docintake ingest MAT002 data/MAT002
python -m docintake show MAT002
python -m docintake ready MAT002                     # blocked: open high risk conflicts
python -m docintake resolve MAT002 FL03 F002 --note "Client confirmed May 2"
python -m docintake approve MAT002 F004
python -m docintake report MAT002
python -m docintake --user a.chen ask MAT002 "Is the mall liable?"
python -m docintake --user a.chen decide MAT002 "schedule consultation"
python -m docintake audit                             # log plus hash chain check
```

Other commands are `correct`, `reject`, and `escalate`. Run `python -m docintake --help` to see them all.

## Test data

All data is synthetic and was written for this project. There are no real people, clients, or medical records.

| Bundle | Path it exercises |
|---|---|
| `data/MAT001` | Normal path. Four consistent documents, one of them two pages, with repeated facts grouped |
| `data/MAT002` | Conflict path. Name spelling, incident date, and location disagree between documents |
| `data/MAT003` | Exception path. Missing insurer and claim number, an exact copy, an unreadable file, and a date only found inside a sentence |

To try your own bundle, put `.txt` files in a folder, one per document, with `Label: value` lines like the samples. Use `--- page 2 ---` lines to mark pages. Never use real client data.

## Validation

36 tests in [tests/test_pipeline.py](tests/test_pipeline.py) map to the requirements. The full output is in [docs/test_results.txt](docs/test_results.txt).

| Requirement | What is proven |
|---|---|
| FR01 to FR03 | Every document gets an ID, source, date, and type. Non text files are rejected. Copies and unreadable files are caught |
| FR04, FR05 | Every fact starts as a candidate and resolves to the exact line that contains it, including on page 2 |
| FR06 | Conflicts link both documents. Missing facts become open questions with no invented value. Repeats are grouped |
| FR07 | Approval records the reviewer and time. One side of a conflict cannot be approved directly. Resolving needs a note |
| FR08, FR09 | The report has every section. An open high risk conflict blocks readiness. Legal questions are routed to the attorney |
| NFR01 | A bundle is processed in milliseconds, against a 60 second target |
| NFR03, NFR04, NFR07 | Unassigned and unknown users are denied and logged. Only staff mark ready, and only attorneys decide. Editing the audit log is detected |
| Report validator | Catches an unapproved fact, legal conclusion wording, and a source that does not resolve |

## Project structure

```
docintake/        application code, one module per component
  intake.py       Intake Service
  extraction.py   Extraction Service
  comparison.py   Comparison and Flagging
  service.py      access checks, review actions, gates, audit calls
  report.py       report assembly, readiness gate, validator, legal question guard
  access.py       Access Control
  audit.py        audit log with hash chain
  config.py       required fields, high risk fields, thresholds, permissions
  cli.py          command line interface and demo
config/users.json synthetic users and matter assignments
data/             synthetic document bundles
tests/            validation tests
docs/             figures, Mermaid sources, demo output, test results, AI assistance record
```

## Limitations and what is out of scope

- **Rule based extraction.** The design called for a GenAI extraction service. The prototype uses rules behind the same interface, so every result can be reproduced and traced in testing. It only reads `Label: value` lines and simple date sentences, so free form documents will extract less.
- **Text files only.** No PDF, scan, or OCR. Unreadable files are flagged for a clearer copy.
- **Exact matching.** Two spellings of a name are a conflict, even when a person would see they are the same name. Staff decide.
- **No real login.** The user name is passed on the command line, so the access control models the rules but does not authenticate anyone.
- **Local files only.** Storage is JSON on disk. There is no encryption, retention policy, or case system connection.
- Not validated with real office staff or real documents.

## AI assistance

An AI assistant, Claude, helped scaffold modules, draft tests, and write documentation. I reviewed and ran everything, and I kept the human review and attorney authority controls. The changes I made to its output are listed in [docs/ai_assistance.md](docs/ai_assistance.md).

## License

MIT. See [LICENSE](LICENSE). Contributions: see [CONTRIBUTING.md](CONTRIBUTING.md).

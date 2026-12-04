# AI Assistance Record

AI assistant: Claude. It drafted module skeletons, the extraction rules, tests, the CLI demo, figures, and documentation from the Assignment 2 design. Every output was treated as a candidate and checked by running the tests and the demo.

## Candidate outputs that were wrong and how they were fixed

| What the first version did | How it was found | Fix |
|---|---|---|
| The report validator searched the report text for each unapproved fact's value. Grouped duplicates have the same value as the approved fact, so a clean matter could never be marked ready | The MAT001 normal path was blocked in the demo | The report now prints each fact ID, and the validator checks IDs instead of text |
| Duplicate and low confidence flags stayed open after their facts were grouped under an approved fact | The MAT001 report listed a low confidence flag that was no longer relevant | Added a step that closes these flags once none of their facts is still a candidate |
| The first architecture figure drew one arrow per service to the audit log and was hard to read | Visual check of the rendered image | Redrew it as three layers, with access control and audit stated once |
| The MAT003 demo tried to mark ready before every high risk fact was reviewed | The gate blocked it with the reason listed | Kept the gate as designed. The demo now shows the block, then the review, then ready |

## Decisions kept on purpose

- The comparer never picks a winner, not even by majority. In MAT002 two documents say Souza and one says Sousa, and staff still resolve it with a note.
- Rule based extraction replaced the planned GenAI extraction for the prototype, so every result is reproducible and traceable in the tests. The interface stays the same, so a model can be added behind it later.
- Missing facts never get a default value. They are listed as open questions.

## Manual checks

- Every test name matches the requirement it claims to prove.
- The synthetic documents contain no real names, numbers, or records.
- The legal question guard routes the questions in the tests, and the report footer is not counted as legal advice by the validator.

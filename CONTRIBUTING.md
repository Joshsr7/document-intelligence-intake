# Contributing

Thanks for looking at this project. It is a course prototype, so changes should stay small and testable.

1. Use only synthetic data. Never add real client, medical, or legal documents, names, or keys.
2. Create a branch, make one focused change, and add or update a test in `tests/` that proves it.
3. Run `python -m pytest` and `python -m docintake demo` before opening a pull request. Both must pass.
4. Do not weaken a control. Staff approval, the readiness gate, the report validator, the legal question guard, access control, and the audit log exist on purpose.
5. If you used an AI assistant, say so in the pull request and describe what you checked.

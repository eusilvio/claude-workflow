# Adversarial pass (risk-triggered)

Loaded by step 4.5 of the `verify` skill when `flowctl.py risk` printed
`RISK:HIGH`. The criteria came from the same spec the implementer read. If
the spec is wrong, an implementer and a QA who both follow it faithfully
still ship the wrong thing. This pass is the part of QA that does not trust
the spec either.

Keep three guarantees apart in your report. They fail differently:

- **Spec compliance** - the code does what the criteria say. Steps 1-4.
- **Behavioral correctness** - it does the right thing on real inputs the
  criteria did not list. This pass.
- **Engineering quality** - it is safe, maintainable and fits the codebase.
  This pass only for the risks below; general taste is out of scope.

## What to do (budget: about a third of the time you spent on steps 2-4)

1. **Counterexamples.** For each risk reason `flowctl risk` printed, write 2-3
   inputs the criteria do not cover and exercise them against the running
   app, as in step 3: another tenant's id, a negative or zero amount, a
   concurrent second request, an expired token, a retry of the same webhook,
   a migration on a table that already has rows, an empty or huge upload.
2. **Question the contract.** Is there a requirement the spec implies but
   never states (the old behavior other callers rely on, a permission the
   happy path skipped, a rounding rule)? Check it in the code callers and the
   brain notes. A contradiction you can reproduce is a spec defect.
3. **Tests that cannot fail.** For each test the PR added, run it against the
   base sources (the regression gate of `qa-criteria`). A new test that also
   passes on the base proves nothing about this change: say so.
4. **Risk-specific checks.** Auth: every new route or query filters by the
   caller's tenant and role. Money: integer cents, rounding stated,
   idempotency on retry. Data: migration is reversible or says why not;
   destructive steps guarded. Deletion: scoped, soft where the repo uses soft
   delete. Concurrency: what happens on two simultaneous calls.

## How it changes the verdict

- A counterexample that breaks behavior the issue promises -> **FAIL** on the
  closest criterion, with the reproduction as evidence.
- A reproducible contradiction between spec and code or callers ->
  `VERIFY:BLOCKED spec-suspect: <what>`; the spec needs a human, not a fix round.
- A risk with evidence but outside every criterion (a leak, a missing tenant
  filter, a destructive migration) -> listed under **Findings outside the
  criteria** as `[risco] <what> - <evidence> - <suggested fix>`, and the
  verdict cannot be a clean PASS: end with `VERIFY:FAIL` when it is a security
  or data-loss problem, otherwise PASS with the finding for the human at merge.
- Nothing found -> one line in the report: `Revisão adversarial (RISK:HIGH
  <motivos>): <o que foi tentado>, nada encontrado.` Saying what you tried is
  the evidence that the pass happened.

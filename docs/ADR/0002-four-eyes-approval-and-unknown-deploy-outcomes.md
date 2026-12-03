# ADR 0002: Four-eyes approval bound to the commit, and unknown deploy outcomes

## Status
Accepted.

## Context
Two failure modes matter most for a release gate. A person approves a commit, and the commit is then swapped. A deploy's acknowledgement is lost, and a retry deploys twice.

## Decision
- The approver is the authenticated actor of the approval record. A name in the body is refused by the contract, so it cannot be forged.
- The approval must name the same commit as the run, and the approver must differ from the submitter. Approving roles are reviewer and operator.
- Deploy is operator-only and re-evaluates the deploy profile at the moment of the write, under a row lock.
- A lost acknowledgement is an unknown outcome: 502, the run is marked `unknown`, and a second deploy is refused with 409 until reconciliation. Writes are never retried. Reconciliation reads the target with bounded retries.
- The GitHub `production` environment with required reviewers is the human gate in the release workflow. The API gate is the second, independent check.

## Consequences
- Reconciliation is manual for an operator. That is deliberate: an automatic retry is the failure we are preventing.
- Four-eyes depends on distinct accounts. A single person with two keys can defeat it; the production environment's required reviewers and separate keys are the control for that, and it is listed as a residual risk.

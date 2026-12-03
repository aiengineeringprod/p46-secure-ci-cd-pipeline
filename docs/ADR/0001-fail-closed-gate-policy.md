# ADR 0001: Fail-closed gate policy with one check module per gate

## Status
Accepted.

## Context
A release gate is only as good as its default. If a missing scanner result, a failed check or evidence from another commit could pass, the gate would ship on faith.

## Decision
- A required gate with no evidence is `missing` and blocks.
- Evidence whose commit differs from the run blocks before the gate's own logic runs.
- Allow requires every gate in the profile to pass.
- Each gate is one module, a pure function of its evidence, the run and the policy thresholds. The registry maps gate ids to modules; a test asserts that the registry and the policy file agree.
- The policy (order, profiles, thresholds, signer identity, policy version) is a JSON file, read at startup, and returned by the API so a decision can be reproduced.

## Consequences
- Adding a gate is a new module, a registry entry, and a policy line; the unit tests catch a mismatch.
- Blocking on a missing scanner means a broken scanner blocks releases. That is intended: the failure is visible and audited.
- Thresholds are data. Changing one changes the policy version recorded with each decision.

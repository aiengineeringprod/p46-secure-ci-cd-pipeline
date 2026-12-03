import type { DecisionView, GateResult, RunView } from "./types";

export type StageState = "pending" | "running" | "passed" | "failed" | "missing";

/** Milliseconds each stage stays "running" before its result is shown. Reduced motion skips the wait. */
export const ANIMATION_STEP_MS = 420;

/**
 * The state of every stage at animation step `step`. Stages before `step` show their gate result, the stage at
 * `step` is running, and later stages are pending. A step at or past the end shows every final result.
 */
export function stageStates(results: GateResult[], step: number): StageState[] {
  return results.map((result, index) => {
    if (index < step) return result.status === "passed" ? "passed" : result.status === "missing" ? "missing" : "failed";
    if (index === step) return "running";
    return "pending";
  });
}

/** Number of animation steps for a result list. Playing this many steps reaches the final state. */
export function totalSteps(results: GateResult[]): number {
  return results.length;
}

/** Whether a run may be deployed, and the reason in plain words. Only an allow decision for this run qualifies. */
export function deployGate(decision: DecisionView | null, run: RunView | null): { allowed: boolean; reason: string } {
  if (!run) return { allowed: false, reason: "Select a run first." };
  if (run.deploy_status === "deployed") return { allowed: false, reason: "This run is already deployed." };
  if (run.deploy_status === "unknown") return { allowed: false, reason: "The last deploy has an unknown outcome. Reconcile it first." };
  if (!decision) return { allowed: false, reason: "Evaluate the deploy profile first." };
  if (decision.run_id !== run.run_id) return { allowed: false, reason: "The decision is for a different run." };
  if (decision.decision !== "allow") {
    return { allowed: false, reason: `Blocked by ${decision.blocking_gates.length} gate${decision.blocking_gates.length === 1 ? "" : "s"}.` };
  }
  return { allowed: true, reason: "Every deploy gate passed. An operator can deploy." };
}

/** One sentence that says what the decision means. */
export function summarise(decision: DecisionView): string {
  if (decision.decision === "allow") {
    return `All ${decision.results.length} ${decision.profile} gates passed under policy ${decision.policy_version}.`;
  }
  const names = decision.blocking_gates.join(", ");
  return `Blocked under policy ${decision.policy_version}: ${names}.`;
}

/** The evidence record for one gate, if one was recorded. */
export function evidenceFor(run: RunView, gateId: string) {
  return run.evidence.find((item) => item.gate_id === gateId) ?? null;
}

export function stateLabel(state: StageState): string {
  return {
    pending: "Waiting",
    running: "Checking",
    passed: "Passed",
    failed: "Failed",
    missing: "No evidence",
  }[state];
}

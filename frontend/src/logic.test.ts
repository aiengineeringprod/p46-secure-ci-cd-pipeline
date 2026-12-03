import { describe, expect, it } from "vitest";
import { deployGate, evidenceFor, stageStates, stateLabel, summarise, totalSteps } from "./logic";
import type { DecisionView, GateResult, RunView } from "./types";

const result = (gate_id: string, status: GateResult["status"]): GateResult => ({
  gate_id, title: gate_id, passed: status === "passed", status, reason: "r", evidence_ref: null,
});

const passing: GateResult[] = [result("lint", "passed"), result("sast", "passed"), result("approval", "passed")];
const blocked: GateResult[] = [result("lint", "passed"), result("sast", "missing"), result("approval", "failed")];

const decision = (results: GateResult[], run_id = "run-1"): DecisionView => {
  const blocking = results.filter((r) => !r.passed).map((r) => r.gate_id);
  return {
    run_id, profile: "deploy", decision: blocking.length ? "block" : "allow", policy_version: "v",
    blocking_gates: blocking, results, evaluated_at: "2026-12-03T00:00:00Z",
  };
};

const run = (deploy_status: RunView["deploy_status"] = "none"): RunView => ({
  run_id: "run-1", repo: "acme/x", branch: "main", commit_sha: "a".repeat(40), image_digest: null,
  submitted_by: "ana", deploy_status, deployed_at: null, created_at: "2026-12-03T00:00:00Z",
  evidence: [{
    gate_id: "sast", tool: "bandit", status: "passed", commit_sha: "a".repeat(40), image_digest: null,
    evidence_ref: "artifacts/sast.json", metrics: { high: 0 }, actor: "ci-pipeline", actor_role: "author",
    recorded_at: "2026-12-03T00:00:00Z",
  }],
});

describe("stage animation", () => {
  it("starts with the first stage running and the rest pending", () => {
    expect(stageStates(passing, 0)).toEqual(["running", "pending", "pending"]);
  });

  it("shows each finished stage with its gate result as the track advances", () => {
    expect(stageStates(blocked, 2)).toEqual(["passed", "missing", "running"]);
  });

  it("reaches the final result for every stage at the total step count", () => {
    expect(stageStates(blocked, totalSteps(blocked))).toEqual(["passed", "missing", "failed"]);
  });

  it("maps failed and missing to distinct states", () => {
    expect(stateLabel("missing")).toBe("No evidence");
    expect(stateLabel("failed")).toBe("Failed");
  });
});

describe("deploy gate", () => {
  it("refuses a deploy until the deploy profile has been evaluated", () => {
    expect(deployGate(null, run()).allowed).toBe(false);
  });

  it("blocks a run with a missing required gate and names the count", () => {
    const verdict = deployGate(decision(blocked), run());
    expect(verdict.allowed).toBe(false);
    expect(verdict.reason).toContain("2 gates");
  });

  it("allows a run whose every gate passed", () => {
    expect(deployGate(decision(passing), run()).allowed).toBe(true);
  });

  it("refuses an already deployed run and an unknown outcome", () => {
    expect(deployGate(decision(passing), run("deployed")).allowed).toBe(false);
    expect(deployGate(decision(passing), run("unknown")).reason).toContain("Reconcile");
  });

  it("refuses a decision that belongs to a different run", () => {
    expect(deployGate(decision(passing, "run-2"), run()).reason).toContain("different run");
  });
});

describe("summaries and lookups", () => {
  it("states allow or block with the policy version", () => {
    expect(summarise(decision(passing))).toContain("3 deploy gates passed");
    expect(summarise(decision(blocked))).toBe("Blocked under policy v: sast, approval.");
  });

  it("finds the recorded evidence for a gate", () => {
    expect(evidenceFor(run(), "sast")?.tool).toBe("bandit");
    expect(evidenceFor(run(), "signature")).toBeNull();
  });
});

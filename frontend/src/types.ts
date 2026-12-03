export type Role = "reader" | "author" | "reviewer" | "operator";

export interface ErrorEnvelope {
  error: { code: string; message: string; details: Record<string, unknown> | null };
  request_id: string;
}

export interface MeView {
  tenant_id: string;
  caller_id: string;
  role: Role;
  may: string[];
}

export interface PolicyGate {
  id: string;
  title: string;
  stage: string;
}

export interface PolicyProfile {
  name: string;
  title: string;
  gates: string[];
}

export interface PolicyView {
  policy_version: string;
  contract_version: string;
  required_signer_workflow: string;
  gates: PolicyGate[];
  profiles: PolicyProfile[];
  thresholds: Record<string, number | string[]>;
}

export interface EvidenceView {
  gate_id: string;
  tool: string;
  status: "passed" | "failed";
  commit_sha: string;
  image_digest: string | null;
  evidence_ref: string;
  metrics: Record<string, boolean | number | string>;
  actor: string;
  actor_role: Role;
  recorded_at: string;
}

export interface RunView {
  run_id: string;
  repo: string;
  branch: string;
  commit_sha: string;
  image_digest: string | null;
  submitted_by: string;
  deploy_status: "none" | "deployed" | "unknown";
  deployed_at: string | null;
  created_at: string;
  evidence: EvidenceView[];
}

export interface GateResult {
  gate_id: string;
  title: string;
  passed: boolean;
  status: "passed" | "failed" | "missing";
  reason: string;
  evidence_ref: string | null;
}

export interface DecisionView {
  run_id: string;
  profile: string;
  decision: "allow" | "block";
  policy_version: string;
  blocking_gates: string[];
  results: GateResult[];
  evaluated_at: string;
}

export interface AuditEvent {
  id: number;
  run_id: string | null;
  action: string;
  outcome: string;
  actor: string;
  role: string;
  detail: Record<string, unknown>;
  request_id: string;
  purpose: string;
  created_at: string;
}

export interface Scenario {
  id: string;
  title: string;
  description: string;
  expected: Record<string, "allow" | "block">;
  run: { repo: string; branch: string; commit_sha: string; image_digest?: string | null; submitted_by: string };
}

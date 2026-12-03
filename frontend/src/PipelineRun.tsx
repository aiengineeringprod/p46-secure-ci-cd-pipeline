import { useEffect, useRef, useState } from "react";
import { CheckCircle2, CircleX, CircleDashed, Play, RefreshCw, Rocket, ShieldAlert } from "lucide-react";
import { apiFetch, ApiFailure, newIdempotencyKey } from "./api";
import { ANIMATION_STEP_MS, deployGate, evidenceFor, stageStates, stateLabel, summarise, totalSteps } from "./logic";
import type { DecisionView, MeView, RunView } from "./types";
import { usePrefersReducedMotion } from "./usePrefersReducedMotion";

interface Props {
  apiKey: string;
  me: MeView;
  runId: string | null;
  onSelectRun: (runId: string) => void;
}

const stageIcon = {
  passed: CheckCircle2,
  failed: CircleX,
  missing: ShieldAlert,
  running: Play,
  pending: CircleDashed,
} as const;

export default function PipelineRun({ apiKey, me, runId, onSelectRun }: Props) {
  const reduced = usePrefersReducedMotion();
  const [runs, setRuns] = useState<RunView[]>([]);
  const [run, setRun] = useState<RunView | null>(null);
  const [decision, setDecision] = useState<DecisionView | null>(null);
  const [step, setStep] = useState(0);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const timer = useRef<number | undefined>(undefined);
  const canOperate = me.role === "operator";

  const loadRuns = async () => {
    try {
      const list = await apiFetch<RunView[]>("/api/v1/pipeline/runs", apiKey);
      setRuns(list);
      return list;
    } catch (failure) {
      setError(failure instanceof ApiFailure ? failure.message : "Could not load runs");
      return [];
    }
  };

  useEffect(() => {
    void loadRuns().then((list) => {
      if (!runId && list[0]) onSelectRun(list[0].run_id);
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [apiKey]);

  useEffect(() => {
    if (!runId) return;
    let cancelled = false;
    setError("");
    setMessage("");
    setDecision(null);
    setStep(0);
    (async () => {
      try {
        const detail = await apiFetch<RunView>(`/api/v1/pipeline/runs/${runId}`, apiKey);
        const verdict = await apiFetch<DecisionView>(`/api/v1/pipeline/runs/${runId}/evaluate?profile=deploy`, apiKey, { method: "POST" });
        if (!cancelled) {
          setRun(detail);
          setDecision(verdict);
        }
      } catch (failure) {
        if (!cancelled) setError(failure instanceof ApiFailure ? failure.message : "Could not load the run");
      }
    })();
    return () => { cancelled = true; };
  }, [runId, apiKey]);

  // The stage track advances one stage per step. Reduced motion jumps straight to the final state.
  useEffect(() => {
    window.clearInterval(timer.current);
    if (!decision) return;
    const total = totalSteps(decision.results);
    if (reduced) {
      setStep(total);
      return;
    }
    setStep(0);
    timer.current = window.setInterval(() => {
      setStep((current) => {
        if (current >= total) {
          window.clearInterval(timer.current);
          return current;
        }
        return current + 1;
      });
    }, ANIMATION_STEP_MS);
    return () => window.clearInterval(timer.current);
  }, [decision, reduced]);

  const gate = deployGate(decision, run);

  const deploy = async () => {
    if (!run) return;
    setBusy(true);
    setError("");
    try {
      const result = await apiFetch<{ deploy_status: string }>(`/api/v1/pipeline/runs/${run.run_id}/deploy`, apiKey, {
        method: "POST", idempotencyKey: newIdempotencyKey(),
      });
      setMessage(`Deployed. Status: ${result.deploy_status}.`);
    } catch (failure) {
      if (failure instanceof ApiFailure && failure.code === "gate_failed") {
        setError("The deploy was refused by the gate. Nothing was deployed, and the refusal is in the audit trail.");
      } else if (failure instanceof ApiFailure && failure.code === "unknown_remote_outcome") {
        setError("The deploy acknowledgement was lost. Reconcile the run before doing anything else.");
      } else {
        setError(failure instanceof ApiFailure ? failure.message : "Deploy failed");
      }
    } finally {
      setBusy(false);
      const detail = await apiFetch<RunView>(`/api/v1/pipeline/runs/${run.run_id}`, apiKey).catch(() => null);
      if (detail) setRun(detail);
      await loadRuns();
    }
  };

  const reconcile = async () => {
    if (!run) return;
    setBusy(true);
    setError("");
    try {
      const updated = await apiFetch<RunView>(`/api/v1/pipeline/runs/${run.run_id}/reconcile`, apiKey, { method: "POST" });
      setRun(updated);
      setMessage(`Reconciled. Status: ${updated.deploy_status}.`);
      await loadRuns();
    } catch (failure) {
      setError(failure instanceof ApiFailure ? failure.message : "Reconcile failed");
    } finally {
      setBusy(false);
    }
  };

  const loadScenarios = async () => {
    setBusy(true);
    try {
      const seeded = await apiFetch<{ created_runs: string[]; skipped: boolean }>("/api/v1/fixtures/seed", apiKey, { method: "POST" });
      setMessage(seeded.skipped ? "Scenario runs were already loaded." : `Loaded ${seeded.created_runs.length} scenario runs.`);
      const list = await loadRuns();
      if (!runId && list[0]) onSelectRun(list[0].run_id);
    } catch (failure) {
      setError(failure instanceof ApiFailure ? failure.message : "Could not load scenarios");
    } finally {
      setBusy(false);
    }
  };

  const states = decision ? stageStates(decision.results, step) : [];
  const finished = decision !== null && step >= totalSteps(decision.results);

  return (
    <section className="fade-in">
      <div className="section-heading">
        <span className="eyebrow">WORKSPACE / P46</span>
        <h1>Pipeline Run</h1>
        <p>Each stage runs in turn. Its gate result and the evidence behind it appear as the track advances.</p>
      </div>

      {error && <div className="error-banner" role="alert">{error}</div>}
      {message && <div className="notice" role="status">{message}</div>}

      <div className="pipeline-layout">
        <div className="card run-list-card">
          <div className="card-head">
            <strong>Pipeline runs</strong>
            <button className="icon-button" aria-label="Refresh runs" onClick={() => void loadRuns()}><RefreshCw size={15} /></button>
          </div>
          {runs.length === 0 && <p className="muted">No runs yet.{canOperate ? " Load the scenario runs to see the gate at work." : ""}</p>}
          <ul className="run-list" aria-label="Pipeline runs">
            {runs.map((item) => (
              <li key={item.run_id}>
                <button className={`run-row ${item.run_id === runId ? "selected" : ""}`} aria-pressed={item.run_id === runId}
                  onClick={() => onSelectRun(item.run_id)}>
                  <span><code>{item.commit_sha.slice(0, 10)}</code> {item.branch}</span>
                  <small>{item.deploy_status}</small>
                </button>
              </li>
            ))}
          </ul>
          {canOperate && (
            <button className="secondary" disabled={busy} onClick={() => void loadScenarios()}>Load scenario runs</button>
          )}
        </div>

        <div className="run-detail">
          {!run && <div className="notice">Select a run to see its stages.</div>}
          {run && decision && (
            <>
              <div className="card run-head">
                <div>
                  <strong>{run.repo}</strong> <span className="muted">· {run.branch} · submitted by {run.submitted_by}</span>
                  <div className="digest"><code>{run.commit_sha}</code>{run.image_digest && <> · <code>{run.image_digest.slice(0, 19)}…</code></>}</div>
                </div>
                <span className={`decision-pill ${decision.decision}`}>{decision.decision}</span>
              </div>

              <div className="card track-card">
                <ol className="stage-track" aria-label="Pipeline stages">
                  {decision.results.map((result, index) => {
                    const state = states[index] ?? "pending";
                    const Icon = stageIcon[state];
                    return (
                      <li key={result.gate_id} className={`stage state-${state}`} data-state={state} data-gate={result.gate_id}>
                        <span className="stage-node"><Icon size={16} /></span>
                        <span className="stage-name">{result.title}</span>
                        <span className="stage-state">{stateLabel(state)}</span>
                      </li>
                    );
                  })}
                </ol>
                <div className="track-line" aria-hidden="true">
                  <span className={`track-token ${finished || reduced ? "done" : ""}`}
                    style={{ left: `${(Math.min(step, decision.results.length) / Math.max(decision.results.length, 1)) * 100}%` }} />
                </div>
                <p role="status" className="decision-summary">{finished ? summarise(decision) : `Checking ${Math.min(step + 1, decision.results.length)} of ${decision.results.length}…`}</p>
              </div>

              <div className="card">
                <h2 className="subhead">Gate results and evidence</h2>
                <div className="table-wrap">
                  <table className="data-table" aria-label="Gate results">
                    <thead><tr><th>Gate</th><th>Result</th><th>Why</th><th>Evidence</th></tr></thead>
                    <tbody>
                      {decision.results.map((result) => {
                        const evidence = evidenceFor(run, result.gate_id);
                        return (
                          <tr key={result.gate_id}>
                            <td>{result.title}</td>
                            <td><span className={`result ${result.status}`}>{result.status}</span></td>
                            <td>{result.reason}</td>
                            <td>
                              {evidence ? (
                                <small>{evidence.tool} · <code>{evidence.evidence_ref}</code><br />by {evidence.actor} ({evidence.actor_role})</small>
                              ) : <small className="muted">none recorded</small>}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </div>

              <div className="card deploy-card">
                <div>
                  <strong>Deploy</strong>
                  <p className="muted">{gate.reason}</p>
                </div>
                <div className="deploy-actions">
                  {run.deploy_status === "unknown" && canOperate && (
                    <button className="secondary" disabled={busy} onClick={() => void reconcile()}>Reconcile</button>
                  )}
                  <button className="primary" disabled={!canOperate || !gate.allowed || busy} onClick={() => void deploy()}>
                    <Rocket size={15} /> Deploy to production
                  </button>
                </div>
                {!canOperate && <small className="muted">Operator role required to deploy.</small>}
              </div>
            </>
          )}
        </div>
      </div>
    </section>
  );
}

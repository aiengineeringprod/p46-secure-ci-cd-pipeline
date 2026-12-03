import { useEffect, useState } from "react";
import { apiFetch, ApiFailure } from "./api";
import type { PolicyView, Scenario } from "./types";

export default function Policy({ apiKey }: { apiKey: string }) {
  const [policy, setPolicy] = useState<PolicyView | null>(null);
  const [scenarios, setScenarios] = useState<Scenario[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!apiKey) return;
    let cancelled = false;
    Promise.all([
      apiFetch<PolicyView>("/api/v1/policy", apiKey),
      apiFetch<{ scenarios: Scenario[] }>("/api/v1/fixtures/scenarios", apiKey).catch(() => ({ scenarios: [] })),
    ])
      .then(([p, s]) => { if (!cancelled) { setPolicy(p); setScenarios(s.scenarios); } })
      .catch((failure: unknown) => { if (!cancelled) setError(failure instanceof ApiFailure ? failure.message : "Could not load the policy"); });
    return () => { cancelled = true; };
  }, [apiKey]);

  if (!apiKey) return <div className="notice">Connect an API key to read the policy.</div>;
  if (error) return <div className="error-banner" role="alert">{error}</div>;
  if (!policy) return <div className="notice">Loading the policy...</div>;

  return (
    <section className="fade-in">
      <div className="section-heading">
        <span className="eyebrow">WORKSPACE / P46</span>
        <h1>Gate Policy</h1>
        <p>Policy {policy.policy_version}. Gate order, profiles and thresholds are data, versioned and read by the engine.</p>
      </div>

      <div className="knowledge-grid">
        {policy.profiles.map((profile) => (
          <article className="card" key={profile.name}>
            <h2>{profile.title}</h2>
            <p className="muted"><code>{profile.name}</code> profile</p>
            <ol className="gate-chips">
              {profile.gates.map((gateId) => {
                const gate = policy.gates.find((item) => item.id === gateId);
                return <li key={gateId} className="rule-chip">{gate?.title ?? gateId}</li>;
              })}
            </ol>
          </article>
        ))}
      </div>

      <h2 className="subhead">Thresholds</h2>
      <div className="table-wrap">
        <table className="data-table" aria-label="Thresholds">
          <thead><tr><th>Setting</th><th>Value</th></tr></thead>
          <tbody>
            {Object.entries(policy.thresholds).map(([key, value]) => (
              <tr key={key}><td><code>{key}</code></td><td>{Array.isArray(value) ? value.join(", ") : String(value)}</td></tr>
            ))}
            <tr><td><code>required_signer_workflow</code></td><td>{policy.required_signer_workflow}</td></tr>
          </tbody>
        </table>
      </div>

      {scenarios.length > 0 && (
        <>
          <h2 className="subhead">Scenario runs and expected decisions</h2>
          <div className="table-wrap">
            <table className="data-table" aria-label="Scenarios">
              <thead><tr><th>Scenario</th><th>What it shows</th><th>Pull request</th><th>Deploy</th></tr></thead>
              <tbody>
                {scenarios.map((scenario) => (
                  <tr key={scenario.id}>
                    <td>{scenario.title}</td>
                    <td>{scenario.description}</td>
                    <td><span className={`result ${scenario.expected.pull_request === "allow" ? "passed" : "failed"}`}>{scenario.expected.pull_request}</span></td>
                    <td><span className={`result ${scenario.expected.deploy === "allow" ? "passed" : "failed"}`}>{scenario.expected.deploy}</span></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </section>
  );
}

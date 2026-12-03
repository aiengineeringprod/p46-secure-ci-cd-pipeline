import { useEffect, useState } from "react";
import { ArrowRight, BookOpen, CheckCircle2, Code2, Layers, ShieldCheck } from "lucide-react";
import { apiFetch, ApiFailure } from "./api";
import { glossary, tools } from "./knowledge-data";

export const sourceModules = [
  "policy", "policy_catalog", "engine", "gate_base", "gate_registry", "gate_lint", "gate_sast",
  "gate_signature", "gate_approval", "contracts", "service", "resilience", "deploy_target", "db", "main",
] as const;

const moduleCaptions: Record<string, string> = {
  policy: "The versioned policy. Gate order, the two profiles and every threshold live here, not in code.",
  policy_catalog: "Loads and checks the policy. A profile that names an unknown gate fails at startup.",
  engine: "The decision. A missing gate blocks, evidence bound to another commit blocks, and only all-pass allows.",
  gate_base: "The shared shapes. A gate check is a pure function of its evidence, the run and the thresholds.",
  gate_registry: "Maps each gate id to its own check module. Adding a gate means adding a file and a policy line.",
  gate_lint: "One gate: lint. The simplest check, and the pattern the other modules follow.",
  gate_sast: "One gate: static analysis. Only approved tools count, and high-severity findings block.",
  gate_signature: "One gate: the artifact signature. It must verify, name the release workflow, and cover the image digest.",
  gate_approval: "One gate: human approval. The approver is the authenticated actor, and four-eyes review is enforced here.",
  contracts: "Request and evidence models. Unknown fields are refused, and instruction-like text is rejected before policy runs.",
  service: "Runs, evidence, decisions, the deploy with its approval gate, reconciliation and audit. Tenant scope on every query.",
  resilience: "Deadlines, bounded read retries, and one write attempt that turns a lost acknowledgement into an unknown outcome.",
  deploy_target: "The fixture environment a release lands in. Its modes model a lost acknowledgement and a flaky status read.",
  db: "Tables for runs, evidence, audit events and idempotency records. Every row carries tenant_id.",
  main: "Routes, the API-key dependency, the error envelope and the operations endpoints.",
};

export function PipelineInfographic() {
  const stages = ["lint", "tests", "SAST", "deps", "secrets", "image", "SBOM", "signature", "approval", "deploy"];
  return (
    <figure className="card flow-figure" aria-label="Pipeline stages, each a gate before the next">
      <svg viewBox="0 0 960 150" role="img" aria-labelledby="pipeline-title">
        <title id="pipeline-title">Ten stages in order. Each arrow is a gate: the next stage starts only when the gate passes.</title>
        {stages.map((label, index) => {
          const x = 60 + index * 96;
          const isDeploy = index === stages.length - 1;
          return (
            <g key={label} className="pipe-stage" style={{ animationDelay: `${index * 180}ms` }}>
              {index < stages.length - 1 && <path className="lane" d={`M${x + 26} 58 H${x + 70}`} />}
              <circle cx={x} cy={58} r={24} className={isDeploy ? "node-step" : "node-plain"} />
              <text x={x} y={63} textAnchor="middle" className="svg-label">{index + 1}</text>
              <text x={x} y={108} textAnchor="middle" className="svg-caption">{label}</text>
            </g>
          );
        })}
        <text x={480} y={140} textAnchor="middle" className="svg-caption">the approval gate sits before the deploy; without it the deploy is refused</text>
      </svg>
      <figcaption>Each stage reports evidence. The policy engine reads that evidence, not the stage's own claim of success.</figcaption>
    </figure>
  );
}

export function BlockInfographic() {
  return (
    <figure className="card flow-figure" aria-label="Allow only when every required gate passes">
      <div className="decision-grid">
        <div className="decision-col">
          <span className="eyebrow">MISSING OR FAILED</span>
          <span className="decision-chip bad">sast: no evidence</span>
          <span className="decision-chip bad">signature: failed</span>
        </div>
        <div className="decision-arrow" aria-hidden="true">→</div>
        <div className="decision-col">
          <span className="eyebrow">DECISION</span>
          <span className="decision-chip block">block</span>
          <small>422 gate_failed, nothing deployed, refusal audited</small>
        </div>
      </div>
      <figcaption>A run is allowed only when all of its required gates pass. One missing or failed gate is enough to block it.</figcaption>
    </figure>
  );
}

export function ProvenanceInfographic() {
  const links = ["commit 4f1c2a9", "gate evidence", "image digest", "SBOM + signature", "deploy"];
  return (
    <figure className="card flow-figure" aria-label="Provenance chain from commit to deploy">
      <div className="rule-stack">
        {links.map((item, index) => (
          <span key={item} className="rule-chip" style={{ animationDelay: `${index * 90}ms` }}>
            <ShieldCheck size={13} /> {item}
          </span>
        ))}
      </div>
      <figcaption>Every link must name the same commit and the same digest. A link that names another one is refused.</figcaption>
    </figure>
  );
}

function CodeExplained({ apiKey }: { apiKey: string }) {
  const [module, setModule] = useState<(typeof sourceModules)[number]>("policy");
  const [source, setSource] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    if (!apiKey) return;
    let cancelled = false;
    setError("");
    apiFetch<{ module: string; source: string }>(`/api/v1/code/${module}`, apiKey)
      .then((body) => { if (!cancelled) setSource(body.source); })
      .catch((failure: unknown) => {
        if (!cancelled) setError(failure instanceof ApiFailure ? failure.message : "Could not read the source");
      });
    return () => { cancelled = true; };
  }, [module, apiKey]);

  return (
    <section>
      <div className="code-intro card">
        <Code2 size={24} />
        <div>
          <h2>Code Explained</h2>
          <p>{moduleCaptions[module]}</p>
        </div>
      </div>
      <div className="tabs" aria-label="Source modules">
        {sourceModules.map((name) => (
          <button key={name} className={module === name ? "selected" : ""} aria-pressed={module === name}
            onClick={() => setModule(name)}>{name}</button>
        ))}
      </div>
      {!apiKey && <div className="notice">Connect an API key on the Pipeline Run page to read the source through the allowlisted endpoint.</div>}
      {error && <div className="error-banner" role="alert">{error}</div>}
      {apiKey && !error && <pre className="source-code" aria-label={`Source of ${module}`}>{source || "Loading..."}</pre>}
    </section>
  );
}

export default function Knowledge({ page, apiKey }: { page: string; apiKey: string }) {
  if (page === "Code Explained") return <CodeExplained apiKey={apiKey} />;

  if (page === "Tools & Frameworks") {
    return (
      <section className="fade-in">
        <div className="section-heading">
          <span className="eyebrow">KNOWLEDGE BASE / P46</span>
          <h1>Tools & Frameworks</h1>
          <p>The technologies this project uses, and the job each one does in the pipeline gate.</p>
        </div>
        <div className="tools-grid">
          {tools.map(([name, why, area]) => (
            <article className="card tool-card" key={name}>
              <span className="tag">{area}</span>
              <Layers size={18} />
              <h2>{name}</h2>
              <p>{why}</p>
            </article>
          ))}
        </div>
      </section>
    );
  }

  if (page === "Term Glossary") {
    return (
      <section className="fade-in">
        <div className="section-heading">
          <span className="eyebrow">KNOWLEDGE BASE / P46</span>
          <h1>Term Glossary</h1>
          <p>The words the pipeline gate uses, in the sense this project gives them.</p>
        </div>
        <div className="glossary-grid">
          {glossary.map(([term, meaning], index) => (
            <article className="card" key={term}>
              <span className="term-number">{String(index + 1).padStart(2, "0")}</span>
              <h2>{term}</h2>
              <p>{meaning}</p>
            </article>
          ))}
        </div>
      </section>
    );
  }

  return (
    <section className="fade-in">
      <div className="section-heading">
        <span className="eyebrow">KNOWLEDGE BASE / P46</span>
        <h1>About this Project</h1>
        <p>
          A release gate for an agent platform. A pipeline run carries evidence from nine gates. A policy engine checks
          that evidence against the commit, and only an operator, after every deploy gate passes, can deploy.
        </p>
      </div>
      <PipelineInfographic />
      <div className="knowledge-grid">
        <article className="card">
          <BookOpen size={20} />
          <h2>The problem</h2>
          <p>A pipeline can say a check passed while the check ran on another commit, a scanner was skipped, or a human never looked. A release that trusts those claims ships on faith.</p>
        </article>
        <article className="card">
          <CheckCircle2 size={20} />
          <h2>What the gate guarantees</h2>
          <p>Each gate is code with its own module. Evidence must name the same commit and digest. Missing or failing evidence blocks, the approver is the authenticated reviewer, and every refusal is audited.</p>
        </article>
      </div>
      <h2 className="subhead">How a release is judged</h2>
      <div className="knowledge-grid">
        <BlockInfographic />
        <ProvenanceInfographic />
      </div>
      <h2 className="subhead">Reading guide</h2>
      <ul className="plain-list">
        <li><ArrowRight size={14} /> <code>Pipeline Run</code> shows each run's stages animating in turn, each gate's result, and the evidence behind it.</li>
        <li><ArrowRight size={14} /> <code>Gate Policy</code> lists the gates, the two profiles, the thresholds and the scenario runs.</li>
        <li><ArrowRight size={14} /> <code>Check My Understanding</code> at the foot of the menu tests the material.</li>
      </ul>
    </section>
  );
}

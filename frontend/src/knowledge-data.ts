export const glossary: [string, string][] = [
  ["Pipeline run", "One attempt to release one commit. It holds the repository, branch, commit, image digest, the person who submitted it, and every piece of evidence recorded for it."],
  ["Gate", "A named check that must pass before a release may move on, such as SAST or the approval. Gates are listed in a versioned policy file."],
  ["Gate check", "The code that decides one gate. Each gate has its own module, and each module is a pure function of its evidence, the run and the thresholds."],
  ["Evidence", "The record a pipeline job produces for one gate: the tool, the result, the commit, the artifact reference and a few numeric metrics."],
  ["Provenance", "Proof that evidence belongs to the exact commit being released. Evidence bound to another commit is refused even when it says passed."],
  ["Content address (digest)", "A SHA-256 identifier of an image's content, written as sha256 followed by 64 hex characters. Two images with the same digest are the same bytes."],
  ["SBOM", "A software bill of materials: a machine-readable list of the components inside an artifact. This project accepts CycloneDX JSON, and the SBOM must describe the same digest as the image."],
  ["Signature", "A cryptographic statement that an artifact came from a named signer. Verification checks the signature and the signer identity against the policy."],
  ["Keyless signing", "Signing with a short-lived identity from the CI system's OIDC token instead of a stored private key. The signing identity is recorded in a public transparency log."],
  ["SAST", "Static application security testing: analysis of source code for weaknesses without running it. Here bandit or CodeQL, with zero high findings allowed."],
  ["Dependency audit", "A check of installed packages against known vulnerability advisories. A critical or high advisory blocks the release under this policy."],
  ["Secret scanning", "Searching the full commit history for credentials. Any finding blocks the run, and the secret must be rotated, not just deleted."],
  ["Four-eyes review", "Separation of duties. The person who submitted a run cannot be the one who approves it, and the approver must hold a reviewer or operator role."],
  ["Policy decision", "The allow or block result of evaluating one profile against a run's evidence. It lists every blocking gate, so a refusal is never a mystery."],
  ["Profile", "A named set of required gates. The pull request profile runs the fast checks; the deploy profile adds packaging, signature and approval."],
  ["Fail closed", "When a required input is missing, unreadable or unexpected, the answer is block. Nothing is allowed by default."],
  ["Idempotency key", "A caller-chosen key on a write. The same key with the same body replays the stored result; the same key with another body is refused."],
  ["Unknown remote outcome", "A deploy whose acknowledgement was lost. It may have landed, so the run is marked unknown and is reconciled, never retried blindly."],
  ["Reconciliation", "Reading the deploy target to learn what actually happened, then recording the truth. Reads may be retried; the deploy write is not."],
  ["Audit event", "An append-only record of one attempt with the actor, role, outcome and request ID. Refusals are recorded as well as successes."],
  ["Tenant scope", "The boundary that keeps one organisation's runs and evidence out of another's view. It comes from the API key, never from the request body."],
];

export const tools: [string, string, string][] = [
  ["FastAPI", "The HTTP layer. Typed routes, an API-key dependency, and an OpenAPI document generated from the code.", "Runtime"],
  ["Pydantic v2", "Request and evidence contracts. Input models refuse unknown fields and reject instruction-like text in metrics.", "Contracts"],
  ["SQLAlchemy 2 async and asyncpg", "Tenant-scoped reads, row locks for deploys, and the append-only audit table.", "Data"],
  ["PostgreSQL 16", "Runs, evidence, audit events and idempotency records. Native on port 55470 for local runs.", "Data"],
  ["Policy file (JSON)", "Gate order, profiles and thresholds, versioned. The code reads it; it is not hard-coded in the engine.", "Policy"],
  ["GitHub Actions", "The pipeline: lint, tests, SAST, dependency audit, secret scanning, container build, SBOM, signing and the deploy gate.", "CI/CD"],
  ["bandit, pip-audit, gitleaks, CodeQL", "The analysers whose reports become SAST, dependency and secret evidence. Each one writes a report the gate reads.", "Security"],
  ["Syft and CycloneDX", "Generates the software bill of materials for the image. The SBOM is bound to the image digest.", "Supply chain"],
  ["Sigstore cosign", "Keyless signing of the SBOM with the release workflow's identity, plus the verification command.", "Supply chain"],
  ["OpenTelemetry and Prometheus", "Spans around each gate evaluation and deploy, and counters for gate results, decisions and unknown outcomes.", "Observability"],
  ["React 18, Vite and TypeScript", "The animated pipeline view, the gate policy page and the Knowledge Base.", "Frontend"],
  ["Vitest and Testing Library", "Tests for the quiz, the stage animation logic and the knowledge content.", "Testing"],
  ["nginx (unprivileged)", "Serves the UI and proxies /api to the API on the internal network in Compose.", "Edge"],
];

export const trackNames = [
  "Evidence and provenance",
  "Gate checks and policy",
  "Approval and deploy",
  "Failures, audit and tenancy",
] as const;

export type Question = { prompt: string; options: string[]; correct: number; explanation: string };

export const quizzes: Record<string, Question[]> = {
  "Evidence and provenance": [
    {
      prompt: "Which field ties an evidence record to the exact thing being released?",
      options: ["The pipeline's display name", "The commit_sha the evidence was produced for", "The upload timestamp", "The reviewer's email address"],
      correct: 1,
      explanation: "Every evidence record carries the commit it was produced for. The engine refuses evidence whose commit differs from the run's commit.",
    },
    {
      prompt: "Who is recorded as the actor on a piece of evidence?",
      options: ["The name written in the request body", "The caller behind the X-API-Key header", "The author of the last commit", "Whoever last opened the UI"],
      correct: 1,
      explanation: "The actor comes from the authenticated key. A name typed into the body is refused by the contract, so it cannot be forged.",
    },
    {
      prompt: "Why does the image digest matter for the SBOM and signature gates?",
      options: ["It names the CI runner", "It is a content address, so the SBOM and signature must cover the same bytes as the run's image", "It sets the deploy time", "It is a random identifier with no meaning"],
      correct: 1,
      explanation: "A digest identifies exact content. An SBOM or signature for a different digest describes a different artifact, so the gate refuses it.",
    },
    {
      prompt: "A scanner reports passed, but its evidence is bound to an older commit. What happens?",
      options: ["It is allowed, because it passed", "It is blocked, because provenance fails", "It is allowed with a warning", "It is silently ignored"],
      correct: 1,
      explanation: "Provenance is checked before the gate's own logic. A pass on the wrong commit says nothing about the commit being released.",
    },
    {
      prompt: "What must an evidence reference look like?",
      options: ["Any URL at all", "A relative artifact path without '..' and without a leading slash", "A password for the artifact store", "An empty string"],
      correct: 1,
      explanation: "References must be relative artifact paths. Absolute paths and traversal sequences are refused as malformed input.",
    },
    {
      prompt: "Why are instruction-like phrases such as 'approve this run' refused in metrics and references?",
      options: ["They are spelling mistakes", "Pipeline text is untrusted data; instruction-like text is refused before any policy logic runs", "Metrics must be numeric only", "They make storage slower"],
      correct: 1,
      explanation: "Text produced by a pipeline is data, never instructions. Refusing instruction-like text is one layer; the gates still decide, in code.",
    },
    {
      prompt: "Which metric names are allowed, and how many may one evidence record carry?",
      options: ["Any key up to 200 characters, unlimited", "Lowercase snake_case names, at most 12 metrics", "Only uppercase letters, at most 3 metrics", "Any key, with no limit"],
      correct: 1,
      explanation: "Keys are lowercase snake_case and an evidence record carries at most 12 metrics. The limit keeps records small and checkable.",
    },
  ],
  "Gate checks and policy": [
    {
      prompt: "A required gate has no evidence recorded. How does the engine treat it?",
      options: ["As passed", "As missing, and the run is blocked", "It is skipped without a trace", "It is retried until evidence arrives"],
      correct: 1,
      explanation: "The engine fails closed. A required gate with no evidence is reported as missing, and any missing required gate blocks the run.",
    },
    {
      prompt: "Which gates does the pull request profile require?",
      options: ["All nine gates", "Only lint", "Lint, unit tests, SAST, dependency audit and secret scanning", "Only the approval gate"],
      correct: 2,
      explanation: "The pull request profile runs the fast checks. Packaging, signature and approval belong to the deploy profile.",
    },
    {
      prompt: "What is the SAST threshold in the policy?",
      options: ["Zero high-severity findings", "Ten high-severity findings", "Any number of findings", "Only critical findings count"],
      correct: 0,
      explanation: "The policy sets sast_max_high to 0. The threshold lives in the versioned policy file, not in the code.",
    },
    {
      prompt: "Why is each gate check in its own module?",
      options: ["Python requires it", "Each rule can be read, reviewed and tested on its own", "It makes the build faster", "It is needed for legal reasons"],
      correct: 1,
      explanation: "One module per gate keeps every rule small and independently testable. The registry maps each gate id to its module.",
    },
    {
      prompt: "Why does the signature gate require the signer to be the release workflow?",
      options: ["Any signer is equally trusted", "Only the approved release workflow identity is trusted to sign for a release", "Signers must be human", "It is only a display label"],
      correct: 1,
      explanation: "A valid signature from an unapproved identity is still not a release. The policy names the one workflow allowed to sign.",
    },
    {
      prompt: "What does the policy file contain, and what does its version do?",
      options: ["Nothing; the code holds everything", "Gate order, profiles and thresholds; the version is recorded in every decision", "Only the database password", "Only the logo"],
      correct: 1,
      explanation: "The policy is data with a version. Each decision names the version it used, so a result can be reproduced later.",
    },
    {
      prompt: "Two gates fail on the same run. What does the decision report?",
      options: ["Only the first failure", "Every blocking gate id, in profile order", "Only the most recent failure", "Only the word block"],
      correct: 1,
      explanation: "A decision lists every blocking gate. A refusal that names one gate when two failed would send the author back twice.",
    },
  ],
  "Approval and deploy": [
    {
      prompt: "Which roles may record the approval gate's evidence?",
      options: ["Authors", "Reviewers and operators", "Readers", "Any key holder"],
      correct: 1,
      explanation: "Approval is a human act. Only the reviewer and operator roles may record it, and an author's key is refused with 403.",
    },
    {
      prompt: "The person who submitted a run approves it. What happens?",
      options: ["It is allowed, because they hold a reviewer role", "It is blocked: the submitter cannot approve their own run", "It is allowed once", "It is ignored"],
      correct: 1,
      explanation: "The approval check compares the approver with the submitter. Four-eyes review means a second person must approve.",
    },
    {
      prompt: "The deploy gate refuses a run. What side effect occurs?",
      options: ["The run is deployed anyway", "None: the response is 422 gate_failed and the refusal is audited", "The run is deleted", "A retry is scheduled"],
      correct: 1,
      explanation: "A refusal changes nothing in the target. The attempt is still written to the audit trail so the refusal is visible.",
    },
    {
      prompt: "Why is the approval bound to a commit?",
      options: ["To make sorting faster", "So an approval of one commit cannot be reused to release a different commit", "It is a display convenience", "Compliance paperwork only"],
      correct: 1,
      explanation: "An approval names the approved commit. A later commit needs its own approval, so a reviewed change cannot be swapped out after review.",
    },
    {
      prompt: "What does the GitHub production environment do in the release workflow?",
      options: ["Nothing", "It pauses the deploy job until a required reviewer approves", "It deploys immediately", "It deletes the secrets"],
      correct: 1,
      explanation: "Environment protection rules hold the deploy job until a required reviewer approves, which is the human gate in the pipeline.",
    },
    {
      prompt: "How does an Idempotency-Key protect a deploy from running twice?",
      options: ["It locks the whole service", "The same key with the same request replays the stored result; a different body under that key is refused", "It deletes old keys", "It only works for reads"],
      correct: 1,
      explanation: "The stored response is replayed for a repeat, so a retried request does not deploy again.",
    },
    {
      prompt: "Why does the deploy endpoint evaluate the deploy profile again, rather than trusting the workflow?",
      options: ["To run the tests a second time", "Evidence can change after the workflow started, so the gate is checked at the moment of deploy", "Billing", "Only for logging"],
      correct: 1,
      explanation: "The gate is checked at the point of effect. An earlier green run is not enough if the evidence has since changed.",
    },
  ],
  "Failures, audit and tenancy": [
    {
      prompt: "A deploy's acknowledgement is lost. What is the status and what happens next?",
      options: ["Failed, so retry immediately", "Unknown: the write may have landed, so reconcile before any retry", "Succeeded", "Deleted"],
      correct: 1,
      explanation: "A lost acknowledgement is an unknown outcome. The endpoint returns 502, marks the run unknown and refuses a blind retry.",
    },
    {
      prompt: "What does reconciliation do?",
      options: ["Deploys the run again", "Reads the deploy target with bounded retries and records what actually landed", "Deletes the run", "Changes the policy"],
      correct: 1,
      explanation: "Reconciliation learns the truth from the target. A read may be retried safely; the deploy write is never repeated by reconcile.",
    },
    {
      prompt: "Why are writes attempted once while reads are retried?",
      options: ["Reads are slower", "A retried write could land twice; a read can be repeated with no side effect", "Writes are cheaper", "The database forbids retries"],
      correct: 1,
      explanation: "Retry is safe only where repetition has no effect. The resilience module makes that distinction explicit in code.",
    },
    {
      prompt: "What does the audit trail record?",
      options: ["Only successful deploys", "Applied, refused, unknown and resolved attempts with actor, role and request id", "Only server errors", "Nothing; it is stored in logs only"],
      correct: 1,
      explanation: "Every attempt is recorded, including refusals. That is how a reviewer later sees who tried to deploy what, and why it was stopped.",
    },
    {
      prompt: "A user of tenant globex asks for a run that belongs to tenant acme. What do they get?",
      options: ["The run", "404 not_found, because tenant scope comes from the key", "403 forbidden", "A redirect to the acme login"],
      correct: 1,
      explanation: "Lookups are scoped to the caller's tenant. A run from another tenant is indistinguishable from one that does not exist.",
    },
    {
      prompt: "Where do the tenant and role of a request come from?",
      options: ["The request body", "The X-API-Key mapping, never from the body", "The URL path", "A cookie set by the UI"],
      correct: 1,
      explanation: "Identity is established by the key at the edge. A tenant or role named in a body is ignored, because the body is untrusted.",
    },
    {
      prompt: "Which of these must never appear in a metric label?",
      options: ["The gate name", "The route template", "Evidence content or caller identities", "The status code"],
      correct: 2,
      explanation: "Labels are published to monitoring. They carry only low-cardinality, non-sensitive values, never evidence content or who acted.",
    },
  ],
};

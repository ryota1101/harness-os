export const meta = {
  name: 'review-pipeline',
  description: 'Deep multi-agent diff review: scope the diff, run five dimension reviewers in parallel, adversarially refute every finding, synthesize a deduped severity-sorted report.',
  phases: [
    { title: 'Scope', detail: 'One agent diffs against the base ref and returns summary, changed files, risk areas.' },
    { title: 'Review', detail: 'Five parallel reviewers: correctness, security, edge-cases, spec-compliance, simplicity.' },
    { title: 'Verify', detail: 'Each unique finding faces two adversarial refuters; it survives unless both refute it.' },
    { title: 'Synthesize', detail: 'Dedupe by file+line, sort by severity, return confirmed vs rejected with stats.' }
  ]
};

// Base ref: optional args string, default HEAD (review the working tree vs HEAD).
const base = (typeof args === 'string' && args.trim()) ? args.trim() : 'HEAD';

const SEVERITY_RANK = { P0: 0, P1: 1, P2: 2, P3: 3 };

const scopeSchema = {
  type: 'object',
  properties: {
    diffSummary: { type: 'string' },
    files: { type: 'array', items: { type: 'string' } },
    riskAreas: { type: 'array', items: { type: 'string' } }
  },
  required: ['diffSummary', 'files', 'riskAreas']
};

const findingsSchema = {
  type: 'object',
  properties: {
    findings: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          title: { type: 'string' },
          file: { type: 'string' },
          line: { type: 'number' },
          severity: { type: 'string', enum: ['P0', 'P1', 'P2', 'P3'] },
          evidence: { type: 'string' },
          scenario: { type: 'string' }
        },
        required: ['title', 'file', 'severity', 'evidence', 'scenario']
      }
    }
  },
  required: ['findings']
};

const refuteSchema = {
  type: 'object',
  properties: {
    refuted: { type: 'boolean' },
    reason: { type: 'string' }
  },
  required: ['refuted', 'reason']
};

// ---------------------------------------------------------------- Scope
phase('Scope');

let scope = await agent(
  [
    `Scope a code review. Base ref: ${base}.`,
    '',
    'Procedure:',
    `1. Run: git diff ${base} --stat   then   git diff ${base}`,
    '2. Run: git log --oneline -10   to infer intent from recent commit messages.',
    '',
    'Return:',
    '- diffSummary: 3-6 sentences — what changed and the apparent intent.',
    '- files: every changed file path from the diff.',
    '- riskAreas: the spots most likely to hide defects (state handling, IO, auth, parsing, concurrency), each as "path-or-area: short reason".',
    '',
    'If the diff is empty, say so in diffSummary and return empty arrays. Report only what the commands actually show.'
  ].join('\n'),
  { label: 'scope-diff', phase: 'Scope', schema: scopeSchema }
);

if (!scope) {
  scope = {
    diffSummary: `Scoping agent unavailable. Reviewers must run git diff ${base} themselves.`,
    files: [],
    riskAreas: []
  };
}

log(`Scope: ${scope.files.length} changed file(s); risk areas: ${scope.riskAreas.join('; ') || 'none flagged'}`);

// ---------------------------------------------------------------- Review
phase('Review');

const dimensions = [
  {
    name: 'correctness',
    charge: 'Logic errors, behavior that contradicts the evident intent, broken error handling, faulty state transitions, wrong API usage, data corruption.'
  },
  {
    name: 'security',
    charge: 'Concrete attack paths only: injection, path traversal, authn/authz gaps, secret exposure, unsafe deserialization, SSRF. No theoretical hardening advice — every finding must name attacker input and impact.'
  },
  {
    name: 'edge-cases',
    charge: 'Boundary inputs, empty/null/zero/negative cases, concurrency and ordering, unicode and encoding, resource exhaustion, failure of external calls (network, disk, subprocess).'
  },
  {
    name: 'spec-compliance',
    charge: 'Locate any linked spec or issue YOURSELF: grep docs/specs/ and docs/issues/ for references to the changed files, and check commit messages (git log) for issue/spec IDs. Then flag BOTH acceptance criteria the diff misses AND changes out of scope of the spec/issue. If no spec or issue covers this diff, state that and return no findings on this basis.'
  },
  {
    name: 'simplicity',
    charge: 'Over-engineering: needless abstraction, speculative generality, dead configuration, layers not paid for by any requirement. Flag only where you can state a concrete simpler alternative.'
  }
];

function reviewerPrompt(d) {
  return [
    `You are the ${d.name} reviewer in a multi-agent diff review. Base ref: ${base}.`,
    '',
    'Scope summary from a prior scoping agent:',
    `- Summary: ${scope.diffSummary}`,
    `- Changed files: ${scope.files.join(', ') || '(none listed — run the diff yourself)'}`,
    `- Risk areas: ${scope.riskAreas.join('; ') || '(none flagged)'}`,
    '',
    'Procedure:',
    `1. Run: git diff ${base}   to see the exact change.`,
    '2. Read the actual touched files in full context — review code, not hunks.',
    `3. Review ONLY for: ${d.charge}`,
    '4. Re-verify every candidate finding against the actual code before reporting it. Drop anything you cannot back with code you read.',
    '',
    'Rules:',
    '- No style nits — linters exist. No speculative refactors. Other dimensions are covered by other reviewers; stay in your lane.',
    '- Each finding: title, file, line, severity, evidence (quote the code), scenario (how it fails in practice).',
    '- Severity: P0 = breaks correctness/security in normal use; P1 = likely failure; P2 = narrow-case failure; P3 = minor.',
    '- An empty findings list is a valid result. Do not invent findings to look useful.'
  ].join('\n');
}

const reviewResults = await parallel(
  dimensions.map((d) => () => agent(reviewerPrompt(d), { label: `review-${d.name}`, phase: 'Review', schema: findingsSchema }))
);

const raw = [];
reviewResults.forEach((res, i) => {
  if (!res || !Array.isArray(res.findings)) return;
  for (const f of res.findings) raw.push({ ...f, dimension: dimensions[i].name });
});

// Dedupe by file+line (plain JS); keep the most severe duplicate.
const byKey = new Map();
for (const f of raw) {
  const key = `${f.file}:${f.line == null ? 0 : f.line}`;
  const prev = byKey.get(key);
  if (!prev || (SEVERITY_RANK[f.severity] ?? 9) < (SEVERITY_RANK[prev.severity] ?? 9)) byKey.set(key, f);
}
const unique = [...byKey.values()];

log(`Review: ${raw.length} raw finding(s) -> ${unique.length} unique by file+line.`);

// ---------------------------------------------------------------- Verify
phase('Verify');

const refuterLenses = [
  {
    name: 'code',
    angle: 'DOES THE CODE REALLY FAIL: read the cited file and line. Check whether the defect exists in the code as written — is the claim a misreading, or is the case already handled?'
  },
  {
    name: 'reach',
    angle: 'IS THE SCENARIO REACHABLE: trace callers, inputs, and configuration. Check whether the claimed failure scenario can actually occur in this codebase as wired.'
  }
];

function refuterPrompt(lens, finding) {
  return [
    'You are an adversarial refuter in a code review pipeline. A reviewer reported the finding below; your job is to FALSIFY it.',
    '',
    `Your lens — ${lens.angle}`,
    '',
    `Base ref of the reviewed diff: ${base} (run git diff ${base} to see the change).`,
    '',
    'Finding:',
    JSON.stringify(finding, null, 2),
    '',
    'Read the actual code before judging. Set refuted=true ONLY if you can show concretely that the finding is wrong under your lens, citing the code that proves it in reason. When uncertain, set refuted=false and say what remains unverified.'
  ].join('\n');
}

const verified = await pipeline(
  unique,
  async (_prev, finding, i) => {
    const verdict = await agent(refuterPrompt(refuterLenses[0], finding), {
      label: `refute-code-${i}`, phase: 'Verify', schema: refuteSchema
    });
    return { finding, verdicts: [verdict] };
  },
  async (prev, finding, i) => {
    if (!prev) return null;
    const verdict = await agent(refuterPrompt(refuterLenses[1], finding), {
      label: `refute-reach-${i}`, phase: 'Verify', schema: refuteSchema
    });
    return { finding: prev.finding, verdicts: prev.verdicts.concat([verdict]) };
  }
);

const confirmed = [];
const rejected = [];
for (const v of verified.filter(Boolean)) {
  const refutations = v.verdicts.filter(Boolean);
  const refuteCount = refutations.filter((r) => r.refuted).length;
  const entry = { ...v.finding, refutations };
  // Survives unless BOTH refuters refute it (refuters say refuted=false when unsure).
  if (refuteCount < 2) confirmed.push(entry);
  else rejected.push(entry);
}

log(`Verify: ${confirmed.length} finding(s) survived, ${rejected.length} refuted by both lenses.`);

// ---------------------------------------------------------------- Synthesize
phase('Synthesize');

confirmed.sort((a, b) => (SEVERITY_RANK[a.severity] ?? 9) - (SEVERITY_RANK[b.severity] ?? 9));
rejected.sort((a, b) => (SEVERITY_RANK[a.severity] ?? 9) - (SEVERITY_RANK[b.severity] ?? 9));

const stats = {
  base,
  filesInScope: scope.files.length,
  rawFindings: raw.length,
  uniqueFindings: unique.length,
  confirmed: confirmed.length,
  rejected: rejected.length
};

log(`Done: ${stats.confirmed} confirmed (top severity ${confirmed[0] ? confirmed[0].severity : 'n/a'}), ${stats.rejected} rejected, from ${stats.rawFindings} raw findings vs ${base}.`);

return { confirmed, rejected, stats };

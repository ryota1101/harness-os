export const meta = {
  name: 'audit-codebase',
  description: 'Loop-until-dry codebase audit across four lenses (bugs, security, tech-debt, docs-drift); each round avoids prior finds, every fresh finding is adversarially refuted; useful when adopting the harness into an existing repo.',
  phases: [
    { title: 'Scan', detail: 'Up to 3 rounds of four parallel finders; stop after 2 consecutive empty rounds or on budget guard.' },
    { title: 'Verify', detail: 'One adversarial refuter per fresh finding; unrefuted findings are confirmed.' },
    { title: 'Report', detail: 'Confirmed findings sorted by severity, plus rounds run and stats; file via scripts/issue.py.' }
  ]
};

// Optional focus string narrows the audit (e.g. "the scripts/ directory" or "auth handling").
const focus = (typeof args === 'string' && args.trim()) ? args.trim() : '';

const SEVERITY_RANK = { P0: 0, P1: 1, P2: 2, P3: 3 };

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

const lenses = [
  {
    name: 'bugs',
    charge: 'Real defects: logic errors, broken error handling, race conditions, off-by-one, wrong API usage, paths that crash or corrupt data under normal inputs.'
  },
  {
    name: 'security',
    charge: 'Concrete attack paths only: injection, path traversal, authn/authz gaps, secrets committed to the repo, unsafe deserialization, command execution from untrusted input. Every finding must name attacker input and impact — no theoretical hardening advice.'
  },
  {
    name: 'tech-debt',
    charge: 'Debt with a concrete cost: duplicated logic that has already diverged or will, dead code, fragile coupling across module boundaries, critical paths with no test coverage. Skip aesthetic preferences.'
  },
  {
    name: 'docs-drift',
    charge: 'Drift between docs and code: claims in docs/ARCHITECTURE.md or finalized ADRs under docs/adr/ that the code contradicts, and invariants the code enforces that the docs misstate. Read the docs first, then verify each claim against actual code.'
  }
];

function finderPrompt(lens, round, alreadyFound) {
  return [
    `You are the ${lens.name} finder in round ${round} of a codebase audit. Audit the repository at the current working directory.`,
    focus ? `Operator focus: ${focus}. Prioritize it, but report anything serious you hit on the way.` : 'No specific focus — audit the whole repository.',
    '',
    `Look ONLY for: ${lens.charge}`,
    '',
    'Procedure:',
    '1. Explore with Glob/Grep to pick targets, then Read the actual files. Never report on code you have not read.',
    '2. Re-verify every candidate finding against the actual code before reporting it.',
    '',
    'Already found in this audit (do NOT re-report these — look elsewhere, in files and areas not listed):',
    alreadyFound.length ? alreadyFound.map((k) => `- ${k}`).join('\n') : '- (nothing yet)',
    '',
    'Rules:',
    '- No style nits — linters exist. No speculative refactors. Concrete, evidenced problems only.',
    '- Each finding: title, file, line, severity, evidence (quote the code), scenario (how it bites in practice).',
    '- Severity: P0 = data loss/compromise or always-broken; P1 = likely failure; P2 = narrow-case failure or costly debt; P3 = minor.',
    '- An empty findings list is a valid result — it is how this audit knows it is done. Do not pad.'
  ].join('\n');
}

// ---------------------------------------------------------------- Scan
phase('Scan');

const seen = new Set(); // key: file + title
const fresh = [];
let totalRaw = 0;
let roundsRun = 0;
let emptyStreak = 0;
let stoppedBy = 'max rounds';

for (let round = 1; round <= 3; round++) {
  if (emptyStreak >= 2) {
    stoppedBy = 'two consecutive empty rounds';
    break;
  }
  if (budget.total && budget.remaining() < 60000) {
    stoppedBy = 'budget guard (<60000 remaining)';
    log(`Budget guard: ${budget.remaining()} of ${budget.total} remaining — stopping scan before round ${round}.`);
    break;
  }

  roundsRun = round;
  const alreadyFound = [...seen];
  const results = await parallel(
    lenses.map((l) => () => agent(finderPrompt(l, round, alreadyFound), {
      label: `find-${l.name}-r${round}`, phase: 'Scan', schema: findingsSchema
    }))
  );

  let newThisRound = 0;
  results.forEach((res, i) => {
    if (!res || !Array.isArray(res.findings)) return;
    for (const f of res.findings) {
      totalRaw++;
      const key = `${f.file} :: ${f.title}`;
      if (seen.has(key)) continue;
      seen.add(key);
      fresh.push({ ...f, lens: lenses[i].name, round });
      newThisRound++;
    }
  });

  emptyStreak = newThisRound === 0 ? emptyStreak + 1 : 0;
  log(`Round ${round}: ${newThisRound} new finding(s) (${totalRaw} raw so far, ${fresh.length} unique).`);
}

log(`Scan done after ${roundsRun} round(s); stopped by: ${stoppedBy}.`);

// ---------------------------------------------------------------- Verify
phase('Verify');

function refuterPrompt(finding) {
  return [
    'You are an adversarial refuter in a codebase audit. A finder reported the finding below; your job is to FALSIFY it.',
    '',
    'Finding:',
    JSON.stringify(finding, null, 2),
    '',
    'Procedure: Read the cited file and the surrounding code in the current repository. Check both that the claimed problem exists in the code as written AND that the scenario is actually reachable.',
    'Set refuted=true ONLY if you can show concretely that the claim is wrong (the code already handles it, the cited code does not exist, the scenario cannot occur) — cite the proving code in reason. When uncertain, set refuted=false and say what remains unverified.'
  ].join('\n');
}

const verified = await pipeline(
  fresh,
  async (_prev, finding, i) => {
    const verdict = await agent(refuterPrompt(finding), {
      label: `refute-${i}`, phase: 'Verify', schema: refuteSchema
    });
    return { finding, verdict };
  }
);

const confirmed = [];
const rejected = [];
for (const v of verified.filter(Boolean)) {
  if (v.verdict && v.verdict.refuted) rejected.push({ ...v.finding, refutation: v.verdict.reason });
  else confirmed.push({ ...v.finding, refutation: v.verdict ? v.verdict.reason : 'refuter unavailable; unrefuted by default' });
}

log(`Verify: ${confirmed.length} confirmed, ${rejected.length} refuted.`);

// ---------------------------------------------------------------- Report
phase('Report');

confirmed.sort((a, b) => (SEVERITY_RANK[a.severity] ?? 9) - (SEVERITY_RANK[b.severity] ?? 9));

const stats = {
  focus: focus || null,
  roundsRun,
  stoppedBy,
  rawFindings: totalRaw,
  freshFindings: fresh.length,
  confirmed: confirmed.length,
  rejected: rejected.length,
  byLens: lenses.reduce((acc, l) => {
    acc[l.name] = confirmed.filter((f) => f.lens === l.name).length;
    return acc;
  }, {})
};

log(`Audit complete: ${confirmed.length} confirmed finding(s) over ${roundsRun} round(s). File each as an issue: python3 scripts/issue.py new "<title>" -p <P0..P3> --labels audit`);

return { confirmed, roundsRun, stats };

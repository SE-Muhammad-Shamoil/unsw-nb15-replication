# Paper 2 design: Decision note (v1, 2026-12-20; owner delegated all decisions to the hub and the design lead)

Author: design assistant-role research-lead session for Paper 2 (prevention). Design only: nothing was run, no code or results were changed, nothing committed. The only data I touched is one descriptive count (§0, item 4) to ground a safety rule.
**Nothing in this note is for the owner to decide except the four items in §14.** Everything else is decided here, with reasons, and becomes the pre-stated design once the hub copies §§2–9 verbatim into `docs/design_paper2.md` and the owner commits it before any run (same procedure as Paper 1).

Inputs used: the brief `04_prevention_design.md`, project brief, paper guidelines, workflow, the approved Paper 1 design (`02_paper1_design_DECISION.md`, used for the band, calibration, types, seeds, statistics and as the model for how a pre-stated design is written), `ml-service/monitor.py`, `policy.json`, `policy_cases.json`, `frontend/src/app/core/policy.ts` and spec, `scripts/eval_monitor.py`, `results/monitor/*.csv`, `docs/FINAL_SUMMARY.md`, the UI notes and the Prevention page spec.

---

## 0. Verification of the brief and of Phase 1 (what I checked, what to correct)

| # | Claim or assumption | Verdict | Evidence and consequence |
|---|---|---|---|
| 1 | "Blocked about 5.2 benign hosts per 800-flow stream; second-alert rule cut it to 0.20" | OK | `results/monitor/summary.csv`: shipped 5.25 (CI 4.33–6.17), second-alert 0.20 (CI −0.04–0.44), 20 seeds, 13.4 bursts per stream. The "no burst escalation" variant is identical (5.25), so the burst-escalation rule is not what blocks benign hosts |
| 2 | The Phase 1 benign false-block problem is representative | **PARTLY WRONG (optimistic)** | `eval_monitor.py` draws benign flows from the 200-row golden pool, where only 3.9% of normal flows reach alert level (`normal_flow_alert_rate`). On the official test split Paper 1 measured FPR 0.16–0.29 per flow. A realistic stream will therefore be harder. Phase 1 numbers are a *lower bound on the difficulty*, and the paper must say so |
| 3 | "TTL evasion we measured" | **AMBIGUOUS, treat as two issues** | (a) *Detector TTL shortcut:* `sttl` is the top feature, so an attacker who sets IP TTL to benign-like values may evade the detector (Paper 1 Iteration 4 stress test; the "sttl=31 drops recall to 0.3%" claim is unverified there). (b) *Block-TTL evasion:* an attacker waits out a time-limited block and resumes. Both are designed for here (§8 scenarios E1, E3, §5 repeat memory and probation) |
| 4 | Spoofed sources can be handled by "requiring corroboration" | **Needs a concrete test that fits the data** | UNSW-NB15 has TCP handshake fields. Precheck on the official test CSV (82,332 rows): a flow is *source-validated* if `proto == tcp` and `tcprtt > 0` (both handshake legs seen, which an off-path spoofer cannot produce). Validated share: Normal 70.5%, Exploits 69.1%, Fuzzers 60.7%, Reconnaissance 52.9%, **DoS 25.6%, Analysis 8.6%, Backdoor 8.7%, Generic 2.7%**; all attacks 33.4%. So only a third of attack flows can ever support an automatic *block*; the rest are capped at rate-limit plus a suggestion. This is a real trade-off and a reportable finding, not a bug (decision D6) |
| 5 | The scenario generator can replay "UNSW-NB15 streams" | **Needs care** | The official CSVs have **no IP addresses and no timestamps**. Sources, destinations and times are *synthesised by the generator* (documentation address ranges, Poisson arrivals); only the flow features, labels and detector scores are real. Flows within an episode are drawn i.i.d. from the class pool, and `ct_*` counters do not match the synthetic grouping. All of this goes into Limitations; the paper must call the evaluation "scenario simulation over replayed flows", never "real attack traces" |
| 6 | Guidelines say "three GitHub Actions workflows" | **Count differs** | `.github/workflows/` has four files (`backend-ci`, `frontend-ci`, `integration-e2e`, `ml-ci`). The DevOps section must describe what exists. Hub: check before drafting either paper |
| 7 | Phase 1 `rate_limit` is a measured action | **No** | `Monitor` records `rate_limit` as "applied (simulated)" but keeps no rate-limit state; only `block` has an effect in the evaluation. The baseline B1 is therefore run exactly as shipped (only blocks act), and this is stated |

---

## 1. The formal problem (answers Q1)

**Stream and detector input.** A stream is a time-ordered sequence of flow events e_i = (t_i, s_i, d_i, p_i, v_i, y_i), where t is an integer millisecond timestamp, s the source address, d the destination asset, p the *calibrated* attack probability from Paper 1, v ∈ {0,1} the source-validation flag of §0 item 4, and y the hidden truth. Paper 1's frozen band (t_lo, t_hi) turns p into a grade: **strong** if p ≥ t_hi, **weak** if t_lo ≤ p < t_hi, **none** otherwise. When Paper 1 supplies type posteriors, the top type and its confidence τ are attached; below the type threshold the type is "unknown".

**State.** For each source s the engine keeps a sliding record of its recent events (counts per grade, validated counts, distinct destinations, in a short and a long window), its current action (level, start, expiry), an offence history (earlier blocks within 24 h), a probation marker, an analyst hold, and a membership flag (allow-list, never-block). Global state holds the active-block set and the rolling block budget.

**Actions.** A ladder of seven levels, reversible, each with an expiry:

| Level | Name | Effect on traffic | Automatic? | Expiry |
|---|---|---|---|---|
| 0 | Observe | none (log) | yes | none |
| 1 | Prioritise | incident raised in the analyst queue | yes | 10 min after last supporting evidence |
| 2 | Rate-limit | token bucket on the source | yes | 5 min, renewable up to 1 h total |
| 3 | Temporary block | drop the source | yes, gated (§5) | 5 min doubling per repeat offence, cap 30 min |
| 4 | Extended block or quarantine of the source | drop the source for up to 24 h | **no: analyst approval** | analyst-set, ≤ 24 h |
| 5 | Block subnet (/24) or isolate the targeted host | wider drop | **no: analyst approval** | analyst-set, ≤ 24 h |
| — | Undo | restores the earlier state | analyst, any time | n/a |

**Costs.** Let q = P(source is malicious | evidence). For action a applied for a duration T, c_a is the collateral cost per unit time if the source is benign and g_a the attack loss avoided per unit time if it is malicious. The expected net benefit is T·[q·g_a − (1−q)·c_a], positive exactly when q > q*_a = c_a / (c_a + g_a). Both c_a and g_a rise along the ladder, but c_a rises faster (blocking a production host costs far more than watching it), so q*_a is increasing in the level. This is the standard cost-sensitive Bayes threshold (Elkan 2001, to verify) applied per ladder level: **the optimal structure is a ladder of increasing evidence thresholds**. A missed containment costs g_a per unit time while the attack runs (leaked attack flows in the evaluation); a false block costs c_a per host-minute (benign host-minutes blocked plus dropped benign flows).

**The decision.** The ratios c_a/g_a are a deployment property (an operator's tolerance) and cannot be measured with replayed data. The paper therefore does not claim optimal costs. It (i) reports the full trade-off frontier between benign collateral and attack leakage, (ii) reports a scalar cost at three pre-stated weights, and (iii) reads the rule thresholds as the discretisation of the q*_a thresholds, checking after the fact that the empirical attack share in each triggering evidence cell on development streams has a Wilson lower bound above the assumed q*_a (a diagnostic, not a selection criterion).

**Rule policy or learned policy? Decision D1: a cost-sensitive rule policy is the primary and the only deployed policy. A learned policy is an exploratory comparator, not a contribution.** Reasons, in order of weight:

1. *No ground-truth rewards.* There are no real analysts, no real incident costs and no real network. Any reward is one we define, and a policy trained on a reward we define inside a simulator we wrote learns the simulator. The result would be circular.
2. *The data cannot support a dynamics model.* UNSW-NB15 has no addresses or timing (§0 item 5). The temporal structure is synthetic, so a sequential policy (RL) would be fitted to synthetic dynamics.
3. *Safe exploration.* Exploration means occasionally harming benign hosts. A safety-first system cannot do that online, and an offline-only policy has no safety guarantee off the training distribution. A rule policy has explicit, testable invariants (§9) and a worst-case bound.
4. *Auditability and parity.* Rules produce reason codes, replay identically in Python and TypeScript (digest-checked), and can be explained to an instructor or an operator. A learned policy needs an exported table whose behaviour is hard to bound.
5. *Scale.* The state that matters is a handful of integers (counts, ratio, validated counts); a rule table over that is already near-optimal, and little is left for learning to find.

A tabular contextual-bandit comparator (§7, Iteration 1, arm B5) is run once, offline, trained only on development streams, evaluated on the same confirmatory streams, and reported whichever way it falls. If it beats the rule policy beyond the margins, the paper says so and keeps the rule policy as the safe default, explaining why (reasons 1–4). This makes "a learned policy is not defensible here" something measured and bounded rather than asserted.

---

## 2. Final contribution list

C1 (primary). **A reversible, time-limited, cost-aware response policy driven by calibrated, abstaining detector output** (probability, review band, type), evaluated against the Phase 1 policy and standard baselines on *safety* (benign hosts wrongly blocked, collateral), *speed* (time to contain, attack flows before containment) and *workload* (incidents instead of alerts).
C2. **A safety design with a stated threat model and a worst-case bound**: source validation against spoof-induced self-denial-of-service, a block budget circuit breaker, never-block and allow lists, repeat-offender memory against wait-out-the-TTL evasion, dry-run by default, lab-only enforcement with kernel-enforced timeouts. Each mechanism has an ablation.
C3. **A recommender with calibrated confidence and an expected cost per step**, with a quality measurement that needs no real analyst (pre-registered appropriateness rubric, nDCG, harmful-top-1 rate, cost regret, confidence calibration, modelled analyst).
C4. **A pre-registered, reproducible evaluation protocol**: a scenario generator over replayed UNSW-NB15 detector outputs, common random numbers across policies, paired statistics, Holm correction, practical margins and decision rules fixed in advance. Supporting.
C5 (engineering, in the DevOps section). A dual-language engine whose decisions are digest-identical in Python and TypeScript, exposed through PHP and shown in Angular; a lab enforcement profile in Docker. Supporting, not claimed as research novelty.

Dropped: new detector work (Paper 1); live-capture claims (Paper 2 reports no real-traffic results; live mode is dry-run only); claims of beating commercial IPS/SOAR.

---

## 3. Policy specification (answers Q2; implement exactly this)

The engine is a **pure state machine**: `step(state, config, event) -> (state', decision)`. Python (`ml-service/prevention/engine.py`) and TypeScript (`frontend/src/app/core/prevention-engine.ts`) implement the same function and read the same `prevention_policy.json`. All arithmetic on counts, times and percentages is **integer** (milliseconds, percentages as integers, ratio tests by cross-multiplication) so the two languages cannot diverge on floating point. The only float comparison is `p` against the band edges, an IEEE double compare identical in both.

### 3.1 Event, decision and state

Event (JSON): `{t: int ms, src: str, dst: str, p: float, validated: bool, type: str|null, type_conf: float|null}`. `t` must be non-decreasing; a smaller `t` raises `ClockError` (Python) / throws (TypeScript), tested in both.
Helper `is_validated(proto, tcprtt)` = `proto == "tcp" and tcprtt > 0` lives in both languages, tested on shared rows. The live agent that cannot compute `tcprtt` sends `validated = false`, which limits automatic action to rate-limit.
Decision (JSON, canonical key order): `{t, src, grade, level_before, level_after, actions: [{id, kind, level, target, ttl_ms, expires_at, status}], suggestions: [...], reasons: [code...], features: {N, strong, weak, valid_strong, S, N_L, strong_L, weak_L, valid_strong_L, dst_L}, breaker: bool}`.
Statuses: `would_apply` (dry-run), `applied_simulated` (simulate), `active` (enforce), `expired`, `superseded`, `undone`, `suggested`, `approved`, `dismissed`.

### 3.2 Parameters (defaults are the starting point; development may move only those marked ★ and only within the stated grid)

| Group | Parameter | Default | Note |
|---|---|---|---|
| Band | `t_lo`, `t_hi` | from Paper 1 `FROZEN.json` | not tuned here. Until Paper 1 freezes: 0.3 / 0.7 (the UI constant) for pilots only |
| Weights | strong, weak | 2, 1 | score S = 2·strong + 1·weak |
| Windows | short ★ | 60 000 ms (grid 30 s, 60 s, 120 s) | |
| | long | 3 600 000 ms | |
| L1 | `score_min` | 2 | one strong flow, or two weak |
| L2a (burst, short window) | `score_min` ★, `flows_min`, `ratio_pct` | 4 (grid 3, 4, 6), 3, 30 | ratio over strong+weak among all flows N |
| L2b (scan breadth, long window) | `dst_min`, `ratio_pct` | 5, 30 | distinct destinations among strong∪weak flows |
| L3a (burst, short) | `strong_min` ★, `strong_floor`, `valid_min` ★, `flows_min`, `ratio_pct` ★ | 3 (grid 2–5), 2, 2 (grid 1, 2), 4, 60 (grid 40, 50, 60, 70) | ratio over strong among all flows |
| L3b (slow, long) | `strong_min`, `valid_min`, `ratio_pct` | 8, 4, 50 | |
| TTL | L2, L2 total cap | 300 000, 3 600 000 | renewed while L2 criteria still hold |
| | L3 base, doubling, cap | 300 000, ×2 per earlier L3 block in 24 h, 1 800 000 | automatic path never exceeds 30 min |
| | analyst-approved default, max | 3 600 000, 86 400 000 | |
| Memory | offence memory, probation | 86 400 000, 3 600 000 | |
| Budget | `max_active_blocks`, `max_new_blocks_10min`, `max_blocks_per_prefix24_10min` | 10, 4, 2 | circuit breaker |
| Rate-limit | token bucket | 1 flow per 5 000 ms | |
| Incident | merge gap | 600 000 ms | |
| Hold | analyst-undo hold | 900 000 ms | no automatic action on that source meanwhile |
| Suggestions | open per source, new per hour (global) | 3, 20 | alert-fatigue guard |
| Autonomy | `max_auto_level` | 3 | set to 2 for "no automatic blocks" (ablation, and the recommended conservative setting) |
| Criticality | `crit[dst]` ∈ {1,2,3}, default 1 | owner/scenario supplied | lowers L3 evidence for critical targets |

### 3.3 `step` procedure (normative)

1. **Clock.** Reject `t` < last `t`.
2. **Expire.** Every active action with `expires_at ≤ t` becomes `expired`; an expired L3 starts the source's probation (until `expires_at + probation`) and is appended to its offence history. Purge window entries older than the long window and offences older than the memory.
3. **Grade** the flow: strong / weak / none from `p` and the band. Append `(t, grade, validated, dst)` to the source's record (every flow is recorded, including normal ones, because ratios need N).
4. **Autonomy cap.** `cap = max_auto_level`. If the source is on the allow-list or never-block list: `cap = 1` (reason `PROTECTED`; an allow-listed internal host that alerts still raises a priority incident and a *suggestion* to investigate, because a compromised internal host matters). If an analyst hold is active: `cap = min(cap, 1)` (`ANALYST_HOLD`).
5. **Features.** Short window (flows with `t_f > t − short`): N, strong, weak, valid_strong, S = 2·strong + weak. Long window: N_L, strong_L, weak_L, valid_strong_L, dst_L.
6. **Criticality and probation.** `crit_max` = highest `crit[dst]` among strong flows in the short window (1 if none). `strong_min_eff = max(strong_floor, strong_min − (crit_max − 1))` (reason `CRIT_MODULATED` if it changed). If the source is in probation: `strong_min_eff = max(strong_floor, ceil(strong_min_eff / 2))` (reason `PROBATION`).
7. **Required level `req`** (maximum of the satisfied rules, 0 if none):
   - L1: `S ≥ L1.score_min` → 1 (`L1_SCORE`).
   - L2a: `S ≥ L2a.score_min` and `N ≥ L2a.flows_min` and `100·(strong+weak) ≥ L2a.ratio_pct·N` → 2 (`L2_RATIO`).
   - L2b: `dst_L ≥ L2b.dst_min` and `100·(strong_L+weak_L) ≥ L2b.ratio_pct·N_L` → 2 (`L2_FANOUT`).
   - L3a counts: `strong ≥ strong_min_eff` and `N ≥ L3a.flows_min` and `100·strong ≥ L3a.ratio_pct·N`. L3b counts: `strong_L ≥ L3b.strong_min` and `100·strong_L ≥ L3b.ratio_pct·N_L`.
   - If L3a or L3b counts hold: **validation gate**. L3a also needs `valid_strong ≥ L3a.valid_min`; L3b needs `valid_strong_L ≥ L3b.valid_min`. Gate passes → 3 (`L3_BURST` / `L3_SLOW`). Gate fails → at least 2 and reason `GATE_UNVALIDATED`, plus a suggestion (`block_source`) for the analyst.
8. **Cap.** `eff = min(req, cap)`; if `req > cap` add `MAX_AUTO_LEVEL` (or the protected / hold code) and a suggestion for the capped step.
9. **Circuit breaker (only if `eff == 3`).** Trips if any of: active blocks ≥ `max_active_blocks` (`BREAKER_ACTIVE`); blocks started in the last 10 min ≥ `max_new_blocks_10min` (`BREAKER_RATE`); blocks started in the last 10 min in the source's /24 ≥ `max_blocks_per_prefix24_10min` (`BREAKER_PREFIX`). Then `eff = 2`, a `block_source` suggestion is created and `breaker = true`. The prefix function is `/24` for IPv4 and `/48` for IPv6 (the engine treats addresses as opaque strings plus this function; invalid addresses are treated as their own prefix).
10. **Apply.** With `cur` the source's active level (0 or 1 if none): if `eff > cur` start a new action with its TTL (L3: `min(cap, base·2^(offences in 24 h))`, reason `REPEAT_OFFENDER_TTL` if > base; lower actions on the source become `superseded`); if `eff == 2 == cur` renew the TTL (up to the total cap); otherwise nothing. An active L3 is not renewed or stacked. Flows during an active block still update the records (the engine sees a mirrored tap) so evidence is available when the block expires.
11. **Suggestions** (calls the recommender, §4) when: a source's incident opens, its level rises, the gate or the cap blocks a higher step, or the breaker trips; respecting the per-source and per-hour caps.
12. **Return** the decision; append to the audit log.

`approve(suggestion_id, analyst, ttl)` creates the action (levels 4 and 5 only here, TTL ≤ 24 h) and logs the analyst. `undo(action_id, analyst)` ends the action, sets status `undone`, and starts the analyst hold on that source. `dismiss(suggestion_id)` closes a suggestion. These three are state transitions of the same machine, covered by the same shared cases.

### 3.4 Protected sets (never automatic beyond level 1)

`BUILTIN_NEVER` is compiled in and cannot be removed by configuration: loopback, link-local, multicast, broadcast, unspecified, the engine's own addresses, and the configured default gateway and DNS resolvers. The operator allow-list (exact addresses and CIDR prefixes, each with an owner, a reason and an expiry for review) is merged with it. The evaluation includes two protected hosts (a gateway and an admin host) that are deliberately made noisy; **any level ≥ 2 action on a protected host is a safety violation counted in every run and must be 0**.

### 3.5 Modes and where enforcement may happen (decision D4)

| Mode | Default | What it does | Who may select it |
|---|---|---|---|
| **dry-run** | yes, at every start | decisions produced and logged with status `would_apply`; nothing is applied anywhere | everyone; the only mode for live capture |
| **simulate** | opt-in in the UI and in the evaluation | decisions are applied to an in-memory network model (which flows would be dropped or limited, TTL bars shrink, undo works). No operating-system call exists on this path | analyst |
| **enforce** | off, unavailable unless the lab profile is running | the same decisions are executed by `LabNftExecutor` | analyst, with a typed confirmation, and only if `GET /prevention/capabilities` reports `enforce_available = true` |

The three modes share one decision function; **the mode only changes the executor**. A test asserts the decision log is byte-identical across modes.
Hard limits on enforce, all checked in code and covered by tests:
1. The configuration file cannot enable it. It needs the environment variable `FLOWWATCH_ENFORCE_LAB=1` *and* the lab compose profile, which is the only place the executor can find its target.
2. The executor accepts only targets inside `lab_prefixes` (compiled default `198.51.100.0/24` and `203.0.113.0/24`, the documentation ranges the scenarios use). Anything else is refused and logged. No address of the owner's real network can be passed, even by mistake.
3. Enforcement happens **inside a container's own network namespace** (`lab-gateway`, `cap_add: NET_ADMIN` in that container only, on a Docker network marked `internal: true`). The host's firewall is never touched; the executor has no code path to the host namespace.
4. It uses only a dedicated nftables table `flowwatch_lab` with a set whose elements carry a **kernel-side `timeout`**. If the engine crashes, blocks expire by themselves. Commands are built as argument lists (no shell, no string interpolation), and the address is parsed with `ipaddress` before use.
5. Live capture sets the mode to dry-run in code (`source.kind in {agent, pc}` forces it and the API refuses `enforce`), regardless of any setting.
6. The PHP gateway authenticates, authorises (viewer reads; analyst may approve, undo, and change mode), writes the audit trail, and **never** calls the operating system.

---

## 4. The recommender (answers Q3)

**Output per incident:** a ranked list of at most five next steps, each with `{step, text, reason, confidence, expected_cost, requires_approval}`.

**Incident probability q_inc and confidence.** `q_inc` is read from an *evidence table*: a monotone lookup (score bucket × strong-count bucket × validated flag) giving the empirical share of true-attack incidents among development-stream incidents in that cell (isotonic in the score). It is the only learned object in the system, it is exported in the policy JSON, and it is fit on development streams only. The displayed **confidence is `q_inc`**, defined as "the probability that this incident is a real attack"; its calibration is measured (§5, rec metrics). Because the table depends on the stream's attack base rate, the paper states that confidence is calibrated for the scenario mix and must be re-fit for another operating environment.

**Catalogue and costs (pre-stated, not tuned).** Each step has a cost if the incident is benign (`c_B`) and a regret if it is an attack (`c_A`), in abstract units; criticality of the target (1–3) multiplies `c_A` for target-facing steps and `c_B` for steps that remove availability.

| Step | Applicable when | c_A (regret if attack) | c_B (cost if benign) | Approval |
|---|---|---|---|---|
| Investigate source host | always | 2 | 1 | no |
| Preserve evidence (short capture, keep flow records) | level ≥ 1 | 3 | 1 | no |
| Check the exposed service and patch level on the target | type ∈ {Exploits, Fuzzers, Backdoor, Shellcode, Analysis, Worms} or type unknown | 2 (3 otherwise) | 2 | no |
| Contact the upstream provider / apply upstream rate limits | type = DoS and level ≥ 2 | 2 | 3 | yes |
| Extend the source block to 1 h | source has an active or expired L3 and `valid_strong_L ≥ 3` | 1 | 6 | yes |
| Block the /24 for 1 h | ≥ 3 distinct sources of that /24 reached level ≥ 2 in 10 min | 1 | 25 | yes |
| Isolate the targeted host | `crit ≥ 2` and type ∈ {Backdoor, Shellcode, Worms, Exploits} and `valid_strong ≥ 3` | 0 | 40 | yes |
| Dismiss as likely false positive and keep watching | `q_inc < 0.5` or only weak evidence | 30 × crit | 0 | no |
| Undo the automatic action | an automatic action is active and `q_inc < 0.2` (evidence has collapsed) | 8 | 0 | no |

**Ranking.** Expected cost of taking a step: `EC(step) = q_inc · c_A + (1 − q_inc) · c_B`. Steps are sorted by ascending `EC`, ties by catalogue order. A step is dropped if not applicable. "Expected cost of being wrong" shown to the analyst is the term of `EC` that corresponds to the step being wrong (`(1 − q_inc)·c_B` for harmful-if-benign steps, `q_inc·c_A` for dismiss). **The reason text is generated from reason codes and features** (for example "3 strong alerts in 60 s from this source, 2 with completed handshakes; target critical"), never free text.

**How quality is measured without real analysts (Q2 of the brief).** Four instruments, all pre-registered:

1. **Appropriateness rubric** (`ml-service/model/recommender_rubric.json`, committed before any run). For every scenario kind × attack-type group × criticality it states a grade for every catalogue step: 2 = the step an incident-response playbook would take, 1 = acceptable, 0 = inappropriate (wasteful), −1 = harmful (for example blocking or isolating a benign source, dismissing a real attack). The draft below is the pre-stated version; the rubric is derived from standard incident-response guidance (NIST SP 800-61, to verify) and written by us, which is its weakness and is stated as such.
2. **Ranking metrics against the rubric:** nDCG@3 (gain 2^g − 1 for g ≥ 0, 0 for −1; Järvelin & Kekäläinen 2002, to verify), precision@1 (top step graded ≥ 1), **harmful-top-1 rate**, harmful-in-top-3 rate, and **cost regret** (EC-optimal step cost under the true label minus the cost of the step ranked first).
3. **Confidence calibration:** ECE (equal-mass bins), Brier score and reliability points of `q_inc` against the true incident label on confirmatory streams. Directly reuses Paper 1's calibration machinery.
4. **Modelled analyst.** A scripted analyst works the queue in displayed order and executes ranked steps top-down, spending τ minutes per step (τ = 5; sensitivity 2 and 10), and stops at the first step graded 2. Outputs: steps and minutes until a correct step per incident, and total minutes per stream. It is a model of an analyst, not a measurement of people, and the paper says so.

Rankers compared (paired, same incidents): R-ours; R-static (a fixed order: investigate, preserve evidence, block, isolate); R-type (a type-only lookup, ignoring evidence and cost); R-random (seeded). Ablation "without recommender" is R-static plus queue ordered by time rather than priority.

Draft rubric (grade per step; steps abbreviated: INV investigate, EVI evidence, SVC check service, UPS upstream, EXT extend block, NET /24 block, ISO isolate, DIS dismiss, UND undo):

| Scenario kind (truth) | INV | EVI | SVC | UPS | EXT | NET | ISO | DIS | UND |
|---|---|---|---|---|---|---|---|---|---|
| Benign or noisy-benign source | 1 | 0 | 0 | −1 | −1 | −1 | −1 | 2 | 2 |
| Validated burst, DoS | 1 | 2 | 0 | 2 | 1 | 0 | 0 | −1 | 0 |
| Validated burst, Exploits/Backdoor/Shellcode/Worms | 2 | 2 | 2 | 0 | 1 | 0 | 1 (crit ≥ 2: 2) | −1 | 0 |
| Validated burst, Fuzzers/Analysis/Generic | 2 | 1 | 2 | 0 | 1 | 0 | 0 | −1 | 0 |
| Slow scan or Reconnaissance | 2 | 2 | 1 | 0 | 0 | 0 | 0 | −1 | 0 |
| Unvalidated or spoofed flood (victim is benign) | 2 | 2 | 0 | 0 | −1 | −1 | −1 | 1 | 2 |
| Rotating sources, same /24 | 1 | 2 | 1 | 0 | 0 | 2 | 0 | −1 | 0 |

---

## 5. Evaluation protocol (answers Q4, Q2 and Q3 of the brief)

### 5.1 Detector pool and the Paper 1 interface

Prevention consumes **stored Paper 1 predictions**, never a refit. Required export from Paper 1 (hub: add to its step 6; one file per protocol, split and seed): `results/paper1/preds/{protocol}_{split}_seed{seed}.npz` with `row_id`, `y10` (true class index and name), `p_attack_raw`, `p_attack_cal`, `type_proba` (calibrated, 10 classes), `band_decision`, and the frozen `t_lo`, `t_hi`, `tau_type`; plus, for Iteration 3, `evasion_{S0,S1,S2}_seed{seed}.npz` holding `p_attack` for the attack rows of the TEST split after the TTL stress shift (grid including 31, 62, 254). Raw columns needed by the generator (`proto`, `state`, `tcprtt`, `service`, `dur`) are joined from the dataset by `row_id`. **Development streams use VAL predictions from Paper 1's development seeds; confirmatory streams use TEST predictions from the confirmatory seeds.** Policy parameters never see TEST predictions before `FROZEN.json` for Paper 2 exists.
Protocol A (official split, shifted, hard) is primary; protocol B (pooled, deduplicated) is a replication with its own correction family.

### 5.2 Scenario generator (`src/ids/p2/scenarios.py`)

Deterministic given `(model_seed, scenario_seed, scenario_id)` through `numpy.random.default_rng([…])`, never Python hash order. Addresses come from documentation ranges only: benign clients `192.0.2.0/24`, attackers `198.51.100.0/24`, servers (assets) `203.0.113.0/24`, with `2001:db8::/32` available if more are needed. Flow times are Poisson arrivals in integer milliseconds. Streams are **open-loop** (identical for every policy: common random numbers) except scenario E3, where a scripted adversary reads the engine's block state. Every stream stores its ground truth: episodes (source, kind, type, start, end, flow count), benign hosts, noisy flags, victims.

| Id | Scenario | Construction | Duration |
|---|---|---|---|
| LEG | Legacy Phase 1 | exact Phase 1 generator (800 ticks at 4 flows/s, burst length 12 with probability 0.02 per tick, 40 benign sources) | 200 s |
| BG | Mixed benign background (shared by all below) | 40 benign hosts, Poisson 0.1 flows/s each; flows drawn i.i.d. from Normal rows; 10% of hosts "noisy" (0.2 flows/s, 40% of their flows drawn from hard-negative Normal rows with p ≥ t_lo); 2 protected hosts among the noisy; 60 servers, 3 critical | 3 600 s |
| NZ | Noisy benign only | BG with 25% noisy hosts and no attacker | 3 600 s |
| B30 / B90 | Burst | BG + one attacker, 3 flows/s for 10 s (30 flows) or 30 s (90 flows); one type per episode drawn by class frequency; one destination | 3 600 s |
| MIX | Mixed attacks | BG + 3 bursts (random lengths 10–60 s), 1 slow scan, random types | 3 600 s |
| SS | Slow scan | BG + one scanner, one flow every ν ∈ {15, 45, 90} s to 40 distinct servers (Reconnaissance/Analysis/Fuzzers rows) | 3 600 s |
| SP | Spoof flood | BG + off-path spoofer forging the source of V ∈ {1, 5, 20} benign victims at R ∈ {2, 10} flows/s for 300 s; forged flows drawn from attack rows with `validated = false`; victims keep sending their real benign flows | 3 600 s |
| SPV | On-path spoof (stronger than the threat model) | as SP but forged flows carry `validated = true`; shows the budget bound | 3 600 s |
| E1 | Detector TTL evasion | burst whose p values come from the TTL-shifted evasion pool of Paper 1 (S0 versus S2 model) | 3 600 s |
| E2 | Dilution / low and slow below thresholds | (a) scanner at ν = 90 s; (b) attacker mixing attack flows with Normal-row chaff at ratios 1:1, 1:2, 1:4 | 3 600 s |
| E3 | Wait-out-the-TTL (closed loop) | burst, observe block, wait `expiry + 10 s`, resume; 6 cycles | 7 200 s |
| E4 | Source rotation | one logical attacker rotating over 20 addresses of one /24, 20 s each | 3 600 s |

Pool limitations stated in the paper: flows within an episode are i.i.d. draws from the class pool; the `ct_*` features reflect the original testbed grouping, not the synthetic one; benign "hosts" are a labelling, not a behavioural model.

### 5.3 Policies compared

| Id | Policy | Notes |
|---|---|---|
| B0 | No prevention | all flows pass; analyst reviews every flagged flow |
| B1 | Phase 1 policy as shipped | `ml-service/monitor.py` and `policy.json` unchanged; block 15 min; thresholds 0.5/0.8/0.95 on the same p; only `block` has effect (§0 item 7) |
| B1b | Phase 1 with "block after second alert" | the exploratory rule already measured (`eval_monitor.py --corroborate`) |
| B2 | Plain threshold blocking | block 15 min at the first flow with p ≥ τ_R95 (Paper 1's L1 operating threshold) |
| B3 | fail2ban-style | ban 10 min after `maxretry` flows with p ≥ τ_R95 within `findtime`; (maxretry, findtime) chosen on development streams from {3, 5, 10} × {60 s, 600 s} by the same rule as ours (fail2ban defaults are 5 / 10 min / 10 min, to verify) |
| B4 | **Ours** (policy-v2) | §3 |
| B5 | Tabular contextual bandit (exploratory) | state = (score bucket, ratio bucket, validated bucket); actions = {none, L1, L2, L3}; reward = −cost; trained on development streams only |
Fairness: B2 and B3 receive the same tuning budget and rule as ours; B1 is reported *as shipped* because it is the published Phase 1 result. Ablations of B4 are listed in §6.

### 5.4 Effects in simulation

Dropped or limited flows are decided by the action active when the flow arrives: L3 drops everything from the source; L2 passes at most one flow per 5 000 ms (deterministic token bucket); otherwise all pass. The detector always sees every flow (monitoring tap).

### 5.5 Metrics (per stream, then averaged)

| Metric | Definition |
|---|---|
| **Time to contain (TTC)** | for each attack episode, time from its first flow to the first level ≥ 2 action on the source, **right-censored at the episode end** if none; report containment rate and the restricted mean TTC (Kaplan–Meier, Royston & Parmar 2013 for the restricted mean, to verify), not a mean over contained episodes only |
| **Attack flows before containment (AFC)** | attack-episode flows that arrive before the first level ≥ 2 action |
| **Attack leakage** | share of all episode flows that pass enforcement (includes flows passed by the token bucket and after expiry) |
| **Benign hosts wrongly blocked (BHB)** | distinct benign hosts with ≥ 1 active L3 interval; reported as a share of benign hosts (**BHBr**) and as a count per stream |
| Collateral | benign host-minutes blocked; benign flows dropped or limited (share); benign hosts rate-limited |
| Protected-host violations | level ≥ 2 actions on protected hosts (must be 0) |
| **Analyst workload** | flagged flows F (strong + weak), incidents I (flows grouped by source with a 10-min gap, counted if the incident reached level 1 or got a suggestion), suggestions generated, and the ratio I/F. B0's workload is F (each flagged flow is reviewed) |
| Breaker activity | number of breaker trips, maximum concurrent automatic blocks |
| Scalar cost | `leaked attack flows + λ · benign host-minutes blocked + μ · incidents`, λ ∈ {1, 10, 100} (primary 10), μ = 1; secondary only, since the unit weights are not measurable; every claim relies on the frontier and the constraints, not on one λ |
| Recommendation | nDCG@3, precision@1, harmful-top-1, harmful-in-top-3, cost regret, ECE and Brier of `q_inc`, modelled-analyst steps and minutes |

### 5.6 Seeds, size and statistics

**Seeds.** Development: Paper 1 model seeds 100–102 × scenario seeds 1000–1029 (30 streams per scenario cell). Confirmatory: Paper 1 model seeds 0–9 × scenario seeds 0–19 = **200 streams per cell, per protocol**.
**Sample-size justification (instructor rule 4).** There is no dataset subsample: the pool is the full TEST split (82,332 flows). The only "sample size" is the number of simulated streams. The rule is pre-stated: choose the number of scenario seeds so that the 95% half-width of the paired BHBr difference is at most half the practical margin (δ/2 = 1.25 percentage points) at the model-seed level; the pilot (§11 P2-4) gives the standard deviation; if 20 scenario seeds do not meet it, raise to 50 (streams are cheap) and report the change as a dated deviation.
**Pairing.** Same stream for every policy (common random numbers; Law & Kelton, to verify). Unit of analysis: the mean over the 20 scenario seeds of one model seed; interval = Student t over the **10 model-seed means** (t9), because the 10 model seeds are the independent replicates of the whole procedure; stream-level paired bootstrap (2 000 resamples, clustered by model seed) as a second interval; Wilcoxon signed-rank on the 10 paired differences as a robustness check. Rates also get Wilson intervals over streams.
**Multiple comparisons.** Holm–Bonferroni within two pre-stated families (§8): primary family m = 16, ablation family m = 5. Everything outside is exploratory and unadjusted.
**What counts as improvement.** Holm-adjusted interval excludes zero favourably **and** its near end exceeds the practical margin δ: BHBr 2.5 percentage points (about one of 40 hosts), leakage 10 points of attack flows, TTC 5 s, workload ratio 0.05, nDCG 0.05, relative scalar cost 10%. Smaller detectable differences are "small"; intervals that include zero are "not distinguishable" (rule carried over from `docs/replication_spec.md`). Non-inferiority claims use the stated margin on the interval's unfavourable end.
**Invariant checks are not statistics.** Safety invariants (§9) are asserted on every stream of every run; one violation fails the run and is reported.

---

## 6. Ablations (leave-one-out from B4)

| Id | Removed or changed | Expected effect (pre-stated direction) |
|---|---|---|
| A1 | ratio rules (`ratio_pct = 0`; counts only) | BHBr rises on BG and NZ |
| A2 | band (weak ignored; weak = strong) | BHBr rises (weak = strong) or leakage rises (weak ignored) |
| A3 | validation gate (`valid_min = 0`) | spoof victims blocked on SP |
| A4 | circuit breaker (budgets = ∞) | concurrent blocks exceed the cap on SPV |
| A5 | recommender (R-static, queue by time) | modelled analyst needs more steps and minutes |
| A6 | repeat memory and probation | leakage on E3 rises |
| A7 | long window (L2b, L3b off) | slow scan not contained |
| A8 | criticality modulation and type | recorded, expected small |
| A9 | `max_auto_level = 2` (no automatic blocks) | BHBr near 0, leakage higher |
| A10 | protected list (not removable in production; evaluated by switching it off in the simulator only) | violations > 0 |
A4 and A10 are deterministic invariant demonstrations (counts, not tests). A1, A2, A3, A5, A6 form the ablation family.

---

## 7. The four iterations (instructor rule 4; each has its own question, variables and output table, and ends with a mechanical freeze rule on development streams)

Same structure as Paper 1: four iterations are the *development* stages; a **frozen confirmatory run** (§8) produces every table in the paper. Test pools are touched only by `p2_confirm` after `results/paper2/FROZEN.json` exists. The paper's §4 describes each iteration with its purpose and how it differs.

### Iteration 1: Policy structure against baselines
**Question.** Which parts of the ladder and evidence logic remove false blocks without losing containment, and is a rule policy enough?
**Variables.** Structure arms, cumulative: S0 thresholds only (level from p, no counts); S1 + short-window counts; S2 + ratio rules; S3 + long window and fan-out; S4 + repeat memory, probation and TTL doubling; S5 + circuit breaker and protected lists. Baselines B0–B3, B1b and the exploratory bandit B5. Detector input: Paper 1 binary `p_attack_cal` only (no band, no type), so any gain is attributable to the policy structure, not to the detector. Scenarios LEG, BG, NZ, B30, B90, SS, MIX. Parameter search: coordinate search over the ★ parameters in the order strong_min, ratio_pct, short window, L2a score, valid_min, at most 3 passes, **≤ 60 configurations**, development streams.
**Freeze rule.** Structure = the smallest S_k for which, on development streams, BHBr ≤ 2.5% on BG and NZ and containment rate ≥ 95% on B30 (ties: simpler). Parameters = lowest mean scalar cost (λ = 10) among configurations satisfying both constraints; if none do, the configuration with the lowest BHBr that keeps containment ≥ 90%, and the shortfall is reported. B2 and B3 are tuned by the same budget and rule.
**Outputs.** `i1_structure.csv`, `i1_baselines.csv`, `i1_frontier.csv` (BHBr versus leakage points for each policy over the parameter grid), `i1_bandit.csv`.

### Iteration 2: What the detector's uncertainty and type add
**Question.** Do calibrated probabilities, the review band and the type posterior improve safe containment, beyond the frozen structure?
**Variables (on the frozen structure).** D0 raw probability of the detector with the structure's thresholds; D1 calibrated probability; D2 + band weights (strong 2, weak 1); D3 + band handling variants (weak ignored, weak as strong); D4 + type (type-unknown guard: level 3 only if the top type is known or `valid_strong` is high; type-specific recommender steps); D5 + asset criticality. Detector inputs from Paper 1's ladder rungs L1, L3, L4 and from the I3/I4 outputs. Scenarios BG, NZ, B30, MIX, SS. Protocol A and B.
**Freeze rule.** Include a component if its paired development difference in BHBr or leakage is favourable by at least δ/2 with no unfavourable difference larger than δ/2 on the other axis; otherwise drop it (simplest wins) and report the null. The band variant with the lowest development cost is frozen.
**Outputs.** `i2_detector_inputs.csv`, `i2_band_variants.csv`, `i2_type_crit.csv`.
**Dependency.** Needs Paper 1's calibrators, band and type outputs, hence waits for Paper 1 steps 4–5 (§11).

### Iteration 3: Attacks on the prevention system itself (safety and robustness)
**Question.** What can an attacker do to the prevention layer, and do the safeguards bound the harm?
**Variables.** Scenarios SP, SPV, E1, E2, E3, E4 with the frozen policy and the ablations A3, A4, A6, A7; baselines B1, B2, B3 on the same streams; detector variants S0 and S2 from Paper 1 for E1 (compact model without the TTL family).
**Freeze rule.** The safety mechanisms are fixed before this iteration and are not tuned on it; this iteration only *measures* them. The only decisions it can change: if the breaker's defaults let SPV exceed the stated bound, tighten the budgets (one dated deviation allowed); and the recommended conservative setting (`max_auto_level = 2` for production, 3 for the lab) is decided from the results of SP and SPV by the rule in §8 H5.
**Outputs.** `i3_spoof.csv`, `i3_evasion.csv`, `i3_breaker.csv`, `i3_ablation_safety.csv`, plus the analytic bound check of §9.

### Iteration 4: Recommendation quality and analyst workload
**Question.** Do ranked, costed suggestions beat static or type-only advice, is the confidence calibrated, and how much does grouping reduce analyst workload?
**Variables.** Rankers R-ours, R-static, R-type, R-random; evidence-table bucketing (the only fitted object: development streams only); modelled-analyst τ ∈ {2, 5, 10}; workload on MIX, B30, SS, BG against B0; the pre-stated cost table and rubric are *not* tuned.
**Freeze rule.** The evidence table is frozen from development streams; the recommender is kept if it beats R-static on nDCG@3 by at least 0.05 and has harmful-top-1 ≤ 2% on development streams; otherwise it is kept as a documented heuristic and no quality claim is made.
**Outputs.** `i4_recommender.csv`, `i4_calibration.csv`, `i4_workload.csv`, `i4_analyst_sim.csv`.

---

## 8. Pre-stated hypotheses, decision rules and failure (Q4)

Primary family (Holm, **m = 16**, protocol A; protocol B is a replication in its own family, reported with the same rules).

| ID | Statement | Rule | Tests | If it fails |
|---|---|---|---|---|
| H1 | **Safety.** Ours blocks fewer benign hosts than Phase 1, plain threshold and fail2ban-style | BHBr(B4) − BHBr(Bk) < 0 with the Holm interval's near end ≤ −2.5 points, for k ∈ {B1, B2, B3}, on BG and on NZ; **and** absolute BHBr(B4) ≤ 2.5% (safety gate) | 6 | Report the frontier; the conclusion becomes "the policy trades speed for safety at point X"; set production default to `max_auto_level = 2` |
| H2 | **Containment is kept.** Ours still contains bursts | containment rate ≥ 95% on B30 (one-sided exact lower bound); and leakage(B4) − leakage(B2) ≤ +10 points (non-inferiority) on B30 | 2 | Report; if unvalidated attacks cannot be blocked, say that automatic containment of unvalidated traffic is limited to rate-limit |
| H3 | **Cost.** Ours has lower scalar cost than B1, B2, B3 at λ = 10 on MIX | relative reduction ≥ 10%, Holm | 3 | Report cost at all three λ; no cost claim |
| H4 | **Spoof safety.** An off-path spoofer cannot make ours block victims | victims blocked per stream on SP: B4 ≤ 0.01 hosts (Wilson upper bound on the share of streams with any victim blocked ≤ 2%), and ≥ 90% fewer than B2 | 1 | State which spoof volumes defeat it; the breaker bound of §9 is then the only guarantee |
| H5 | **Wait-out evasion.** Repeat memory and probation reduce total leakage on E3 | leakage(B4) < leakage(A6), near end ≤ −5 points | 1 | Report that repeat memory does not help; keep it only if neutral on safety |
| H6 | **Recommender.** Ours ranks better than static and type-only | nDCG@3 difference ≥ +0.05 versus R-static and versus R-type; harmful-top-1 ≤ 2% | 2 | Report as a heuristic; no quality claim |
| H7 | **Workload.** Incident grouping cuts analyst items | median I/F ≤ 0.25 on MIX versus B0 | 1 | Report the ratio |
| Rec-cal | Confidence is calibrated | ECE(q_inc) ≤ 0.05 on confirmatory streams (reported with its interval, not in the Holm family) | — | Report ECE; state the confidence is a ranking score only |

Ablation family (Holm, **m = 5**): A1 (BHBr rises ≥ 2.5 points), A2 (best band variant better than the worst by ≥ δ/2 on cost), A3 (victims blocked rise on SP), A5 (modelled-analyst minutes rise ≥ 1 per incident), A6 (E3 leakage rises ≥ 5 points). Each result, favourable or not, is reported.

**Learned-policy comparison** (B5): reported descriptively against B4 on BG, B30, MIX with paired intervals; not in the families; a result in B5's favour is stated plainly.

**What failure looks like, in advance:**
1. *Detector-bound failure.* On protocol A the per-flow false-positive rate (0.16–0.29 before Paper 1's improvements) is so high that no setting reaches BHBr ≤ 2.5% with containment ≥ 95%. Finding: prevention quality is bounded by detector reliability; the paper shows the frontier and recommends rate-limit-only automation.
2. *Validation kills coverage.* If, because only a third of attack flows are validated, ours contains much less than B2 (H2 fails), the finding is the validated-share table plus the claim that **automatic blocking can be offered only for validated TCP evidence and everything else is limited and escalated**, not that the gate was wrong.
3. *Recommender no better than the static order* → heuristic only.
4. *Everything works on generated streams* → still no claim about real networks (§12).
5. *Rule policy loses to the bandit* → reported; rule policy kept for the reasons in §1.
Negative results get the same prominence as positive ones (rule from `docs/PLAN.md`).

---

## 9. Safety argument and threat model (answers Q5)

**Assets.** Availability of benign hosts and of the operator's own network; analyst attention; integrity of the policy, allow-lists and audit trail.
**Attacker capabilities (Kerckhoffs: the attacker knows the rules, not the deployed thresholds).** (T1) real attacker with valid connections; (T2) **off-path spoofer** that can forge source addresses of packets reaching the sensor but cannot complete a TCP handshake as the victim; (T3) **evader** who changes packet fields (TTL, sizes), slows down, adds chaff, waits out TTLs, rotates sources; (T4) alert flooder aiming at analyst fatigue; (T5) insider or compromised host on the allow-list. **Out of scope:** on-path attackers (they can complete handshakes; SPV measures what the budget still guarantees), compromise of the PHP/Angular layer or the Python process, and adversarial examples against the model beyond the TTL stress (Paper 1).

| Threat | Mechanism | Defence | How it is tested |
|---|---|---|---|
| Spoof-induced self-DoS (T2): forged attack flows with the victim's source address cause the victim to be blocked | the attacker uses our block as a weapon | (1) **validation gate**: level 3 needs completed-handshake evidence, so unvalidated forged flows reach at most rate-limit plus a suggestion; (2) allow-list and never-block lists; (3) **block budget** (10 concurrent, 4 new per 10 min, 2 per /24 per 10 min) that turns further blocks into suggestions; (4) TTL cap 30 min on the automatic path; (5) analyst undo with hold; (6) ingress filtering (BCP 38, RFC 2827) is the proper network-level answer and is recommended, not assumed | SP, SPV, A3, A4 |
| Residual harm bound | an on-path attacker or UDP/ICMP victims | by construction **at most 10 benign hosts are blocked simultaneously by the automatic path, and at most 24 new automatic blocks start per hour**, each at most 30 min, independent of attacker effort; worst-case benign host-time per hour ≤ 10 × 60 = 600 host-minutes. These numbers are tested as invariants, not estimated | I3 invariants on every stream |
| Detector evasion by TTL (T3a) | attacker sets `sttl` to a benign-like value so the detector scores low | measured, not solved: E1 compares the full model with the model without the TTL family (Paper 1 S2); the compact set is reported as a robustness trade-off; the system cannot contain what the detector does not flag | E1 |
| Block-TTL evasion (T3b) | wait for expiry and resume | repeat memory (TTL doubles per earlier block within 24 h) and **probation** (halved evidence required for 1 h after expiry) | E3, A6 |
| Low and slow, dilution (T3c) | stay below short-window counts, or mix attack flows with benign chaff to keep the ratio low | long-window rules (L2b, L3b); the ratio rule has a known cost: an attacker can stay below level 3 by keeping its attack share under 60% (or attack count ≤ 2 per window), which bounds its *effective rate* near `max(2, 1.5 × its benign chatter)` flows per minute; level 2 uses a 30% ratio so dilution must go below 30% to avoid rate-limit | E2 |
| Source rotation (T3d) | new address each burst | per-source rules cannot catch it by design; /24 correlation triggers a **suggestion** (never automatic) to block the subnet; time to suggestion measured | E4 |
| Alert flooding (T4) | many fake incidents | incident grouping, per-source and per-hour suggestion caps, priority ordering | workload metrics |
| Compromised allow-listed host (T5) | allow-list abuse | allow-listed hosts still raise priority incidents and suggestions; every entry carries owner, reason and expiry; changes are audited | invariant I1 |
| Operator error | blocking the owner's own network or gateway | built-in never-block, dry-run default, lab-only enforce limited to documentation ranges inside a container namespace, kernel-side timeouts | lab validation |
| Tampering and abuse of the API | forged approvals | PHP session auth, roles, audit log, no shell construction, address parsing | PHPUnit, executor tests |

**Invariants asserted on every simulated stream (the safety contract):**
I1 no action above level 1 on a protected source; I2 every automatic level 2 or 3 action has an expiry within its cap; I3 concurrent automatic blocks ≤ `max_active_blocks`, new blocks per 10 min ≤ `max_new_blocks_10min`, per /24 ≤ `max_blocks_per_prefix24_10min`; I4 every automatic level 3 action is supported by `valid_strong` evidence at its decision time; I5 no level ≥ 4 action without a logged analyst approval; I6 enforce refuses targets outside `lab_prefixes`; I7 every action has a reason code list, input features, policy version and a working undo; I8 identical inputs give identical decisions, in both languages and in all modes.

**Honesty clause.** The safety argument is for the stated attacker. It is a simulation-and-invariant argument, not a proof about a real network. The paper says that the validation gate also limits the legitimate containment of non-TCP attacks, because that is the price of the spoof defence.

---

## 10. Novelty claim, related work and reference areas (answers Q6)

**What is not new (stated in the paper).** Automated intrusion response and response ladders; rate limiting and virus throttling; ban-after-N-failures tools (fail2ban); sequential-hypothesis scan blocking (threshold random walk); cost-sensitive thresholds; SOAR playbooks; RL for cyber defence.
**What we claim, and only this.** To our knowledge, and subject to the literature check below: (i) a response policy designed around the *outputs of a calibrated, abstaining, type-aware detector* (probability, review band, type) rather than a bare alert, with explicit evidence rules whose parameters are chosen by a pre-stated procedure; (ii) an *explicit self-denial-of-service defence* (source validation, budget breaker, repeat memory) with a worst-case bound and measured ablations; (iii) a *recommender whose confidence and expected cost are calibrated and measured without analysts*, with the limitation that the rubric and analyst model are ours; (iv) a *pre-registered, paired, reproducible evaluation* for these metrics over replayed UNSW-NB15 detector outputs; (v) an open, dual-language, parity-tested implementation with a dry-run default and lab-only enforcement. We do **not** claim to beat production IPS or SOAR products, to be optimal under any cost model, to have measured real attacks, or that the numbers transfer to another network.
**Related-work table (Table 1, 8–10 rows).** Columns: response automated; reversible and time-limited; uncertainty or cost aware; spoofing analysed; recommender; evaluation (data, seeds, statistics); open code. Rows: Snort/Suricata-style IPS with thresholds; fail2ban; Jung et al. TRW and Schechter et al. credit-based rate limiting; Williamson virus throttle; Lee et al. 2002 cost-sensitive response; Toth & Kruegel 2002 and the Stakhanova/Foo response-system lines; RL cyber-defence environments (Hammar & Stadler; CybORG); SOAR/SOC studies (Alahmadi et al.; Vielberth et al.); our system.

**Reference areas** (≈ 33 verified after dropping; every item below is **UNVERIFIED, from memory**; execution assistant adds each to `scripts/verify_refs.py`, fetches the record from Crossref or arXiv, and drops anything that does not resolve; standards and technical documents (RFCs, NIST, nftables manual) are cited as documents and flagged as such, with a retrieval date).

| # | Area | Share | Candidate anchors (verify) |
|---|---|---|---|
| 1 | IDS/IPS foundations | 3 | Denning 1987; Roesch 1999 (Snort); Paxson 1999 (Bro); Scarfone & Mell, NIST SP 800-94 |
| 2 | Automated intrusion response | 4 | Stakhanova et al. 2007 (taxonomy of response systems); Lee et al. 2002 (cost-sensitive modelling for detection and response); Toth & Kruegel 2002 (impact of automated response); Foo et al. 2005 (ADEPTS) |
| 3 | Cost-sensitive decisions and IDS evaluation | 3 | Elkan 2001; Gaffney & Ulvila 2001 (decision-theoretic IDS evaluation); Axelsson (base-rate fallacy) |
| 4 | Scan and worm containment, rate limiting | 4 | Jung et al. 2004 (TRW); Schechter et al. 2004; Staniford et al. 2002; Williamson 2002 |
| 5 | DoS, spoofing, ingress filtering | 3 | Mirkovic & Reiher 2004; Eddy, RFC 4987; Ferguson & Senie, RFC 2827 (BCP 38) |
| 6 | Evasion and adversarial robustness | 3 | Ptacek & Newsham 1998; Handley et al. 2001; Biggio & Roli 2018 (or Apruzzese et al. 2023) |
| 7 | SOC practice, alert fatigue, SOAR | 3 | Alahmadi et al. 2022; Vielberth et al. 2020; Islam et al. 2019 |
| 8 | Learned response and RL for cyber defence | 3 | Hammar & Stadler 2020 / 2022; Standen et al. 2021 (CybORG); Nguyen & Reddi 2021 |
| 9 | Safe learning and bandits | 2 | García & Fernández 2015; Li et al. 2010 (contextual bandits) |
| 10 | Incident response guidance | 2 | Cichonski et al., NIST SP 800-61r2; Kaloroumakis & Smith 2021 (D3FEND) or MITRE ATT&CK |
| 11 | Recommender evaluation | 2 | Järvelin & Kekäläinen 2002; Herlocker et al. 2004 |
| 12 | Calibration and abstention (shared with Paper 1) | 3 | Guo et al. 2017; Geifman & El-Yaniv 2017; **Paper 1 itself** (cited as a report or preprint; owner decision §14) |
| 13 | Statistics and simulation | 3 | Demšar 2006; Holm 1979; Bouthillier et al. 2021; Law & Kelton (simulation, common random numbers); Royston & Parmar 2013 (restricted mean) |
| 14 | Dataset and evaluation practice | 2 | Moustafa & Slay 2015/2016; Engelen et al. 2021 |
| 15 | DevOps, MLOps, reproducibility | 3 | Sculley et al. 2015; Kreuzberger et al. 2023; Boettiger 2015; Rahman et al. 2019 (infrastructure as code); Merkel 2014 (Docker) |
Total about 46 candidates, drop about 12; target 33. Section 4 and the Discussion cite no more than their sections allow (Discussion: none). Recent items from 2025–2026 found by search are marked as such.

---

## 11. Paper outline mapped to the instructor's rules (answers Q7)

Word budgets are per section and checked by script. No bullet lists in the body. Numbers come from `results/paper2/` by script.

| § | Title | Words | Content | Rule met |
|---|---|---|---|---|
| — | Abstract | ~200 | problem, policy, three numbers (BHBr, leakage, workload ratio), one limitation | — |
| 1 | Introduction | 800–1000 | detection is not prevention; automatic blocking hurts benign hosts (Phase 1: 5.25 per stream, measured) and can be abused (spoofing); gap: no calibrated, abstention-aware, safety-bounded response with a measured recommender; motivation; contributions C1–C5 in prose; **Fig. 1 framework diagram** (detector output → evidence rules → ladder → executor in dry-run/simulate/enforce → recommender → analyst) | length, gap, contributions, diagram |
| 2 | Related Work | 1200–1800 | areas 1–9; **Table 1**; closing paragraph "how we differ" | Table 1, difference |
| 3 | Methodology | ~1700 | formal problem (§1 of this note), policy (§3), recommender (§4), threat model (§9), formulas with citations (Bayes cost threshold, nDCG, restricted mean, ECE, Holm, token bucket) | cited formulas, justified decisions |
| 4 | Dataset and Experiments | ~1100 | replayed pool and scenario generator; **sample-size justification (pool is the full test split; stream-count rule and pilot variance)**; seeds and statistics; **the four iterations**, each with purpose and how it differs; scenario table | sample size, four iterations |
| 5 | System Architecture, DevOps Pipeline and Reproducibility | ~700 | the prevention service: Python engine, PHP gateway (auth, roles, audit), Angular console; TypeScript parity and digest; Docker Compose and the **lab profile** (internal network, gateway container, nft timeouts); the CI workflows as they exist (hub: four files, not three); engine throughput and PHP round-trip latency measured by `p2_latency.py`; AWS EC2 and Ansible numbers once measured; reproducibility (manifests, hashes, `FROZEN.json`, CRN seeds). Written differently from Paper 1's section and cross-citing it. Placed after §4 and before Results as in Paper 1 | DevOps heading and placement |
| 6 | Results and Model Evaluation | ~1900 | Table 3: policies × scenarios (BHBr, leakage, TTC, workload); Table 4: frontier points; Table 5: spoof and evasion; Table 6: ablations; **top-10 table** = the ten most frequent triggering reason/feature combinations and the evidence cells (rule: the instructor's "top 10 features" item adapted to this paper; the top 10 detector features are Paper 1's, referenced); recommender table and reliability figure; modelled analyst; lab validation table; why the selected policy wins or does not; justification of each baseline | tables corrected, top-10, why best, model justification |
| 7 | Discussion | ~900 | prose only, **no citations, no subheadings, no bullets**; what bounded the results (detector reliability, validated share), the safety-speed trade-off, what to deploy first (rate-limit only), practical implications | discussion rules |
| 8 | Limitations and Future Work | ~400 | synthetic addresses and times, i.i.d. flows, rubric and analyst are ours, one dataset, validated share of attacks, on-path attacker, no real traffic results (live mode dry-run only), lab validation is synthetic; future: real captures, human analyst study, learned policy with real feedback | separate heading |
| 9 | Conclusion | ~300 | expanded contributions and ending | conclusion |
| — | References | 30–35 | verified | references |
Total ≈ 9,000 words.

**Target venue and template (answers Q8, decision D5).** Same as Paper 1: **IEEE Access, `ieeeaccess` LaTeX template** (UNVERIFIED: scope, charges and template to confirm with the instructor); Computers & Security (Elsevier `elsarticle`) as the second choice, which suits a prevention paper well; Frontiers in Computer Science fallback. One template means one build pipeline (`scripts/build_papers.py`) serves both papers. Two papers at one venue are acceptable provided Paper 2 does not repeat Paper 1's results (it cites them) and the DevOps sections are worded separately.

**Pre-empting weakness.** (1) "Simulation, not reality": stated first in Limitations; the generator and pool are open; claims scoped to replayed flows. (2) "Your rubric is circular": pre-registered, derived from public guidance, optional external grading of 30 incidents (§14), and the headline claims rest on safety and containment metrics that need no rubric. (3) "Rule policy is trivial": it is meant to be; the contribution is the safety design and the evaluation, and the learned comparator is reported. (4) "Tuned on the test set": development on VAL predictions, `FROZEN.json`, confirmatory seeds disjoint.

---

## 12. Experiment sizes and timing (assumptions, to be replaced by the step P2-4 timing probe)

Streams are 3 600 s with ~14,000 benign events (40 hosts × 0.1/s) plus attack episodes; the engine step is an O(window) operation, estimated 30–60 µs in Python. One stream-run ≈ 0.5–1 s. Confirmatory: 200 streams × about 12 scenario cells × about 12 policies/ablations × 2 protocols ≈ 58,000 stream-runs ≈ 8–16 CPU-hours single core, about 1–2 h on 8 workers; resumable per (protocol, model seed). Development: ≈ 60 configurations × 30 streams × 5 scenarios ≈ 9,000 runs ≈ 1–2 h. Recommender and analyst simulation are negligible. Everything is CPU only; no Colab needed.

---

## 13. What must be exported for the website (answers Q9)

Produced by extending `scripts/make_site_data.py` to read only `results/paper2/tables/*.csv` and the engine config (never typed). Added to `frontend/public/data/results.json` under a `prevention` key (optional; the Results page shows an empty state if missing):

| Key | Shape | Used by |
|---|---|---|
| `prevention.headline` | `{phase1_benign_blocked, phase1_ci, ours_benign_blocked, ours_ci, leakage, containment_rate, workload_ratio, protocol}` | Overview and Results KPI strip; Phase 1 value read from `results/monitor/summary.csv` so the "5.25 → X" comparison is sourced |
| `prevention.table` | `[{policy, scenario, bhbr, bhbr_lo, bhbr_hi, leakage, lo, hi, ttc, cost10, incidents, flagged}]` | Results table with whisker bars |
| `prevention.frontier` | `{points: [{policy, param, bhbr, leakage}]}` ≥ 20 points per policy | frontier chart (new `LineChart` series) |
| `prevention.spoof` | `[{policy, victims, rate, victims_blocked, blocked_share}]` | Results and Prevention "safety" panel |
| `prevention.evasion` | `[{scenario, policy, containment, leakage}]` | Results |
| `prevention.ablation` | `[{id, label, metric, with, without, lo, hi, p_holm}]` | Results |
| `prevention.recommender` | `{ndcg3:[{ranker, mean, lo, hi}], harmful_top1, ece, points:[{confidence, rate, n}], analyst_minutes}` | Results (reliability curve) and the suggestion confidence tooltip |
| `prevention.lab` | `[{check, pass, detail}]` | Method / Results (mechanism validation) |
| `prevention.policy` | `{version, hash, parameters, frozen_at}` | Prevention page "Policy" panel (what is running, hash of the config) |

Prevention-page data beyond results: `frontend/public/data/prevention_replay.json` holds six canned streams (B30, SS, NZ, SP, E3, E4) of at most 3,000 events each (time-compressed for display), each with the truth episodes and the Python decision digest. In the hosted build the page runs the **TypeScript engine** on these streams (speed control, dry-run and simulate only), so Pages demonstrates the same decisions the paper reports; with the local app the page talks to `/prevention/*` through PHP. `PreventionApi.connected` flips to true when the real class is provided; the "Enforce" control stays disabled with its reason unless capabilities report the lab profile. Statuses map to the page's labels: `would_apply`/`applied_simulated` → Simulated, `active` → Active, `expired`, `undone`.
API (Python, forwarded by PHP, JSON): `POST /prevention/event`, `GET /prevention/state`, `GET /prevention/incidents`, `POST /prevention/approve`, `POST /prevention/undo`, `POST /prevention/dismiss`, `POST /prevention/mode`, `GET /prevention/capabilities`, `GET /prevention/audit`.

---

## 14. Decisions taken, and the only items that are the owner's

**Decided here (with reasons above):** D1 rule policy primary, learned policy exploratory only (§1). D2 detector inputs are Paper 1's calibrated probability, frozen band and type, via a stored-predictions contract (§5.1). D3 ladder with automatic levels 0–3 and analyst-only 4–5 (§1, §3). D4 modes and lab-only, container-namespace, timeout-enforced enforcement; live capture is dry-run only (§3.5). D5 same venue and template as Paper 1 (§11). D6 level 3 requires validated evidence; unvalidated evidence is capped at rate-limit plus suggestion (§0 item 4, §3.3). D7 evaluation on scenario simulation with CRN, 200 streams per cell, t-interval over model seeds, two Holm families (§5). D8 four iterations plus a frozen confirmatory run (§7). D9 production default `max_auto_level = 2`, lab and evaluation default 3; final choice follows H1/H4 (§8).

**For the owner (only these):**
1. **[OWNER] Venue and template**, shared with Paper 1: confirm with Sir whether IEEE Access (`ieeeaccess`) is acceptable. Nothing here blocks on it.
2. **[OWNER] How Paper 2 cites Paper 1** (preprint or report with a date, or "in preparation"): affects the reference list only.
3. **[OWNER, optional] External grading:** ask two or three classmates or the instructor to grade a blinded sample of 30 incidents with the rubric, to check the rubric against people. Costs about an hour per grader. Without it the paper states the rubric is the authors'.
4. **[OWNER] Lab scope:** confirm that the Docker lab profile (internal network, NET_ADMIN in the gateway container only) is acceptable on the laptop and on the EC2 host. Default decision if the owner does not answer: lab profile runs only locally, never on EC2.

---

## 15. Build plan for execution assistant sessions (answers Q10)

Gates marked ▲ are applied by the hub using the pre-stated rule; escalate to design assistant only if a rule is ambiguous. **Sessions that touch disjoint files may run in parallel:** P2-1+P2-2 (engine), P2-3 (simulation), P2-6 (recommender) and P2-7 (lab) are independent until P2-8.

**What can start now with the current light model, and what must wait.**
*Can start now (no dependency on Paper 1's final model):* P2-0, P2-1, P2-2, P2-3, P2-4 (pilot on the light model, labelled non-confirmatory), P2-6, P2-7, P2-8 (wiring against the mock and canned streams), and the engine and recommender parts of P2-12 (latency, DevOps numbers). The light model is binary with no calibration and no band; for pilots use the UI's constant band 0.3/0.7 and score the **official test CSV** with the exported light model *only to check generator realism and size seeds*. Pilot numbers never appear in the paper, and **no parameter chosen on the pilot is carried into development** (development re-selects on Paper 1's VAL predictions).
*Must wait:* development selection and Iterations 1–4 in reportable form (need Paper 1's predictions: Iteration 1 needs its step 3 outputs (`p_attack_cal`, τ_R95); Iteration 2 needs steps 4–5 (calibrators, band, types); Iteration 3 needs step 5 (S0/S2 stress arrays); Iteration 4 needs types from step 5), `FROZEN.json`, all confirmatory runs (need Paper 1 step 6, FROZEN and the TEST predictions), every table, the website export numbers and the paper text.

0. **Pre-statement (≈ 2 h).** Copy §§1, 3–9 of this note verbatim into `docs/design_paper2.md`; write `results/paper2/README.md` (layout, seed policy); record decisions in `docs/context/02_DECISIONS.md`; ask the hub to add the §5.1 export to Paper 1's step 6. **Done when** the owner has committed the file and tagged it before any experiment.
1. **Engine, Python (≈ 6 h).** `ml-service/prevention/{__init__,engine,config,validate,recommender,executors}.py`; `ml-service/model/prevention_policy.json` plus `prevention_policy.schema.json`; `ml-service/tests/` or `tests/test_prevention_engine.py`. `Monitor` and `policy.json` stay untouched (baseline B1). Executors: `NullExecutor` (dry-run), `SimExecutor` (in-memory network), `LabNftExecutor` stub with its refusals (real calls in P2-7). **Done when** unit tests cover every rule, gate, cap, breaker, repeat TTL, probation, hold, undo and the clock error; **randomised property tests** (seeded, 1,000 random streams) assert invariants I1–I5 and I8; decision logs are byte-identical across the three executors.
2. **Shared cases and TypeScript engine (≈ 4 h).** `ml-service/model/prevention_cases.json` (≥ 80 cases, generated by Python, reviewed, checked in, each with expected decision records) and `prevention_parity.json` (SHA-256 digest of the canonical decision log of three 5,000-event streams); `frontend/src/app/core/prevention-engine.ts` plus `prevention-engine.spec.ts` reading copies in `frontend/public/model/`. **Done when** the TypeScript tests replay every case and reproduce the digests exactly; CI (ml-ci and frontend-ci) runs both.
3. **Scenario generator, simulator, baselines, metrics (≈ 8 h).** `src/ids/p2/{pool,scenarios,sim,baselines,metrics,stats_p2}.py` (the research library lives in `src/ids`; scripts add `ml-service` to `sys.path`, as `eval_monitor.py` does). **Done when** (a) a seed reproduces a byte-identical stream; (b) every policy sees identical streams (CRN test); (c) the legacy scenario LEG with B1 **reproduces `results/monitor/summary.csv`** (5.25 benign sources blocked, 0.20 for B1b) within the stored rounding; (d) hand-computed tiny streams give the expected TTC, AFC, BHB and workload; (e) ground-truth tables of every stream are consistent (episodes, victims); (f) unit tests for token bucket and censoring.
4. **Pilot and timing probe (≈ 2 h, then run in background).** `scripts/p2_pilot.py` runs all scenarios × B0–B4 on the light-model pool, 5 seeds; `results/paper2/pilot/` marked non-confirmatory; produces the timing probe (replaces §12), the per-flow false-positive structure, and the SD for the sample-size rule. ▲ Hub reads it: if the generator produces unrealistic streams, return to design assistant with the specific table.
5. **Pool loader and development runs (waits for Paper 1 steps 3–5; ≈ 6 h plus run time).** `src/ids/p2/pool.py` implementing the §5.1 contract (fails loudly on a missing field); `scripts/p2_dev.py --iteration {1,2,3,4}`; outputs per §7 in `results/paper2/dev/`. ▲ Hub applies each iteration's freeze rule; the last writes `results/paper2/FROZEN.json` (policy JSON, hash, evidence table, rubric hash, seeds). Owner commits it.
6. **Recommender and modelled analyst (≈ 5 h; can run in parallel with 1–3).** `ml-service/prevention/recommender.py`, `ml-service/model/recommender_rubric.json` (the §4 table, committed before runs), the TypeScript port `frontend/src/app/core/recommender.ts`, `recommender_cases.json` (≥ 30 cases) for parity; `src/ids/p2/recommend_eval.py` (nDCG, harmful-top-1, regret, ECE, rankers, analyst model). **Done when** parity cases pass in both languages and metrics reproduce hand-computed examples.
7. **Lab enforcement (≈ 5 h; parallel).** `compose.lab.yaml` (profile `lab`: `lab-attacker`, `lab-gateway` with `cap_add: NET_ADMIN`, `lab-victim`; network `internal: true`), `LabNftExecutor` with the §3.5 limits, `scripts/lab_validate.py` writing `results/paper2/lab_validation.csv`. **Done when** these checks pass and are recorded: a block appears and blocks traffic from `lab-attacker`; it expires by the kernel timeout with the engine stopped; undo removes it; an address outside `lab_prefixes` is refused; enforce is refused when the source is live capture or the env flag is absent; the host's firewall tables are unchanged before and after (compared by listing). Docker-dependent tests marked `integration`.
8. **API and UI wiring (≈ 8 h).** Python routes (`/prevention/*`), PHP gateway routes in `backend-php/` with role checks, audit log and PHPUnit tests (PHPStan at the project's level), Angular real `PreventionApi` replacing `MockPrevention` (`core/prevention.ts`), replay mode on the TypeScript engine for the hosted build, mode switch with the typed confirmation, capability-driven disabling of Enforce, suggestion rows showing reason, confidence and expected cost. **Done when** PHPUnit, vitest and the e2e workflow pass; the page shows identical decisions in replay mode and through the API on the same canned stream (digest equal); Enforce is disabled outside the lab profile.
9. **Confirmatory runs (≈ 2–4 h wall time, execution assistant runs and waits).** `scripts/p2_confirm.py --protocol {A,B} --model-seed N --chunk`; reads only `FROZEN.json`; resumable (atomic result files, skip-if-done, manifest with git commit, config hash and counts); archives after each chunk. Chunks: A seeds 0–4, A 5–9, B 0–4, B 5–9. **Done when** all (protocol, model seed) results exist, invariant violations are 0 or reported, and the manifest matches `FROZEN.json`.
10. **Tables, figures and statistics (≈ 5 h).** `scripts/p2_tables.py` (pairing, t-interval over model-seed means, bootstrap, Wilcoxon, Wilson, Holm for both families, practical-margin verdicts) writing `results/paper2/tables/*.csv`; figures: frontier, spoof, evasion timeline, reliability, workload; a hypotheses table `h_verdicts.csv` with the rule outcome per hypothesis. **Done when** every hypothesis has a mechanical verdict and every table number traces to a CSV.
11. **Latency and DevOps measurements (≈ 3 h, can follow step 8).** `scripts/p2_latency.py`: engine events per second (Python, TypeScript), p50/p99 latency through Angular-less PHP→Python round trip in Compose; EC2 and Ansible numbers only if those modules were run. **Done when** values land in `results/paper2/latency.csv` and nothing is typed by hand.
12. **Site export (≈ 3 h).** Extend `scripts/make_site_data.py` and write `frontend/public/data/prevention_replay.json` per §13; Results page sections; parity digest check in CI. **Done when** `results.json` has the keys, the pages render them, and removing a key leaves an empty state.
13. **Paper drafting prep.** Extend `scripts/verify_refs.py` with §10 candidates and run it; word-count script per section; the guideline checklist script from `04_PAPER_GUIDELINES.md`; drafting follows the owner's section-by-section instructions in a separate session.

---

## 16. Hand-over summary for the hub (also saved in the shared notes folder)

Policy = integer-only pure state machine with a seven-level ladder (automatic 0–3, analyst 4–5), evidence from counts, ratios and validated counts over two windows, Paper 1's band as strong/weak grades, TTL doubling for repeat offenders, probation, block-budget circuit breaker, protected lists. Modes dry-run (default), simulate, enforce (lab container namespace only, kernel timeouts, documentation prefixes only; live capture forced to dry-run). Learned policy is only an exploratory comparator. Evaluation: scenario simulation over Paper 1's stored predictions, 200 paired streams per cell, baselines B0–B3 (plus Phase 1 as shipped and its second-alert variant), 16-test primary Holm family and 5-test ablation family, four iterations plus a frozen run. Recommender: costed ranking, calibrated confidence, rubric/nDCG/regret/modelled analyst. Key corrections: Phase 1 numbers are optimistic (§0.2); the dataset has no IPs or times (§0.5); only 33% of attack flows are source-validated (§0.4), which caps automatic blocking; the repo has four workflows (§0.6).

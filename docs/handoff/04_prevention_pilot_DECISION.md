# Paper 2: decisions after the non-confirmatory pilot (research lead, 2026-12-21)

- Inputs read: `docs/design_paper2.md` (tag `paper2-design-v1`), `docs/handoff/04_prevention_design_DECISION.md`, `docs/handoff/04_prevention_build_NOTES.md`, `docs/handoff/04_prevention_timing_NOTES.md`, `results/paper2/pilot/*`, `ml-service/prevention/engine.py`, `ml-service/model/prevention_policy.json`, `ml-service/model/recommender_rubric.json`, `src/ids/p2/{scenarios,sim,metrics}.py`.
- Status: **decisions, made under the owner's delegation. Nothing was run except read-only checks of the pilot files. No code or results were changed and nothing was committed.**
- Every change below happens **before any development or confirmatory run**. The hub appends the "Deviation" blocks in section 10, word for word, to the deviations log of `docs/design_paper2.md`, commits, and tags `paper2-design-v1.1` before step P2-5 starts.
- Honesty rule kept: the pilot (light model, one fitted model, placeholder evidence table) showed *that* something fails and *why*. No threshold, rate or grade below was chosen to make a pilot number look better. Where a new number had to be set, the reason is given and it does not come from a pilot outcome. Pilot numbers never appear in the paper.

## 0. What I checked in the pilot files (and one correction to the build notes)

Checked against `summary.csv` and `runs.csv` (means over 5 × 5 streams, policy B4 unless stated):

| Claim in the build notes | File value | Verdict |
|---|---|---|
| BHBr BG 0.019, NZ 0.022; B2 1.00; B3 0.48 / 0.61 | 0.019 / 0.022; 1.00; 0.483 / 0.605 | confirmed |
| Spoof victims blocked: V1 1.00, V5R10 3.8, V20R10 3.3; B2 blocks all | 1.00 (both R), 3.84, 3.28; also **V5R2 1.28, V20R2 1.32** | confirmed. The slow spoof rate (R = 2) also gets victims blocked |
| Benign flows limited 25% (BG), 31% (NZ); 38 of 40 hosts rate-limited | 0.251 / 0.309; 38.0 in every BG-based cell | confirmed. 38 is *every* non-protected host, in every stream |
| SS45 / SS90 containment 1.00, leakage 0.36 | 1.00, 0.363 / 0.362 | confirmed |
| E3 leakage B4 0.41, B1 0.55 | 0.414 / 0.548 | confirmed |
| Incidents = 40 per BG stream | 40.00 | confirmed |
| Recommender: nDCG@3 0.845 / 0.851 / 0.858; harmful top-1 3.7% | same | confirmed |
| "our EC ranking puts `dismiss` first … harmful on real attacks" | **wrong.** All 68 harmful top-1 picks are `extend_block` / `block_source` ranked first: 38 on benign incidents and 30 on spoof-victim incidents. No real attack had `dismiss` first. The placeholder table gives benign incidents q = 0.90 (median), because its features are long-window counts that every benign host builds up over an hour. With q above 0.83, EC puts `extend_block` (c_A = 1) ahead of `investigate` | corrected (used in item 6) |

Not in the notes but visible in the files:
- `suggestions` = 20.0 in every BG-based cell. **The hourly suggestion cap (20) runs out in every stream**, because 40 benign incidents compete for it (item 8, row S).
- The service and state fields of the Normal rows show strong false-positive structure, even with the light model (official TEST rows, p ≥ 0.3). By service: `-` 31%, `ftp` 49%, `http` 19%; `dns`, `smtp`, `ssh`, `ftp-data` about 0%. By proto and state: `udp INT` 75%, `tcp FIN` 29%, `udp CON` 0%. Item 2 uses this as evidence of structure only. No parameter is taken from these numbers.

---

## 1. Spoof safety: the validation gate becomes a rule on the validated sub-stream (Deviation D1)

**Diagnosis.** The v1 gate tests the *counts* on all flows (supplied by the forged flood) and the *validated count* separately (supplied by the victim's own genuine false positives). Evidence from two different senders is mixed under one source address. Any rule that combines all-flow counts with an absolute validated count can be satisfied this way. Raising `valid_min` only changes how long the attacker has to wait. A "validated share" condition on all-flow counts (`100·valid_strong_L ≥ x·strong_L`) is not enough either: its denominator stays under the attacker's control, so it can still be pushed around (a flood of non-strong forged flows changes other all-flow terms).

**Threat model, stated precisely (T2, the off-path spoofer).** The attacker:
- **can** send any number of packets or flows with the victim's source address, with any protocol, port, payload, size, TTL, timing and destination. Forged flows may score as strong attacks and may target critical assets;
- **cannot** observe traffic between the victim and the servers, so it **cannot complete a TCP three-way handshake as the victim**. To do so it would have to acknowledge the server's initial sequence number, which it never sees and which is unpredictable (RFC 6528; verify). Every forged flow therefore has `validated = false`;
- **cannot** make the victim itself send traffic. "Inducing" the victim's genuine validated flows (a confused deputy) is out of scope and stated as such.

**Assumptions the guarantee rests on, stated in the paper:**
- (A1) the sensor sets `validated = 1` only when it sees the third handshake packet acknowledging the server's ISN (UNSW-NB15's `tcprtt > 0` is the dataset proxy; the live agent currently sends `false`, which is safe);
- (A2) the victim's address is not shared with the attacker (no NAT or CGNAT sharing). A shared address is a known limitation;
- (A3) on-path attackers are out of scope (SPV still measures what the budget bounds).

**Corrected rule.** Every level-3 condition, and everything that feeds a level-3 decision, is computed **only from the validated sub-stream** of the source: the flows with `validated = 1`.

Short window: `N_v` = validated flows, `Sv` = validated strong flows. Long window: `N_vL`, `Sv_L`. These replace the old all-flow L3 counts.
- **L3a (burst, short window):** `Sv ≥ k_eff` and `N_v ≥ L3a.flows_min` and `100·Sv ≥ L3a.ratio_pct · N_v` → level 3 (`L3_BURST`).
- **L3b (slow, long window):** `Sv_L ≥ L3b.strong_min` and `100·Sv_L ≥ L3b.ratio_pct · N_vL` → level 3 (`L3_SLOW`).
- **Criticality:** `crit_max` = highest `crit[dst]` among **validated** strong flows in the short window (forged flows to a critical server cannot lower the bar). `k_eff = max(strong_floor, strong_min − (crit_max − 1))`. In probation, `k_eff = max(strong_floor, ceil(k_eff/2))` (unchanged). Probation and repeat offences come only from earlier L3 blocks, so they inherit the property.
- **Gate failure (replaces `GATE_UNVALIDATED` logic):** if the *all-flow* versions of L3a or L3b hold (old count formulas over all flows) but the validated versions do not → level 2 with reason `GATE_UNVALIDATED` and a **`verify_source`** suggestion (see D2), never a `block_source` suggestion.

**Parameter values (exact).**
| Parameter | v1 | v1.1 |
|---|---|---|
| L3a `strong_min` ★ | 3 (grid 2–5), all flows | 3 (grid 2–5), **validated strong** |
| L3a `strong_floor` | 2 | 2 |
| L3a `flows_min` | 4 all flows | 4 **validated flows** |
| L3a `ratio_pct` ★ | 60 (grid 40–70), strong / all | 60 (grid 40, 50, 60, 70), **validated strong / validated** |
| L3a `valid_min` ★ | 2 (grid 1, 2) | **removed** (implied by `Sv ≥ k_eff ≥ 2`); removed from the search |
| L3b `strong_min` | 8 all flows | **4 validated strong** (the v1 `valid_min` value, so the validated bar is unchanged) |
| L3b `valid_min` | 4 | **removed** |
| L3b `ratio_pct` | 50, strong / all | 50, **validated strong / validated** |

These numbers are the v1 numbers carried over to the validated sub-stream, not new choices. The only numeric change is that L3b's all-flow `strong_min = 8` is gone, because all-flow counts must not enter L3.

**Why this is sound (the argument the paper states).** Let `V(s, t)` be the validated sub-stream of source s up to time t. The L3 predicate, `k_eff`, probation and offence history are functions of `V(s, t)` and of earlier L3 actions only. The global block budget depends only on L3 actions. By induction over events, **adding any set of unvalidated flows to any source leaves the set of L3 actions (source, start, expiry) unchanged** (non-interference). So an off-path spoofer under A1 to A3 cannot cause, advance or lengthen a block of any address. A victim is blocked in a spoof stream exactly when it would be blocked without the spoof, that is, by its own genuine traffic, which is already counted in BHB. What the spoofer *can* still do is drive the victim to **level 2 (rate-limit) and an incident**, as the v1 design already accepted. That residual is measured (victims rate-limited and victims' flow loss on SP) and stated, together with the recommendation of ingress filtering (BCP 38).

**Why a benign host stays far away.** Its validated flows are about 4% strong at the pilot band, against a 50 to 60% ratio requirement. The 4 validated strong flows a benign host collects per hour no longer meet any rule on their own.

**Coverage cost (stated, not hidden).** L3 now needs validated evidence that is *itself* attack-dominated. Low-validation classes (Generic 3%, Analysis 9%, Backdoor 9%, DoS 26% validated in the pool) reach level 3 even less often than in v1. This is pre-stated failure mode 2 ("automatic blocking only for validated TCP evidence"). Iteration 1 reports the validated share per class and the containment by class.

**Consequences for the hypotheses and invariants.**
- New **invariant I9 (spoof non-interference):** for every SP stream, the L3 action set of B4 equals that of the same stream with the forged flows removed (a counterfactual run). It is checked on every SP stream and also as a seeded property test (1,000 random streams, random unvalidated injections). I4 is reworded to "every automatic L3 is supported by the validated sub-stream rule at its decision time".
- **H4 leaves the primary family**, because a test that holds by construction is not a hypothesis. The primary family becomes **m = 15**. In its place, the SP table reports: I9 pass/fail; raw victims blocked (from the victims' own traffic, comparable with BHBr); spoof-attributable victim blocks (always 0 by I9); victims rate-limited and victim flow loss; B2, B3 and B1 for comparison (descriptive, Wilson intervals).
- **A3 (validation gate off)** = L3a/L3b on all flows with no validated condition. It stays in the ablation family (pre-stated direction: victims blocked rise on SP).
- **New descriptive arm A3-v1** = the v1 gate (absolute validated count), run on the SP cells, so the paper shows the failure that motivated D1 on confirmatory data and openly says it was found in the pilot. It is not in any family.

## 2. Benign false positives are i.i.d. per flow: a generator flaw, fixed with data-grounded heterogeneity (Deviation D3)

**Verdict: it is a flaw, not just an assumption.** The pre-stated generator ("flows drawn i.i.d. from Normal rows", destinations uniform over 60 servers) makes every benign host statistically identical. The ratio rules then face the easiest possible case: no persistently noisy host other than the declared 10%. Uniform destinations make the fan-out rule L2b fire on nearly every host: an ordinary client never contacts 50 distinct servers an hour. The pilot shows the result: 40 incidents per 40 hosts and 38 of 38 non-protected hosts rate-limited. The design's own caveat ("benign hosts are a labelling, not a behavioural model") remains, but it should not hide a choice that removes the structure ratio rules are known to fail on.

**Grounding.** UNSW-NB15's partitions have no host identities, so no per-host propensity can be estimated from them. What the data does show is that **the detector's false positives are concentrated in identifiable traffic classes** (service × protocol × state; section 0: from about 0% for dns, smtp, ssh and udp CON to 31 to 75% for `-`, ftp and udp INT). A host's false-positive rate is then its traffic mix. The heterogeneity comes from the real conditional error structure of whichever detector supplies the predictions, not from an invented "noisiness" parameter.

**Generator v2 (BG and every cell built on it), exact:**
1. *Traffic classes.* `c = (proto, state, service)` over the Normal rows of the pool in use. Classes with fewer than 30 rows are merged into `(proto, other)`, then `(other)`. `π_c` = class share among Normal rows.
2. *Host profile.* Each benign host h draws `w_h ~ Dirichlet(α · π)` with **α = 1** (total concentration 1). Each of its flows draws a class `c ~ w_h`, then a row uniformly among Normal rows of class c. Because `E[w_h] = π`, **the expected per-flow false-positive rate equals the pool's (Paper 1's) per-flow rate exactly**. Only the spread over hosts changes. α = 1 is fixed by convention (the sparse, uniform-scale Dirichlet), not fitted, and is not tuned anywhere.
3. *Noisy and protected hosts.* Unchanged: 10% (25% in NZ) noisy, 0.2 flows/s, 40% of their flows from the hard-negative rows (p ≥ t_lo). The rest of their flows follow their profile. The two protected hosts stay noisy (invariant I1 needs that pressure).
4. *Destinations.* Each host has a working set of `k_h = 1 + Poisson(4)` servers (uniform without replacement over the 60). Each flow goes to the working set with probability 0.9 (uniform within it), otherwise uniform over all 60. This is a stated modelling assumption: UNSW-NB15 has nothing to ground it on.
5. *Rates.* Homogeneous (0.1 / 0.2 flows/s) as pre-stated. Host-rate heterogeneity is not added, since nothing in the data grounds it. Its effect on rate-limit collateral is reported analytically instead (item 3).
6. *Sensitivity cell* **BG-v1** = the exact v1 generator (i.i.d. rows, uniform destinations), kept as a reported cell in Iteration 1 and in the confirmatory run on protocol A. It is not a freeze criterion. Every stream reports realised dispersion: the share of benign false-positive flows from the top 10% of hosts, and the index of dispersion of hosts' flagged counts.

**Pool for the final run.** Predictions come only from Paper 1's *frozen* detector through the §5.1 export. Development streams use VAL predictions of Paper 1's development seeds; confirmatory streams use TEST predictions of seeds 0–9. Protocol A is primary and B the replication. Class shares `π`, the hard-negative rows and the band come from the same split and from `FROZEN.json`'s `t_lo`, `t_hi`. The light-model pool is never used beyond the pilot. The paper states that protocol A's VAL→TEST shift makes development optimistic. The Iteration 1 table therefore reports the development and confirmatory values of the freeze constraints side by side.

## 3. Rate-limit collateral: not acceptable as pre-stated; it becomes a constrained safety metric (Deviation D4)

**Verdict.** About 25 to 31% of all benign flows limited, and every non-protected host rate-limited every hour, is not "cheap". BHBr alone hides it. The level-2 rules are too eager *under the pilot's conditions*. Three causes: weak grades count towards L2 at a band where 26% of Normal rows are at least weak; i.i.d. hosts; uniform destinations feeding L2b. The pilot is not allowed to pick new L2 thresholds. So the fix gives the pre-stated search a **constraint and the knobs to meet it**, and the selection itself happens on Paper 1's development predictions.

**Changes (exact).**
- New safety metric **benign flow loss** `BFL = (benign flows dropped by L3 + benign flows refused by the token bucket) / benign flows`. It is reported per stream with **benign host-minutes under L2**, **benign hosts rate-limited** (count and share), and BHBr.
- **Iteration 1 freeze rule:** add the constraint **BFL ≤ 5% on BG and on NZ** to "BHBr ≤ 2.5% and containment ≥ 95% on B30". The fallback, when no configuration meets all three, is unchanged in form: lowest BHBr, then lowest BFL, with containment ≥ 90%, and the shortfall is reported.
- **★ grid extended** (still ≤ 60 configurations, coordinate search order: L3a `strong_min`, L3a `ratio_pct`, short window, L2a `score_min`, **L2a `ratio_pct` ∈ {30, 50}**, **L2b `dst_min` ∈ {5, 10}**). `valid_min` leaves the search (D1).
- **H1 safety gate** becomes "absolute BHBr(B4) ≤ 2.5% **and** BFL(B4) ≤ 5% on BG and NZ". It is part of H1's rule, so it adds no test.
- **Why 5%.** It is half of the attack-leakage margin (10 points): losing benign traffic should be tolerated less than letting attack traffic through. It is set from that ratio of margins, not from any pilot value.
- **Reporting.** The paper's safety table shows BHBr, BFL and hosts rate-limited side by side for every policy. The frontier figure plots leakage against BFL as well as against BHBr. It also includes the analytic token-bucket curve. A Poisson host at rate r under a "1 flow per 5 s" bucket passes a share `1/(1 + 5r)` of its flows while limited (renewal argument; verify by a unit test): 67% at r = 0.1 /s, 17% at r = 1 /s. Readers can then scale the collateral to their hosts' rates.
- **Pre-stated failure addition.** If no configuration meets BFL ≤ 5% with containment ≥ 90%, the paper says level 2 is not safe to automate at this detector's false-positive rate. The production recommendation becomes `max_auto_level = 1` (prioritise only), not 2.

## 4. Containment overstated by level 2 on slow traffic: effective containment (Deviation D5)

**Definition (exact).** For attack episode e with flows at times `f_1 ≤ … ≤ f_n` from source s, let `A_e` be the start times of level ≥ 2 actions on s with `f_1 ≤ a ≤ f_n`. For `a ∈ A_e` let `R_e(a) = {i : f_i > a}` and

`PAL_e(a) = |{i ∈ R_e(a) : flow i passed}| / |R_e(a)|` (post-action leakage; 0 if `R_e(a)` is empty).

- **Effective containment time** `TTC_eff(e) = min{ a − f_1 : a ∈ A_e, PAL_e(a) ≤ 0.10 }`. It is right-censored at `f_n − f_1` when the set is empty. **Contained** ⇔ not censored. The threshold 0.10 is the leakage margin δ, so "contained" means "what still passes after the action is within the practical margin".
- **AFC_eff** = flows before the containing action. The restricted mean of `TTC_eff` comes from Kaplan–Meier as pre-stated.
- **H2** uses effective containment. v1's "first level ≥ 2 action" stays as a descriptive **time to first action** (TTA2), and a separate **TTA3** gives the time to first block.
- Under this definition a bucket of 1 flow per 5 s contains a 3 flows/s burst (post-action pass share about 7%) but not a scan at 1 flow per 45 s (about 100%), which is the correct reading. B1 to B3 have only a block, so their values are unchanged.

## 5. Repeat memory versus wait-out attackers; ablations A6 and A7 (Deviation D6)

**Problem 1 (entanglement).** L3b keeps an hour of evidence, so a returning attacker is re-blocked at once even without repeat memory. B4 vs A6 then measures the marginal value of memory *given* the long window, which may be close to zero.

**Problem 2 (metric).** E3's adversary is capped at 6 cycles, and leakage is a *share*. TTL doubling's real benefit, which is fewer attack cycles per unit time, is invisible in a share with a fixed cycle count.

**Decisions.**
- E3 runs to a **fixed horizon of 7,200 s with no cycle cap** (burst, observe the block, wait `expiry + 10 s`, resume, until the horizon). The E3 metric is **relative leakage** `RL = leaked attack flows(policy) / leaked attack flows(B0)` on the same stream seed. B0 sends the adversary's unblocked schedule over the same horizon. The ratio is reported in percentage points so the H5 margin (−5 points) keeps its meaning. Absolute leaked flows per stream are also reported.
- **Ablation set on E3 (2 × 2 factorial):** B4; A6 (repeat memory and probation off); A7 (long window L2b and L3b off); **A6+A7** (both off). Exact contrasts:
  - **H5 (primary, unchanged in form):** `RL(B4) − RL(A6)`, near end ≤ −5 points. This is the deployed system's marginal value of memory. **Pre-stated expectation, recorded now: possibly null**, because L3b substitutes for memory.
  - **Isolated effect of memory (descriptive):** `RL(A7) − RL(A6+A7)`.
  - **Interaction (descriptive):** `[RL(A6) − RL(B4)] − [RL(A6+A7) − RL(A7)]`.
  - **A6 in the ablation family** stays B4 vs A6 on E3 (≥ 5 points). A7 on SS15, SS45, SS90 and E2A is descriptive.
  - A6a/A6b (doubling only, probation only) are **not run** (budget, item 7). The paper says memory and probation are tested jointly.

## 6. Recommender: the failure is in its inputs and in one unsafe suggestion, not in the rubric; the rubric is not changed (Deviation D2, D7)

**Diagnosis from the files (section 0).** Three causes, in order of weight:
1. **The input q is wrong (placeholder, saturating features).** The build put long-window absolute counts into the evidence table (build interpretation 9). Every benign host builds those up over an hour, so benign incidents get q = 0.90 (ECE 0.69). The fitted table would correct cell values but would still mix benign and attack incidents in the same saturated cells. **This is a ranking-input fault.**
2. **The spoof bug fed the recommender.** The 30 harmful picks on spoof victims exist because victims had real L3 blocks, which made `extend_block` applicable. D1 removes that path. Under v1, a gate-withheld block also created a `block_source` suggestion *against the victim*, so the spoofer could use the analyst as the weapon. D2 removes that.
3. **The static baseline is the rubric's own order.** R-static (investigate, evidence, block, isolate) is the playbook order the rubric encodes for attack incidents. On attacks it sits at the rubric's ceiling by construction. A cost-ranked list can beat it only where the playbook is wrong to investigate first, which is benign triage (dismiss and undo graded 2). This is not a defect to fix in the rubric. It says what the recommender can add, and the paper reports it that way.

**What changes before development (and what does not).**
- **The rubric grades and the cost table are NOT changed.** Changing the yardstick or the costs after seeing pilot rankings would be tuning on the pilot.
- **D2 (threat-model change, not outcome-driven).** New catalogue step **`verify_source`** ("check whether the source is spoofed: handshake completion, TTL consistency, ingress filtering upstream"). c_A 2, c_B 1, no approval; applicable when the gate withheld a block. The rubric adds only an **alias `verify_source → investigate`** (same grades as investigate in every row; no new grade is written). `block_source` stays only for withholds by the breaker or the autonomy cap, where the validated rule *passed*. Under D1, a block is never suggested on unvalidated evidence alone.
- **D7 evidence-table features (replaces build interpretation 9).** Incident-level, rate-invariant features, computed at the suggestion's decision time:
  - x1 = peak short-window score S during the incident, edges {0, 2, 4, 8, 16};
  - x2 = strong share of the incident's flows in permille, edges {0, 100, 300, 600};
  - x3 = validated flag, 1 if the incident's validated sub-stream has `Sv ≥ 1` and validated strong share ≥ 50%.
  - The table is 5 × 4 × 2, fitted only on development streams (isotonic in x1, PAVA as built).
- **D7 development incidents for fitting and the Iteration 4 freeze:** MIX, B30, SS45, BG, **plus SP_V5_R10 and E4**, so that the spoof-victim and rotating-subnet rubric rows are represented in development.
- **D7 reporting:** H6 stays exactly as pre-stated (pooled nDCG@3 ≥ +0.05 vs R-static and vs R-type, harmful top-1 ≤ 2%). In addition, every recommender table shows **benign-incident and attack-incident strata separately** and splits harmful top-1 into "block or isolate on benign" and "dismiss on attack". The stratified numbers are descriptive and carry no extra claim.

**What the paper claims if the recommender does not beat R-static (written now).** "On our rubric, the cost-ranked recommender did not rank better than a fixed playbook order (difference X, interval Y). We keep it as a documented heuristic and make no claim about its quality. The rubric is the authors' and encodes the playbook order, so this comparison favours the static order on attack incidents by construction. The parts that are measured independently of the rubric are reported on their own: q_inc calibration (Rec-cal), incident grouping (H7), and harmful-suggestion rates, which are safety properties a heuristic must still meet." If harmful top-1 exceeds 2%, the UI shows suggestions without ranking emphasis and with costs. The paper says that the ranking is not safe to follow blindly.

## 7. Compute budget: a matrix that fits the plan (Deviation D9)

Unit costs (contended pilot machine): B4-type run 1.0 s; five baselines together 0.45 s; generation 0.2 s; E3 streams count double (7,200 s).

**Protocol A (primary), 200 streams per cell (10 model × 20 scenario seeds):**
| Runs | Cells | Cell-equivalents |
|---|---|---|
| B4 + baselines B0, B1, B1b, B2, B3 | all 24 cells + BG-v1 (E3 double) | 26 |
| A1 ratio rules off | BG, NZ, B30, MIX | 4 |
| A2 band variants (weak ignored, weak = strong) | BG, NZ, B30, MIX | 8 |
| A3 gate off; A3-v1 old gate; I9 counterfactual | each on the 6 SP cells | 18 |
| A6; A6+A7 | E3 | 4 |
| A7 | SS15, SS45, SS90, E2A, E3 | 6 |
| A9 `max_auto_level = 2` | BG, NZ, B30, MIX, SP_V5_R10, SPV_V20_R10 | 6 |
| A4, A10 (demonstrations) | SPV_V20_R10, NZ; 20 streams each | ≈ 0 |
| A5 | modelled analyst, no engine rerun | 0 |

B4-type: 72 × 200 × 1.0 s ≈ 4.0 h. Baselines: 26 × 200 × 0.45 s ≈ 0.65 h. Generation ≈ 0.3 h. **Protocol A ≈ 5 CPU-h.**

**Protocol B (replication of H1, H2, H3, H6, H7 and the I9 check):** BG, NZ, B30, MIX, SP_V5_R10, with B4 and baselines, no ablations: 5 × 200 × 1.65 s ≈ **0.5 CPU-h**.
**B5 bandit** (descriptive, protocol A, BG, B30, MIX): ≈ 0.2 h.
**Contingency.** If the sample-size rule raises BG and NZ to 50 scenario seeds: +600 streams × (B4, A1, A2 ×2, A9, baselines) ≈ **+1 h**. Generator v2's class sampling adds a few percent.
**Total ≈ 6 to 7 CPU-h, at most 8 with the contingency**, inside the planned 8 to 16. With 6 workers that is about 1.5 h of wall time on a quiet machine.

**Dropped, with reasons:** A8 (criticality and type) leaves the confirmatory run, since Iteration 2's D4/D5 already measure it on development streams and its expected effect was "small". No ablations on protocol B (a replication of headline claims, not mechanisms). No A6a/A6b split.
**Must stay:** every cell feeding a primary hypothesis on protocol A (BG, NZ → H1; B30 → H2; MIX → H3, H7; E3 with A6 → H5; recommender incidents → H6); the ablation family A1, A2, A3, A5, A6; all SP and SPV cells (I9, the budget bound).
**Development:** ≤ 60 configurations × the Iteration 1 cells (now including BG-v1 as reported, not as a criterion) on development streams ≈ 3 CPU-h; Iterations 2 to 4 are smaller.
**Colab: none.** The workload is single-threaded pure-Python CPU work with no GPU part. A free Colab runtime (2 vCPUs, session limits) is slower than the 12-core laptop. Everything runs on the laptop, scheduled not to overlap Paper 1's heavy runs, or capped at 4 workers when it must overlap. The timing probe was measured under load 15 to 19 and is a ceiling.

## 8. Every other open item (accept / reject / change, one line each)

| # | Item (build notes) | Decision |
|---|---|---|
| 1 | Statuses mode-independent; `applied_simulated` and `active` live in the executors | **Accept**; required by I8 (byte-identical logs). Recorded as clarification C1 |
| 2 | Breaker only when a new L3 would start | **Accept** (matches step 9's "only if eff == 3" for a new block) |
| 3 | Expiries are global, logged in the step that processes them | **Accept** |
| 4 | L1/L2 renewals logged as `would_apply` of the same id; offence time = block's `expires_at` | **Accept** |
| 5 | Incident = flagged flows of one source with gaps ≤ 10 min; suggestion triggers | **Accept** |
| 6 | `block_source` exempt from the per-source cap | **Accept, narrowed:** only `block_source` (now only breaker or cap withholds, D2); `verify_source` is not exempt |
| 7 | Catalogue addition `block_source`, graded like `extend_block` | **Accept**, plus `verify_source` (alias investigate) under D2 |
| 8 | Integer confidence and costs (permille, thousandths); `crit` multipliers | **Accept** |
| 9 | Evidence table on long-window buckets; placeholder | **Reject**: replaced by D7's incident-level features; fitted at P2-5 only |
| 10 | Approve refused for any protected source or prefix | **Accept** (stricter than stated, safe) |
| 11 | Containment counts any level ≥ 2; B1 to B3 count only their block | **Change** to D5's effective containment; the B1 to B3 part is accepted |
| 12 | Pilot model seeds = 50% subsamples of one pool | **Accept for the pilot only**; never used to size seeds |
| F6 | Pilot pool optimistic (Protocol B, contains TEST rows) | **Accept**; only realism, timing and code checks are read from it |
| F7 | Sample-size projections | **Change:** re-estimate on development streams. Scenario seeds can shrink only within-model-seed variance. If between-model-seed variance alone makes the half-width exceed 1.25 points, raising seeds cannot fix it: the run keeps 20 seeds (50 on cells where the within part fails), and the achieved half-width is reported. Logged as a deviation at that time if seeds change |
| B | `breaker_trips` counts flagged decisions, not trips | **Change:** a trip = a breaker-withheld decision with no other withheld decision in the preceding 600,000 ms (rising edges); also report the distinct sources withheld (D8) |
| S | Hourly suggestion cap (20) runs out in every stream (not in the notes) | **Change (metric, D8):** report suggestions withheld by the cap and **attack incidents that got no suggestion**. Caps unchanged (the T4 defence is pre-stated); the generator v2 fix and a fitted q should relieve it. If attack incidents still go without a suggestion on development streams, that is reported as a cost of the fatigue guard, not tuned away |
| V | Victims under spoofing can still be rate-limited | **Accept as residual** (stated, D1). Measure victims rate-limited and victim BFL on SP |
| E1 | E1 uses a light-model proxy for Paper 1's S0/S2 arrays | **Accept for the pilot**; the final E1 uses only Paper 1's exported stress arrays |
| CI | ml-ci / frontend-ci not checked for the new tests; Dockerfile may not copy `prevention/` | **Change into a build step** (P2-4d below); must pass before P2-8 merges |
| TS | TypeScript engine speed unmeasured | **Accept**; measured in P2-11 (`p2_latency.py`) |
| R | No external grading of the rubric | **Unchanged**; owner item 3 (optional) stands; the paper states the rubric is the authors' |
| B5 | Bandit not built | **Accept**; built in P2-5 on development streams, with state buckets using D1's validated features |

## 9. Updated build plan for execution assistant sessions (P2-4b onwards)

Order and dependencies. ▲ = hub gate. Files in brackets are the main ones each step touches. Steps marked *parallel* touch disjoint files.

**Can start now (no Paper 1 dependency):**
1. **P2-4b Engine and recommender v1.1 (Python + TypeScript)** [`ml-service/prevention/engine.py`, `recommender.py`, `ml-service/model/prevention_policy.json` (+ schema, version `policy-v2.1`), `recommender_rubric.json` (alias only), `frontend/src/app/core/prevention-engine.ts`, `recommender.ts`, `scripts/p2_make_cases.py`, regenerated `prevention_cases.json`, `prevention_parity.json`, `recommender_cases.json` and their frontend copies, tests]. Covers D1 (validated sub-stream L3, crit over validated, `GATE_UNVALIDATED` → `verify_source`), D2, D7 (evidence-table features; table stays a marked placeholder). **Done when** unit tests cover the new rules; a **seeded property test** (1,000 random streams with random unvalidated injections into random sources) shows identical L3 action sets (I9); TypeScript reproduces every case and the three digests; I4 is reworded in code comments and tests.
2. **P2-4c Generator, simulator and metrics v2** (*parallel with 1*, [`src/ids/p2/{scenarios,sim,metrics,stats_p2}.py`, `tests/test_p2_sim.py`]). Covers D3 (classes, Dirichlet α = 1 profiles, working sets, BG-v1 cell, dispersion outputs), D4 (BFL, host-minutes under L2, hosts rate-limited), D5 (`TTC_eff`, PAL, TTA2, TTA3), D6 (E3 horizon without a cycle cap, RL against B0 on the same seed), D8 (breaker rising edges, cap-withheld suggestions, attack incidents without suggestion, victims rate-limited), I9 counterfactual runner for SP cells, A3, A3-v1, A6+A7 arm. **Done when** criteria (a) to (f) of P2-3 still pass (LEG + B1 still reproduces `results/monitor/summary.csv` exactly); BG-v1 reproduces the pilot's v1 stream digests byte for byte; hand-computed tiny streams give the expected `TTC_eff`, PAL, BFL and RL; the token-bucket pass share matches `1/(1+5r)` within simulation error in a unit test.
3. **P2-4d CI and Docker check** (*parallel*, [`.github/workflows/ml-ci*`, `frontend-ci*`, `ml-service/Dockerfile`]). ml-ci runs `tests/test_prevention_*` and `tests/test_p2_*`; frontend-ci runs the new specs; the image contains `prevention/` and `model/prevention_*.json`, `recommender_*.json`. **Done when** both workflows pass locally (or with `act`) and an image build lists the files.
4. **P2-4e Pilot v2, NON-CONFIRMATORY** (after 1 and 2; `scripts/p2_pilot.py`, `results/paper2/pilot_v2/`). The same light pool, 5 × 5 seeds, all cells, B0 to B4 and the new arms. It reads only: invariants I1 to I9 pass/fail; realised false-positive dispersion of generator v2 against BG-v1; timing. **No policy, rubric, cost or generator parameter may be changed after reading it, except to fix a bug**, which is a dated deviation that names the bug. ▲ Hub checks invariants and realism, then appends section 10 to `docs/design_paper2.md`, commits the design, engine, policy, rubric and cases, and **tags `paper2-design-v1.1`**.
5. **P2-7 Lab enforcement** (*parallel, anytime*; unchanged from the design note; the executor reads `policy-v2.1`).
6. **P2-8 API and UI wiring** (after 1 and 3; unchanged scope, plus the `verify_source` suggestion and the new metric fields in the replay export).
7. **P2-11 Latency**, engine parts only (Python and TypeScript events per second), after 1.

**Must wait for Paper 1's `FROZEN.json` and its §5.1 prediction export** (Paper 1 development is still running; the band, calibrators, τ_R95, type threshold and stress arrays are only fixed at its freeze):
8. **P2-5 Pool loader and development Iterations 1 → 2 → 3 → 4** (`src/ids/p2/pool.py` on the §5.1 contract; `scripts/p2_dev.py`). Iteration 1 uses the extended grid and the three-constraint freeze rule (D4). Iteration 2 as pre-stated. Iteration 3 measures D1, the A3/A3-v1 arms, the E3 factorial and SPV; its only allowed change is the breaker budget (one deviation). Iteration 4 fits the D7 evidence table on the D7 development cells and applies H6's freeze rule unchanged. The B5 bandit is trained here. The sample-size rule is re-estimated (F7). ▲ Hub applies each freeze rule in order and writes `results/paper2/FROZEN.json` (policy JSON and hash, evidence table, rubric hash, seeds, cells per D9). Owner commits.
9. **P2-9 Confirmatory runs**: the D9 matrix, chunks A 0–4, A 5–9, B 0–9.
10. **P2-10 Tables and statistics**: primary family **m = 15**, ablation family m = 5; the SP table per D1; strata per D7; frontier figures against both BHBr and BFL.
11. **P2-11 Latency** (rest), **P2-12 site export**, **P2-13 paper prep**, as in the design note.

## 10. Deviation text for the hub to append to `docs/design_paper2.md` (verbatim)

> **Deviation D1, 2026-12-21, before any development or confirmatory run**, because the pilot (non-confirmatory, light model) showed that an off-path spoofer gets spoofed victims blocked (1 of 1 victim in every V1 stream; about 1.3 to 3.8 of 5 or 20 victims in the other SP cells). The v1 gate combined all-flow counts (supplied by the forged flood) with an absolute validated count (supplied by the victim's own genuine false positives), so rule `L3_SLOW` was met with evidence from two senders. Change: every level-3 condition is evaluated on the validated sub-stream only. L3a: `Sv ≥ k_eff`, `N_v ≥ 4`, `100·Sv ≥ ratio_pct·N_v` (strong_min 3, grid 2–5; strong_floor 2; ratio_pct 60, grid 40–70). L3b: `Sv_L ≥ 4`, `100·Sv_L ≥ 50·N_vL`. `crit_max` is taken over validated strong flows. `valid_min` is removed from both rules and from the search. All-flow L3 counts without the validated condition give level 2 with `GATE_UNVALIDATED`. Threat model made explicit: the spoofer can forge any unvalidated flow from the victim's address but cannot complete a handshake as the victim (assumptions: validation requires the ACK of the server's ISN; no address sharing; no on-path attacker). Consequence: new invariant I9 (the L3 action set is unchanged when unvalidated flows are added), checked on every SP stream and by a property test. H4 becomes this invariant plus descriptive comparisons and leaves the primary family (m = 16 → 15). A3 = L3 on all flows with no validated condition. New descriptive arm A3-v1 (the v1 gate) on SP cells. The residual (spoofed victims can be rate-limited) is stated and measured.

> **Deviation D2, 2026-12-21, before any development or confirmatory run**, because the pilot showed that under v1 a gate-withheld block produced a `block_source` suggestion against the spoofed victim, which turns the analyst into the attacker's tool. Change: a gate withhold produces a new catalogue step `verify_source` (c_A 2, c_B 1, no approval; "check whether the source is spoofed"). The rubric grades it through an alias to `investigate` (no new grades). `block_source` is suggested only when the breaker or the autonomy cap withheld a block whose validated rule passed. Rubric grades and the cost table are otherwise unchanged.

> **Deviation D3, 2026-12-21, before any development or confirmatory run**, because the pilot showed that the v1 background makes every benign host identical (non-noisy hosts' flagged share SD 0.024 against a binomial SD of about 0.023; one incident per host per stream; uniform destinations meeting the fan-out rule on nearly every host). In UNSW-NB15 the detector's false positives concentrate in traffic classes (service × protocol × state). Change: benign hosts draw a traffic-class profile `w_h ~ Dirichlet(1·π)` over Normal-row classes (classes < 30 rows merged), which preserves the pool's per-flow false-positive rate in expectation, and a destination working set of `1 + Poisson(4)` servers used with probability 0.9. Noisy and protected hosts are unchanged; rates stay homogeneous. The v1 generator is kept as a reported sensitivity cell BG-v1. Realised dispersion is reported per stream.

> **Deviation D4, 2026-12-21, before any development or confirmatory run**, because the pilot showed that level 2 limited 25 to 31% of benign flows and rate-limited every non-protected benign host while BHBr was about 2%, so BHBr alone does not measure safety. Change: new metric benign flow loss BFL (benign flows dropped or refused by the token bucket, as a share of benign flows), reported with benign host-minutes under level 2 and hosts rate-limited. Iteration 1's freeze rule adds the constraint BFL ≤ 5% on BG and NZ (fallback: lowest BHBr, then BFL, containment ≥ 90%). H1's safety gate adds BFL(B4) ≤ 5% (no new test). The ★ grid adds L2a.ratio_pct ∈ {30, 50} and L2b.dst_min ∈ {5, 10} (still ≤ 60 configurations). Added failure statement: if no configuration meets it, the production recommendation is `max_auto_level = 1`.

> **Deviation D5, 2026-12-21, before any development or confirmatory run**, because the pilot showed containment 1.00 with leakage 0.36 on slow scans: a level-2 bucket of 1 flow per 5 s does not slow a scanner sending 1 flow per 45 s. Change: an episode is contained at the earliest level ≥ 2 action start a after which at most 10% of its remaining flows pass (`PAL_e(a) ≤ 0.10`). `TTC_eff` is right-censored at the episode end; AFC is counted to that action. H2 uses this definition. The v1 quantity is kept as descriptive TTA2, with TTA3 (first block).

> **Deviation D6, 2026-12-21, before any development or confirmatory run**, because the pilot showed that the long-window rule re-blocks a returning attacker at once, so B4 vs A6 cannot isolate repeat memory, and E3's 6-cycle cap hides TTL doubling. Change: E3 runs to a fixed 7,200 s horizon with no cycle cap. Its metric is leakage relative to B0 on the same seed (percentage points; absolute leaked flows also reported). The E3 ablations form a 2 × 2 design: B4, A6, A7, A6+A7. H5 and the A6 family test stay B4 vs A6 (expected possibly null, recorded now); memory's isolated effect `RL(A7) − RL(A6+A7)` and the interaction are descriptive.

> **Deviation D7, 2026-12-21, before any development or confirmatory run**, because the pilot (placeholder table) showed that long-window count features give benign incidents q ≈ 0.9. Change: evidence-table features are incident-level: peak short-window score {0, 2, 4, 8, 16} × strong share of the incident's flows in permille {0, 100, 300, 600} × validated flag (validated strong ≥ 1 and validated strong share ≥ 50%). The table is fitted on development streams only, which now include SP_V5_R10 and E4. H6 and its freeze rule are unchanged. Recommender tables add benign and attack strata and split harmful top-1 into block-on-benign and dismiss-on-attack (descriptive).

> **Deviation D8, 2026-12-21, before any development or confirmatory run**, because the pilot showed that `breaker_trips` counted flagged decisions and that the hourly suggestion cap was exhausted in every stream. Change: a breaker trip is a withheld decision with no withheld decision in the preceding 10 min, and distinct withheld sources are reported. New metrics: suggestions withheld by the cap, attack incidents without a suggestion, victims rate-limited and victims' BFL on SP. Caps unchanged.

> **Deviation D9, 2026-12-21, before any development or confirmatory run**, because the timing probe projected 16 to 31 CPU-hours against a planned 8 to 16. Change: ablations run only on their meaningful cells (A1, A2: BG, NZ, B30, MIX; A3, A3-v1, I9 counterfactual: SP cells; A6, A6+A7: E3; A7: SS15, SS45, SS90, E2A, E3; A9: BG, NZ, B30, MIX, SP_V5_R10, SPV_V20_R10; A4, A10: one cell, 20 streams). A8 leaves the confirmatory run (measured in Iteration 2). Protocol B replicates H1, H2, H3, H6, H7 and I9 on BG, NZ, B30, MIX, SP_V5_R10 without ablations. Projected total 6 to 8 CPU-hours, laptop only.

> **Clarification C1, 2026-12-21** (no change of meaning): the statuses `applied_simulated` and `active` are executor statuses; the engine's decision log holds the mode-independent statuses, which is what makes I8's byte-identical log possible. Build interpretations 2 to 8, 10 and 12 of `docs/handoff/04_prevention_build_NOTES.md` are adopted as the reading of the design. Interpretations 9 and 11 are replaced by D7 and D5.

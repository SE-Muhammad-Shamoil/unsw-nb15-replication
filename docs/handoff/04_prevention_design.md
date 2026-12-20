# Hand-off to design assistant: Paper 2, automatic prevention and recommendations

(Paste `docs/context/00_PROJECT_BRIEF.md` and `docs/context/04_PAPER_GUIDELINES.md` above this.)

## The question
Paper 1 detects attacks. Paper 2 adds **prevention**: the system automatically takes *safe* steps and then *suggests which steps to take next*. Design the policy, the safety model, the evaluation and the paper argument.

## What exists (Phase 1, see `ml-service/monitor.py`, `ml-service/model/policy.json`, `results/monitor/`, `docs/FINAL_SUMMARY.md`)
- A live monitor with a response policy; evaluated on mock streams of 800 flows with attack bursts.
- Result: all attack bursts alerted, but the shipped policy blocked about 5.2 benign hosts per stream; an exploratory "block after a second alert" rule reduced that to 0.20.
- Python and TypeScript implementations replay the policy identically on shared test cases.

## Ideas to evaluate
- **Action ladder:** log -> raise priority -> rate-limit -> temporary block (TTL) -> quarantine host / require analyst approval. Each step reversible; only low-impact steps are automatic.
- **Decision inputs:** detector probability and uncertainty band (from Paper 1), attack type, repeat count per source, asset criticality, allow-list.
- **Recommender:** per incident, a ranked list of next steps for the analyst (e.g. "investigate source host", "check exposed service", "block subnet for 1 h") with reason, confidence and expected cost of being wrong.
- **Modes:** dry-run (default; logs what it would do), simulate (in the UI), enforce (opt-in, local only, e.g. nftables on a lab target; never touches the user's real network by default).

## Constraints
Safety first: automatic actions are reversible, time-limited, never applied to allow-listed hosts or the user's own gateway; every action is logged with its reason. The evaluation uses replayed UNSW-NB15 streams and scripted scenarios, not real attacks. Stack: policy in Python (ml-service), exposed through PHP, shown in the Angular Prevention console. Paper follows `04_PAPER_GUIDELINES.md` (including a "four iterations" structure where applicable and no bullet lists).

## Questions
1. Formalise the problem: states, actions, cost of a false block vs a missed containment. Is a simple cost-sensitive rule policy enough, or is a learned policy (bandit/RL) defensible and honest at this scale?
2. Metrics: time-to-contain, attack flows allowed before containment, benign hosts wrongly blocked, analyst workload (alerts reviewed), recommendation quality (how to measure without real analysts?).
3. Baselines: no prevention, the Phase 1 policy, simple threshold blocking, ours.
4. Experiment design: scenario generator (burst, slow scan, mixed benign), seeds, statistics, ablations (without uncertainty band, without repeat-count rule, without recommender).
5. Safety argument and threat model: what can an attacker do to the prevention system itself (spoofed sources causing denial of service by blocking victims, e.g. the TTL evasion we measured)? How is that handled?
6. What is the novel contribution relative to existing IPS/SOAR work, and how do we claim it without overclaiming? List the reference areas (verify each reference; no invented citations).
7. Four iterations for the paper, section outline mapped to the instructor's rules.

## What I need back
A **Decision note**: policy specification (precise enough to implement and test in both Python and TypeScript), safety rules, evaluation protocol with pre-stated decision rules, paper outline, reference areas, and a build order for the assistant (execution assistant).

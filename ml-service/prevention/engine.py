"""Prevention policy engine (design section 3): a deterministic, integer-only state machine.

`Engine.step(event) -> decision`. Counts, times and percentages are integers (ms; ratios by cross-multiplication). The only
float comparison is the flow probability `p` against the band edges. The TypeScript engine implements the same procedure
and replays `model/prevention_cases.json` and `model/prevention_parity.json` digest-identically.

Interpretations of the note (all recorded in docs/handoff/04_prevention_build_NOTES.md):
 * decision statuses are mode-independent ("would_apply"); executors keep the mode-specific status. This is what makes
   the decision log byte-identical across dry-run, simulate and enforce.
 * the circuit breaker is evaluated only when a *new* level 3 block would start (an active block is never re-decided).
 * expiries are processed for all sources at each step; they are listed in the decision of the step that processed them.

Deviation D1 (policy-v2.1, docs/design_paper2.md): every level-3 condition is computed ONLY from the validated sub-stream of the
source (flows with validated = 1); criticality for L3 is taken over validated strong flows; a rule that holds on all flows but not on
the validated sub-stream gives level 2 + GATE_UNVALIDATED (and a `verify_source` suggestion, D2, never a block suggestion).
Invariant I9 (spoof non-interference): adding unvalidated flows to any source never changes the set of automatic level-3 actions
(source, start, expiry). To make that exact in continuous time, a NEW level-3 block is decided only at a validated-flow event
(an unvalidated event can age the window and raise a ratio; the counterfactual stream would not decide there). I4 (reworded): every
automatic level-3 action is supported by the validated sub-stream rule at its decision time.
`l3_gate` = "off" (ablation A3: L3 on all flows, no validated condition) and "v1" (descriptive arm A3-v1: the v1 gate, all-flow
counts plus an absolute validated count) exist only for the simulator's arms; the shipped policy uses "validated".
"""
from __future__ import annotations

from .config import canonical_json, load_config
from .recommender import recommend
from .validate import cidr_overlaps_protected, in_cidr, is_builtin_never, parse_addr, parse_cidr, prefix_of

L3_KIND = {1: "prioritise", 2: "rate_limit", 3: "temp_block", 4: "extended_block"}
NONE, WEAK, STRONG = 0, 1, 2


class ClockError(Exception):
    """Event time went backwards."""


class _Src:
    __slots__ = ("t", "g", "v", "d", "lh", "sh", "N", "st", "wk", "vs", "NL", "stL", "wkL", "vsL", "nv", "nvL", "dstc", "acts",
                 "offences", "probation_until", "hold_until", "inc", "inc_last", "inc_flags")

    def __init__(self):
        self.t: list[int] = []; self.g: list[int] = []; self.v: list[int] = []; self.d: list[str] = []
        self.lh = 0; self.sh = 0
        self.N = self.st = self.wk = self.vs = 0
        self.NL = self.stL = self.wkL = self.vsL = 0
        self.nv = self.nvL = 0       # validated flows in the short / long window (the validated sub-stream)
        self.dstc: dict[str, int] = {}
        self.acts: list[dict] = []
        self.offences: list[int] = []
        self.probation_until = -1
        self.hold_until = -1
        self.inc = None          # current incident dict
        self.inc_last = -1
        self.inc_flags: set[str] = set()


def _rec(a: dict, status: str) -> dict:
    return {"id": a["id"], "kind": a["kind"], "level": a["level"], "target": a["target"], "ttl_ms": a["ttl_ms"],
            "expires_at": a["expires_at"], "status": status}


class Engine:
    def __init__(self, cfg: dict | None = None, executor=None):
        self.cfg = load_config(cfg)
        c = self.cfg
        self.t_lo, self.t_hi = c["band"]["t_lo"], c["band"]["t_hi"]
        self.w_s, self.w_w = c["weights"]["strong"], c["weights"]["weak"]
        self.short, self.long = c["windows"]["short_ms"], c["windows"]["long_ms"]
        self.crit = dict(c["criticality"])
        self.executor = executor
        self.gate_mode = c.get("l3_gate", "validated")
        v1 = c.get("l3_gate_v1", {})
        self.v1_a = v1.get("l3a_valid_min", 2)
        self.v1_b = v1.get("l3b_valid_min", 4)
        self.last_t: int | None = None
        self.srcs: dict[str, _Src] = {}
        self.active: dict[str, dict] = {}
        self.n_act = self.n_sug = self.n_inc = 0
        self.block_log: list[tuple[int, str]] = []       # (start, prefix) of automatic level 3 blocks
        self.l2_seen: dict[str, dict[str, int]] = {}      # prefix -> src -> last time at level >= 2
        self.suggestions: dict[str, dict] = {}
        self.sug_times: list[int] = []
        self.incidents: list[dict] = []
        self.audit: list[dict] = []
        self.log: list[dict] = []
        self._prot_cache: dict[str, int] = {}
        pr = c["protected"]
        self._extra_never = list(pr["engine_addresses"]) + list(pr["gateway"]) + list(pr["dns"])
        self._never_nets = [n for n in (parse_cidr(x) for x in self._extra_never) if n]
        self._allow_nets = [n for n in (parse_cidr(e["entry"]) for e in pr["allow_list"]) if n]

    # ------------------------------------------------------------------ helpers
    def protected_kind(self, src: str) -> int:
        """0 not protected, 1 allow-list, 2 built-in never-block (loopback, gateway, DNS, engine ...)."""
        k = self._prot_cache.get(src)
        if k is None:
            a = parse_addr(src)
            k = 0
            if a is not None:
                if is_builtin_never(src) or any(in_cidr(a, n) for n in self._never_nets):
                    k = 2
                elif any(in_cidr(a, n) for n in self._allow_nets):
                    k = 1
            self._prot_cache[src] = k
        return k

    def _src(self, s: str) -> _Src:
        o = self.srcs.get(s)
        if o is None:
            o = self.srcs[s] = _Src()
        return o

    @staticmethod
    def _level(S: _Src) -> int:
        return max((a["level"] for a in S.acts), default=0)

    def level_of(self, src: str) -> int:
        S = self.srcs.get(src)
        return self._level(S) if S else 0

    def block_expiry(self, src: str) -> int | None:
        """Expiry of the source's active level >= 3 action, or None (used by the closed-loop scenario E3)."""
        S = self.srcs.get(src)
        if not S:
            return None
        e = [a["expires_at"] for a in S.acts if a["level"] >= 3]
        return max(e) if e else None

    def _new_action(self, S: _Src | None, level: int, kind: str, target: str, t: int, ttl: int, auto: bool, chain: int | None = None) -> dict:
        self.n_act += 1
        a = {"id": f"a{self.n_act}", "n": self.n_act, "kind": kind, "level": level, "target": target, "ttl_ms": ttl,
             "expires_at": t + ttl, "start": t, "auto": auto, "chain": t if chain is None else chain, "src": target if S is not None else None}
        self.active[a["id"]] = a
        if S is not None:
            S.acts.append(a)
        return a

    def _drop(self, a: dict, S: _Src | None) -> None:
        self.active.pop(a["id"], None)
        if S is not None and a in S.acts:
            S.acts.remove(a)

    def _expire(self, t: int, out: list) -> None:
        if not self.active:
            return
        due = [a for a in self.active.values() if a["expires_at"] <= t]
        if not due:
            return
        due.sort(key=lambda a: (a["expires_at"], a["n"]))
        mem = self.cfg["memory"]
        for a in due:
            S = self.srcs.get(a["src"]) if a["src"] is not None else None
            self._drop(a, S)
            out.append(_rec(a, "expired"))
            if S is not None and a["level"] == 3 and a["auto"]:
                S.offences.append(a["expires_at"])
                S.probation_until = max(S.probation_until, a["expires_at"] + mem["probation_ms"])

    # ------------------------------------------------------------------ windows
    def _add(self, S: _Src, t: int, g: int, v: int, d: str) -> None:
        S.t.append(t); S.g.append(g); S.v.append(v); S.d.append(d)
        S.N += 1; S.NL += 1
        if v:
            S.nv += 1; S.nvL += 1
        if g:
            S.dstc[d] = S.dstc.get(d, 0) + 1
        if g == STRONG:
            S.st += 1; S.stL += 1
            S.vs += v; S.vsL += v
        elif g == WEAK:
            S.wk += 1; S.wkL += 1
        # slide
        lim_s, lim_l = t - self.short, t - self.long
        tt = S.t
        while S.sh < len(tt) and tt[S.sh] <= lim_s:
            i = S.sh
            S.N -= 1
            if S.v[i]:
                S.nv -= 1
            if S.g[i] == STRONG:
                S.st -= 1; S.vs -= S.v[i]
            elif S.g[i] == WEAK:
                S.wk -= 1
            S.sh += 1
        while S.lh < len(tt) and tt[S.lh] <= lim_l:
            i = S.lh
            S.NL -= 1
            if S.v[i]:
                S.nvL -= 1
            if S.g[i]:
                c = S.dstc[S.d[i]] - 1
                if c:
                    S.dstc[S.d[i]] = c
                else:
                    del S.dstc[S.d[i]]
            if S.g[i] == STRONG:
                S.stL -= 1; S.vsL -= S.v[i]
            elif S.g[i] == WEAK:
                S.wkL -= 1
            S.lh += 1
        if S.lh > 512 and S.lh * 2 > len(tt):          # compact
            n = S.lh
            S.t = tt[n:]; S.g = S.g[n:]; S.v = S.v[n:]; S.d = S.d[n:]
            S.sh -= n; S.lh = 0

    # ------------------------------------------------------------------ the step
    def step(self, ev: dict) -> dict:
        t = ev["t"]
        if self.last_t is not None and t < self.last_t:
            raise ClockError(f"event time {t} < last time {self.last_t}")
        self.last_t = t
        c = self.cfg
        src, dst = ev["src"], ev["dst"]
        S = self._src(src)
        level_before = self._level(S)
        acts: list[dict] = []
        self._expire(t, acts)
        mem = c["memory"]
        if S.offences and S.offences[0] <= t - mem["offence_ms"]:
            S.offences = [o for o in S.offences if o > t - mem["offence_ms"]]
        p = ev["p"]
        grade = STRONG if p >= self.t_hi else (WEAK if p >= self.t_lo else NONE)
        valid = 1 if ev.get("validated") else 0
        self._add(S, t, grade, valid, dst)
        typ = ev.get("type")

        # autonomy cap
        cap = c["max_auto_level"]
        pk = self.protected_kind(src)
        hold = t < S.hold_until
        if pk:
            cap = min(cap, 1)
        if hold:
            cap = min(cap, 1)

        N, st, wk, vs, nv = S.N, S.st, S.wk, S.vs, S.nv
        NL, stL, wkL, vsL, nvL, dstL = S.NL, S.stL, S.wkL, S.vsL, S.nvL, len(S.dstc)
        score = self.w_s * st + self.w_w * wk
        features = {"N": N, "strong": st, "weak": wk, "valid_strong": vs, "S": score, "N_L": NL, "strong_L": stL,
                    "weak_L": wkL, "valid_strong_L": vsL, "dst_L": dstL, "N_v": nv, "N_vL": nvL}

        # criticality (D1: for level 3 only validated strong flows count; the all-flow value is kept for gate detection)
        mode = self.gate_mode
        cm_all = cm_val = 1
        if st:
            for i in range(S.sh, len(S.t)):
                if S.g[i] == STRONG:
                    cc = self.crit.get(S.d[i], 1)
                    if cc > cm_all:
                        cm_all = cc
                    if S.v[i] and cc > cm_val:
                        cm_val = cc
        l3a, l3b = c["l3a"], c["l3b"]
        probation = t < S.probation_until

        def k_eff(cm: int) -> int:
            k = max(l3a["strong_floor"], l3a["strong_min"] - (cm - 1))
            return max(l3a["strong_floor"], (k + 1) // 2) if probation else k

        reasons: list[str] = []
        if mode == "validated":
            crit_max, s_cnt = cm_val, vs
        else:
            crit_max, s_cnt = cm_all, st
        k0 = max(l3a["strong_floor"], l3a["strong_min"] - (crit_max - 1))
        smin = k_eff(crit_max)
        if k0 != l3a["strong_min"] and s_cnt:
            reasons.append("CRIT_MODULATED")
        if smin != k0 and s_cnt:
            reasons.append("PROBATION")

        # required level
        cand: dict[int, list[str]] = {1: [], 2: [], 3: []}
        if score >= c["l1"]["score_min"]:
            cand[1].append("L1_SCORE")
        l2a, l2b = c["l2a"], c["l2b"]
        if score >= l2a["score_min"] and N >= l2a["flows_min"] and 100 * (st + wk) >= l2a["ratio_pct"] * N:
            cand[2].append("L2_RATIO")
        if dstL >= l2b["dst_min"] and 100 * (stL + wkL) >= l2b["ratio_pct"] * NL:
            cand[2].append("L2_FANOUT")

        def rule_a(n_, s_, k_):
            return s_ >= k_ and n_ >= l3a["flows_min"] and 100 * s_ >= l3a["ratio_pct"] * n_

        def rule_b(n_, s_):
            return s_ >= l3b["strong_min"] and 100 * s_ >= l3b["ratio_pct"] * n_

        gate_fail = False
        if mode == "validated":
            a_val, b_val = rule_a(nv, vs, smin), rule_b(nvL, vsL)
            if valid:                       # a new block is decided only on a validated-flow event (I9, see module docstring)
                if a_val:
                    cand[3].append("L3_BURST")
                if b_val:
                    cand[3].append("L3_SLOW")
            if not (a_val or b_val):
                gate_fail = rule_a(N, st, k_eff(cm_all)) or rule_b(NL, stL)
        elif mode == "off":
            if rule_a(N, st, smin):
                cand[3].append("L3_BURST")
            if rule_b(NL, stL):
                cand[3].append("L3_SLOW")
        else:                                # "v1": all-flow counts plus an absolute validated count
            a_cnt, b_cnt = rule_a(N, st, smin), rule_b(NL, stL)
            pa, pb = a_cnt and vs >= self.v1_a, b_cnt and vsL >= self.v1_b
            if pa:
                cand[3].append("L3_BURST")
            if pb:
                cand[3].append("L3_SLOW")
            gate_fail = (a_cnt or b_cnt) and not (pa or pb)
        req = 3 if cand[3] else (2 if cand[2] else (1 if cand[1] else 0))
        reasons += cand[req] if req else []
        if gate_fail:
            req = max(req, 2)
            reasons.append("GATE_UNVALIDATED")
        flags: list[str] = []
        if gate_fail:
            flags.append("gate")

        # cap
        eff = min(req, cap)
        if req > cap:
            reasons.append("PROTECTED" if pk else ("ANALYST_HOLD" if hold else "MAX_AUTO_LEVEL"))
            flags.append("cap")

        # circuit breaker
        breaker = False
        cur = self._level(S)
        bg = c["budget"]
        if eff == 3 and cur < 3:
            lim = t - bg["window_ms"]
            if self.block_log and self.block_log[0][0] <= lim:
                self.block_log = [b for b in self.block_log if b[0] > lim]
            pref = prefix_of(src)
            n_active = sum(1 for a in self.active.values() if a["level"] == 3 and a["auto"])
            if n_active >= bg["max_active_blocks"]:
                reasons.append("BREAKER_ACTIVE"); breaker = True
            if len(self.block_log) >= bg["max_new_blocks_10min"]:
                reasons.append("BREAKER_RATE"); breaker = True
            if sum(1 for b in self.block_log if b[1] == pref) >= bg["max_blocks_per_prefix24_10min"]:
                reasons.append("BREAKER_PREFIX"); breaker = True
            if breaker:
                eff = 2
                flags.append("breaker")

        # apply
        rose = False
        ttl_cfg = c["ttl"]
        if eff > cur:
            for a in list(S.acts):
                if a["level"] < eff:
                    self._drop(a, S)
                    acts.append(_rec(a, "superseded"))
            chain = t
            if eff == 1:
                ttl = ttl_cfg["l1_ms"]
            elif eff == 2:
                ttl = ttl_cfg["l2_ms"]
            else:
                n = len(S.offences)
                base = ttl_cfg["l3_base_ms"]
                ttl = base
                for _ in range(n):
                    ttl = min(ttl_cfg["l3_cap_ms"], ttl * 2)
                ttl = min(ttl_cfg["l3_cap_ms"], ttl)
                if ttl > base:
                    reasons.append("REPEAT_OFFENDER_TTL")
            a = self._new_action(S, eff, L3_KIND[eff], src, t, ttl, True, chain)
            if eff == 3:
                self.block_log.append((t, prefix_of(src)))
            acts.append(_rec(a, "would_apply"))
            rose = True
        elif eff == cur and eff in (1, 2):
            a = next(x for x in S.acts if x["level"] == eff)
            if eff == 1:
                new_exp = t + ttl_cfg["l1_ms"]
            else:
                new_exp = min(t + ttl_cfg["l2_ms"], a["chain"] + ttl_cfg["l2_total_cap_ms"])
            if new_exp > a["expires_at"]:
                a["expires_at"] = new_exp
                a["ttl_ms"] = new_exp - t
                acts.append(_rec(a, "would_apply"))
        level_after = self._level(S)

        # an automatic level-3 block whose VALIDATED rule passed but that the cap or the breaker withheld (-> block_source suggestion)
        block_withheld = bool(cand[3]) and eff < 3

        # incident bookkeeping (an incident is a run of flagged flows from one source with gaps <= merge_gap)
        opened = False
        gap = c["incident"]["merge_gap_ms"]
        if req >= 1 and (S.inc is None or t - S.inc_last > gap):
            self.n_inc += 1
            S.inc = {"id": f"i{self.n_inc}", "src": src, "start": t, "last": t, "max_level": 0, "rec": None, "n_flagged": 0,
                     # D7 incident-level counters, seeded with the short window at the opening event, then +1 per flow of the source
                     "peak_S": score, "n": N, "n_strong": st, "n_v": nv, "n_vs": vs}
            S.inc_flags = set()
            self.incidents.append(S.inc)
            opened = True
        if S.inc is not None and (opened or (grade and t - S.inc_last <= gap)):
            S.inc_last = t
            S.inc["last"] = t
            if grade:
                S.inc["n_flagged"] += 1
        if S.inc is not None and t - S.inc_last <= gap:
            if not opened:
                inc = S.inc
                inc["n"] += 1
                if grade == STRONG:
                    inc["n_strong"] += 1
                if valid:
                    inc["n_v"] += 1
                    if grade == STRONG:
                        inc["n_vs"] += 1
                if score > inc["peak_S"]:
                    inc["peak_S"] = score
            if level_after > S.inc["max_level"]:
                S.inc["max_level"] = level_after
        if eff >= 2:
            pref = prefix_of(src)
            self.l2_seen.setdefault(pref, {})[src] = t

        # suggestions
        sug_out: list[dict] = []
        trig = []
        if opened:
            trig.append("open")
        if rose and eff >= 1 and not opened:
            trig.append("rise")
        for f in flags:
            if S.inc is not None and f not in S.inc_flags:
                S.inc_flags.add(f)
                trig.append(f)
        if trig and S.inc is not None:
            sug_out = self._suggest(S, src, dst, t, features, crit_max, typ, level_after, block_withheld, gate_fail)

        dec = {"t": t, "src": src, "grade": ("none", "weak", "strong")[grade], "level_before": level_before,
               "level_after": level_after, "actions": acts, "suggestions": sug_out, "reasons": _dedupe(reasons),
               "features": features, "breaker": breaker}
        self.log.append(dec)
        if self.executor is not None:
            self.executor.apply(dec)
        return dec

    # ------------------------------------------------------------------ suggestions
    def _suggest(self, S: _Src, src: str, dst: str, t: int, features: dict, crit_max: int, typ, level: int, withheld: bool,
                 gate_withheld: bool = False) -> list[dict]:
        c = self.cfg
        pref = prefix_of(src)
        seen = self.l2_seen.get(pref, {})
        subnet_sources = sum(1 for s, tt in seen.items() if t - tt <= c["budget"]["window_ms"])
        inc = S.inc
        feats = dict(features)       # D7 incident-level evidence features, computed at the suggestion's decision time
        feats["inc_S"] = inc["peak_S"]
        feats["inc_strong_pm"] = 1000 * inc["n_strong"] // inc["n"] if inc["n"] else 0
        feats["inc_valid"] = 1 if (inc["n_vs"] >= 1 and 2 * inc["n_vs"] >= inc["n_v"]) else 0
        ctx = {"level": level, "type": typ, "crit": crit_max, "features": feats,
               "has_l3": any(a["level"] == 3 for a in S.acts) or bool(S.offences),
               "auto_active": any(a["level"] >= 2 and a["auto"] for a in S.acts),
               "subnet_sources": subnet_sources, "withheld": withheld, "gate_withheld": gate_withheld}
        ranked = recommend(c, ctx)
        S.inc["rec"] = {"t": t, "ctx": ctx, "ranked": ranked}
        sc = c["suggestions"]
        out = []
        lim = t - sc["hour_ms"]
        if self.sug_times and self.sug_times[0] <= lim:
            self.sug_times = [x for x in self.sug_times if x > lim]
        for r in ranked:
            n_open = sum(1 for s in self.suggestions.values() if s["src"] == src and s["status"] == "suggested")
            if len(self.sug_times) >= sc["max_new_per_hour"]:
                break
            if n_open >= sc["max_open_per_source"] and r["step"] not in ("block_source", "verify_source"):
                continue        # withheld-block and verify_source suggestions are exempt from the per-source cap (D10; else they would starve)
            if any(s["src"] == src and s["step"] == r["step"] and s["status"] == "suggested" for s in self.suggestions.values()):
                continue
            self.n_sug += 1
            target = pref if r["step"] == "block_subnet" else (dst if r["step"] == "isolate_host" else src)
            s = {"id": f"s{self.n_sug}", "step": r["step"], "text": r["text"], "reason": r["reason"],
                 "confidence_permille": r["confidence_permille"], "expected_cost_milli": r["expected_cost_milli"],
                 "wrong_cost_milli": r["wrong_cost_milli"], "requires_approval": r["requires_approval"], "target": target,
                 "status": "suggested", "src": src, "incident": S.inc["id"], "t": t}
            self.suggestions[s["id"]] = s
            self.sug_times.append(t)
            out.append({k: s[k] for k in ("id", "step", "text", "reason", "confidence_permille", "expected_cost_milli",
                                           "wrong_cost_milli", "requires_approval", "target", "status")})
        return out

    # ------------------------------------------------------------------ analyst operations
    def _clock(self, t: int) -> list:
        if self.last_t is not None and t < self.last_t:
            raise ClockError(f"time {t} < last time {self.last_t}")
        self.last_t = t
        out: list[dict] = []
        self._expire(t, out)
        return out

    def advance(self, t: int) -> dict:
        """Move time forward without an event; returns the expiry records."""
        res = {"op": "advance", "t": t, "actions": self._clock(t)}
        if self.executor is not None:
            self.executor.apply({"t": t, "actions": res["actions"]})
        return res

    def approve(self, suggestion_id: str, analyst: str, ttl_ms: int | None, t: int) -> dict:
        acts = self._clock(t)
        s = self.suggestions.get(suggestion_id)
        res = {"op": "approve", "t": t, "id": suggestion_id, "ok": False, "error": None, "actions": acts}
        if s is None or s["status"] != "suggested":
            res["error"] = "UNKNOWN_OR_CLOSED_SUGGESTION"
            return self._finish(res)
        step, a_cfg = s["step"], self.cfg["ttl"]
        ttl = min(ttl_ms if ttl_ms is not None else a_cfg["approved_default_ms"], a_cfg["approved_max_ms"])
        if ttl <= 0:
            res["error"] = "BAD_TTL"
            return self._finish(res)
        new = None
        if step in ("extend_block", "block_source", "block_subnet", "isolate_host"):
            if step == "block_subnet":
                bad = cidr_overlaps_protected(s["target"], self._extra_never) or self._allow_overlap(s["target"])
            elif step == "isolate_host":
                bad = self.protected_kind(s["target"]) > 0
            else:
                bad = self.protected_kind(s["target"]) > 0
            if bad:
                res["error"] = "PROTECTED_TARGET"
                return self._finish(res)
            if step in ("extend_block", "block_source"):
                S = self._src(s["src"])
                for a in list(S.acts):
                    if a["level"] < 4:
                        self._drop(a, S)
                        acts.append(_rec(a, "superseded"))
                new = self._new_action(S, 4, "extended_block", s["target"], t, ttl, False)
            elif step == "block_subnet":
                new = self._new_action(None, 5, "block_subnet", s["target"], t, ttl, False)
            else:
                new = self._new_action(None, 5, "isolate_host", s["target"], t, ttl, False)
            acts.append(_rec(new, "would_apply"))
        s["status"] = "approved"
        self.audit.append({"t": t, "op": "approve", "analyst": analyst, "id": suggestion_id, "step": step,
                           "action": new["id"] if new else None})
        res["ok"] = True
        res["action"] = _rec(new, "approved") if new else None
        return self._finish(res)

    def _allow_overlap(self, target: str) -> bool:
        t = parse_cidr(target)
        if t is None:
            return False
        width = 32 if t[0] == 4 else 128
        for n in self._allow_nets:
            if n[0] != t[0]:
                continue
            bits = min(n[2], t[2])
            if ((n[1] << (width - n[2])) >> (width - bits)) == ((t[1] << (width - t[2])) >> (width - bits)):
                return True
        return False

    def undo(self, action_id: str, analyst: str, t: int) -> dict:
        acts = self._clock(t)
        res = {"op": "undo", "t": t, "id": action_id, "ok": False, "error": None, "actions": acts}
        a = self.active.get(action_id)
        if a is None:
            res["error"] = "UNKNOWN_ACTION"
            return self._finish(res)
        S = self.srcs.get(a["src"]) if a["src"] is not None else None
        self._drop(a, S)
        acts.append(_rec(a, "undone"))
        if S is not None:
            S.hold_until = max(S.hold_until, t + self.cfg["hold"]["undo_hold_ms"])
        self.audit.append({"t": t, "op": "undo", "analyst": analyst, "id": action_id})
        res["ok"] = True
        return self._finish(res)

    def dismiss(self, suggestion_id: str, t: int) -> dict:
        acts = self._clock(t)
        res = {"op": "dismiss", "t": t, "id": suggestion_id, "ok": False, "error": None, "actions": acts}
        s = self.suggestions.get(suggestion_id)
        if s is None or s["status"] != "suggested":
            res["error"] = "UNKNOWN_OR_CLOSED_SUGGESTION"
        else:
            s["status"] = "dismissed"
            res["ok"] = True
        return self._finish(res)

    def _finish(self, res: dict) -> dict:
        if self.executor is not None and res["actions"]:
            self.executor.apply({"t": res["t"], "actions": res["actions"]})
        return res

    # ------------------------------------------------------------------ outputs
    def log_text(self) -> str:
        """Canonical decision log: one canonical JSON line per step."""
        return "\n".join(canonical_json(d) for d in self.log)

    def active_actions(self) -> list[dict]:
        return [_rec(a, "would_apply") for a in sorted(self.active.values(), key=lambda a: a["n"])]


def _dedupe(xs: list[str]) -> list[str]:
    seen, out = set(), []
    for x in xs:
        if x not in seen:
            seen.add(x)
            out.append(x)
    return out

"""Recommender (design section 4): costed ranking of next steps with an evidence-table confidence. Integer arithmetic only.

Confidence is `q_inc` in permille (probability that the incident is a real attack). Expected cost is in thousandths of a
cost unit: EC = q*c_A + (1000-q)*c_B. Ranking: ascending EC, ties by catalogue order. Text comes from reason codes and features only.
"""
from __future__ import annotations

STEP_ORDER = ["investigate", "preserve_evidence", "check_service", "upstream", "extend_block", "block_source", "verify_source",
              "block_subnet", "isolate_host", "dismiss", "undo_auto"]
A_TERM_STEPS = ("dismiss", "undo_auto")   # for these the harmful side is the attack-side term q*c_A


def _bucket(edges: list[int], x: int) -> int:
    i = 0
    for k, e in enumerate(edges):
        if x >= e:
            i = k
    return i


def evidence_cell(cfg: dict, f: dict) -> tuple[int, int, int]:
    """Evidence-table cell (D7, incident-level and rate-invariant): peak short-window score x strong share of the incident's flows
    (permille) x validated flag. The features come from the engine (`inc_S`, `inc_strong_pm`, `inc_valid`)."""
    tab = cfg["recommender"]["evidence_table"]
    return (_bucket(tab["score_edges"], f["inc_S"]), _bucket(tab["strong_pm_edges"], f["inc_strong_pm"]), 1 if f["inc_valid"] else 0)


def q_incident(cfg: dict, f: dict) -> int:
    """Evidence-table lookup (permille). The table is a marked PLACEHOLDER until it is fitted on development streams (P2-5)."""
    i, j, k = evidence_cell(cfg, f)
    return cfg["recommender"]["evidence_table"]["q_permille"][i][j][k]


def _reason(cfg: dict, ctx: dict) -> str:
    f = ctx["features"]
    short_s = cfg["windows"]["short_ms"] // 1000
    s = (f"{f['strong']} strong and {f['weak']} weak alerts in {short_s} s from this source, "
         f"{f['valid_strong']} strong with completed handshakes; {f['strong_L']} strong in the last hour "
         f"across {f['dst_L']} targets; target criticality {ctx['crit']}")
    if ctx.get("type"):
        s += f"; likely type {ctx['type']}"
    return s


def candidates(cfg: dict, ctx: dict) -> list[dict]:
    """All applicable steps with costs (unsorted, catalogue order). ctx: level, type (str|None), crit (1-3), features (dict of ints, incl. the D7 incident features), has_l3, auto_active,
    subnet_sources, withheld (a block whose validated rule passed was withheld by the cap or the breaker), gate_withheld (D2: the
    validated gate withheld a block)."""
    rc = cfg["recommender"]
    f, typ, crit, level = ctx["features"], ctx.get("type"), ctx["crit"], ctx["level"]
    q = q_incident(cfg, f)
    only_weak = f["strong_L"] == 0
    out = []
    for idx, c in enumerate(rc["catalogue"]):
        step = c["step"]
        if step == "investigate":
            ok = True
        elif step == "preserve_evidence":
            ok = level >= 1
        elif step == "check_service":
            ok = typ is None or typ in rc["type_check_service"]
        elif step == "upstream":
            ok = typ == "DoS" and level >= 2
        elif step == "extend_block":
            ok = bool(ctx["has_l3"]) and f["valid_strong_L"] >= 3
        elif step == "block_source":
            ok = bool(ctx["withheld"])
        elif step == "verify_source":
            ok = bool(ctx.get("gate_withheld"))
        elif step == "block_subnet":
            ok = ctx["subnet_sources"] >= 3
        elif step == "isolate_host":
            ok = crit >= 2 and typ in rc["type_isolate"] and f["valid_strong"] >= 3
        elif step == "dismiss":
            ok = q < rc["dismiss_q_permille"] or only_weak
        elif step == "undo_auto":
            ok = bool(ctx["auto_active"]) and q < rc["undo_q_permille"]
        else:
            ok = False
        if not ok:
            continue
        c_a, c_b = c["c_a"], c["c_b"]
        if step == "check_service" and typ is None:
            c_a = c["c_a_unknown_type"]
        if step in rc["crit_mult_a"] or c.get("c_a_times_crit"):
            c_a *= crit
        if step in rc["crit_mult_b"]:
            c_b *= crit
        ec = q * c_a + (1000 - q) * c_b
        wrong = q * c_a if step in A_TERM_STEPS else (1000 - q) * c_b
        out.append({"step": step, "text": c["text"], "reason": _reason(cfg, ctx), "confidence_permille": q,
                    "expected_cost_milli": ec, "wrong_cost_milli": wrong, "requires_approval": bool(c["approval"]), "_i": idx,
                    "c_a_eff": c_a, "c_b_eff": c_b})
    return out


def rank(items: list[dict]) -> list[dict]:
    return sorted(items, key=lambda r: (r["expected_cost_milli"], r["_i"]))


def recommend(cfg: dict, ctx: dict) -> list[dict]:
    """Ranked list (ascending expected cost, ties by catalogue order), at most `max_steps`, without internal fields."""
    out = rank(candidates(cfg, ctx))[: cfg["recommender"]["max_steps"]]
    return [{k: v for k, v in r.items() if k not in ("_i", "c_a_eff", "c_b_eff")} for r in out]

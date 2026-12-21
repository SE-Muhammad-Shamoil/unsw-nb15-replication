"""Inner FIT / CAL / VAL splits of an outer training set (Paper 1 design, section 4).

Every split is group-aware: rows that share a `group` (hash of the 42 features) always land
on the same side, so duplicates of a fitted row can never leak into CAL or VAL. About 42% of
the official training rows are exact duplicates, so a plain row split would leak.

`group_stratified_split` is the default FIT 60 / CAL 20 / VAL 20 split, stratified on
`attack_cat`. `cluster_heldout_split` is the shift-aware V2 arm of Iteration 3 (whole
k-means clusters withheld for VAL).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

FRACS = (0.6, 0.2, 0.2)


def _group_strata(groups: np.ndarray, strata: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Per group: id, size (rows) and majority stratum. Returns (uniq, inverse, sizes, stratum)."""
    uniq, inverse, sizes = np.unique(groups, return_inverse=True, return_counts=True)
    codes, stratum_names = pd.factorize(strata)
    # majority stratum of each group (ties -> smaller code), via a count table
    table = np.zeros((len(uniq), len(stratum_names)), dtype=np.int64)
    np.add.at(table, (inverse, codes), 1)
    return uniq, inverse, sizes, table.argmax(axis=1)


def group_stratified_split(
    groups: np.ndarray,
    strata: np.ndarray,
    seed: int,
    fracs: tuple[float, float, float] = FRACS,
) -> dict[str, np.ndarray]:
    """Return positional row indices {"fit", "cal", "val"}.

    Groups (not rows) are shuffled within their majority stratum and dealt out in order, so the
    row share of each part is close to `fracs` in every stratum. A group is never split.
    """
    groups = np.asarray(groups)
    strata = np.asarray(strata)
    assert abs(sum(fracs) - 1) < 1e-9 and len(fracs) == 3
    rng = np.random.default_rng(seed)
    uniq, inverse, sizes, gstratum = _group_strata(groups, strata)
    part = np.empty(len(uniq), dtype=np.int8)
    cuts = np.cumsum(fracs)[:2]
    for s in np.unique(gstratum):
        gi = np.where(gstratum == s)[0]  # ascending, so order does not depend on hashing internals
        rng.shuffle(gi)
        cum = np.cumsum(sizes[gi]) - sizes[gi] / 2.0  # midpoint of each group in the stratum's rows
        share = cum / sizes[gi].sum()
        part[gi] = np.searchsorted(cuts, share, side="right")
    row_part = part[inverse]
    out = {name: np.where(row_part == k)[0] for k, name in enumerate(("fit", "cal", "val"))}
    assert_no_group_overlap(groups, out)
    return out


def assert_no_group_overlap(groups: np.ndarray, parts: dict[str, np.ndarray]) -> None:
    """Raise if any group id appears in more than one part."""
    names = list(parts)
    sets = {n: set(np.asarray(groups)[parts[n]].tolist()) for n in names}
    for i, a in enumerate(names):
        for b in names[i + 1 :]:
            both = sets[a] & sets[b]
            if both:
                raise AssertionError(f"{len(both)} feature groups cross {a}/{b}")


def cluster_heldout_split(
    X: np.ndarray,
    groups: np.ndarray,
    seed: int,
    n_clusters: int = 20,
    val_frac: float = 0.2,
    cal_frac_of_rest: float = 0.25,
    strata: np.ndarray | None = None,
) -> dict[str, np.ndarray]:
    """V2 validation arm: VAL = whole k-means clusters (scaled features), not random groups.

    Clusters are shuffled and moved into VAL until it holds about `val_frac` of the rows. The
    remaining rows are split into FIT and CAL group-aware (default 60:20 overall, i.e. CAL is
    25% of the rest). Identical feature vectors fall in the same cluster, so groups stay whole;
    this is asserted anyway.
    """
    from sklearn.cluster import MiniBatchKMeans

    groups = np.asarray(groups)
    labels = MiniBatchKMeans(n_clusters=n_clusters, n_init=3, batch_size=8192, random_state=seed).fit(X).predict(X)  # 2026-12-21: MiniBatch (full KMeans too slow on the laptop)
    rng = np.random.default_rng(seed)
    order = rng.permutation(n_clusters)
    sizes = np.bincount(labels, minlength=n_clusters)
    target = val_frac * len(labels)
    chosen, total = [], 0
    for c in order:
        if total >= target:
            break
        # skip a cluster that would overshoot the target by more than it undershoots now
        if total + sizes[c] - target > target - total and chosen:
            continue
        chosen.append(c)
        total += sizes[c]
    in_val = np.isin(labels, chosen)
    val = np.where(in_val)[0]
    rest = np.where(~in_val)[0]
    st = np.zeros(len(groups), dtype=int) if strata is None else np.asarray(strata)
    sub = group_stratified_split(groups[rest], st[rest], seed + 1,
                                 fracs=(1 - cal_frac_of_rest, cal_frac_of_rest, 0.0))
    out = {"fit": rest[sub["fit"]], "cal": rest[sub["cal"]], "val": val}
    assert_no_group_overlap(groups, out)
    return out

# Literature note (DRAFT, started 2026-12-11)

**Read levels:** FULL = read the text; ABSTRACT = read the abstract; SNIPPET = only a
search-engine summary of the paper (NOT sufficient to cite a claim in the paper;
must be upgraded first); NOT READ = found the record only.
FULL TEXT so far: the target paper, arXiv:2108.12732 and arXiv:2611.36399.

## Target paper (replication)

| Paper | Read level | Notes |
|---|---|---|
| Mohale & Obagbuwa 2025, Front. Comput. Sci. 7:1520741, doi:10.3389/fcomp.2025.1520741 (CC BY) | FULL for abstract, data section, Table 4 (PDF text extracted locally); other sections read via extraction only | Claims and gaps in `docs/replication_spec.md` |

## Closest prior work found so far

| Paper | Identified from | Read level | What it appears to show | Overlap with our candidate gaps |
|---|---|---|---|---|
| Berhili, Chaieb, Benabdellah, "How evaluation protocol choices inflate intrusion detection accuracy: A three-dataset systematic study", Computers & Security 173, art. 105218 (issue date 2027-02 per Crossref), doi:10.1016/j.cose.2026.105218 (ScienceDirect page S0167404826003949) | Crossref (bibliographic record verified); web-search summary | **SNIPPET** (ScienceDirect refused automated access, 403; Crossref has no abstract; not open access) | Search summary says: Keras `validation_split` on an unshuffled training tail inflates accuracy by 10.46 pp on UNSW-NB15 (19.52 pp NSL-KDD, 0.01 pp CIC-IDS2017); seed choice up to 0.72 pp; preprocessing leakage no measurable effect | **High** for G1 (protocol/leakage). Must be read in full before we claim anything about protocol inflation. Needs institutional access or the authors' copy |
| J. R. Campos, "An Empirical Evaluation of Validation Practices for Machine Learning-Based Network Intrusion Detection", arXiv:2611.36399v1 [cs.CR], 26 Nov 2026 (preprint, not peer reviewed; practical experience report) | arXiv PDF (265 KB), text extracted locally | **FULL TEXT** (read abstract, method, UNSW-NB15 results, conclusions; tables/figures not inspected visually) | Reproduces prior studies with 70/30 splits, then re-evaluates under experiment-wise leave-one-out CV (ELOOCV: each attack campaign is an atomic unit). On the full 2.5M-row UNSW-NB15, RF F1 under 70/30 = 0.983 binary / 0.872 multiclass; under ELOOCV (max depth 7) balanced accuracy fell from 99.3% (binary) to 38.2% (multiclass) for RF and 96.9% to 25.4% for XGBoost. Removed `ct_state_ttl`, `is_ftp_login`, `ct_ftp_cmd` as redundant/leakage-prone. Classes with <1% of samples are hard. Cross-dataset transfer is weak. No code or data link found in the text | **High** for G1 and G2. Uses the **full 2.5M set, not the official 175,341/82,332 partition**, and a different split concept (campaign-level), so our official-partition duplicate counts and multi-seed paired design are not duplicated. Does not replicate Mohale & Obagbuwa |
| "Leakage-free evaluation of residual graph convolutional networks for network intrusion detection", arXiv:2611.04660 | web search | SNIPPET | Label-aware exact-duplicate removal dropped 69% of NF-UNSW-NB15-v2 flows (a different, NetFlow-format version of the data) | Medium for G1; different dataset version, so numbers do not transfer |
| M. Sarhan, S. Layeghy, M. Portmann, "Feature Analysis for Machine Learning-based IoT Intrusion Detection", arXiv:2108.12732v2 [cs.CR], 23 Nov 2022 (marked "Preprint submitted to Elsevier"; I did not find or verify a final published venue) | arXiv PDF (3.4 MB), text extracted locally | **FULL TEXT** for the UNSW-NB15 feature-ranking section and its conclusion; other datasets (CSE-CIC-IDS2018, ToN-IoT) not read in detail | On UNSW-NB15 (38 features in their version) the top-ranked features under chi-square, information gain and correlation were all TTL-based (`sttl`, `dttl`, `ct_state_ttl`); one TTL feature alone reaches AUC close to the full feature set (for RF, higher than the full set). Authors "cannot think of any plausible explanation" and say the more likely cause is testbed design, e.g. placement of attack and victim nodes (stated as a belief, not tested). They call it a "hidden label", remove the three TTL features for the rest of the paper, and note that earlier papers report `sttl` as most relevant | **Very high** for G3: the TTL shortcut was reported in 2021/2022. Our G3 cannot be novel as "TTL features dominate". It could only add: whether the target paper's specific XAI conclusion changes when TTL features are removed, across seeds and model families, with a noise control |
| Mohale & Obagbuwa 2025 (target paper) | — | see above | Names `sttl` the most influential feature and suggests attackers may manipulate TTL (inference, untested) | The claim G3 would test |
| Moustafa & Slay 2015 (MilCIS) and 2016 (Inf. Security J.) | UNSW official page | NOT READ | Dataset papers; required citations | Background |
| Several GitHub repositories (e.g. leakage-aware IDS projects, IDS-Benchmark) | web search | SNIPPET, not peer reviewed | Report ~10% of official test rows exactly in train; ~42% of train rows duplicated; dedup alone left FPR near 26% on the official split in one project, i.e. shift rather than duplicates | Not citable as evidence; useful only as leads to check against our own counts |

## What exists (mixed read levels — see table; the Computers & Security paper is still SNIPPET level)

- Duplicate/leakage problems in UNSW-NB15 are already reported by several sources; our own counts (74,072 train and 28,380 test exact duplicates; 8,245 test rows identical to a train row; corrected 2026-12-20, see `docs/LOG.md`) are first-hand and can be cited as ours.
- Protocol inflation from validation-split choices has a 2026 journal study.
- TTL features (`sttl`, `dttl`, `ct_state_ttl`) dominating UNSW-NB15 predictions, with a single TTL feature nearly matching the full feature set, was reported by Sarhan et al. (arXiv:2108.12732; read in full). Their cause is a stated belief about testbed design, not a tested result.
- Campaign-level (ELOOCV) evaluation on the full 2.5M-row UNSW-NB15 shows large drops from 70/30 splits, especially multiclass (arXiv:2611.36399; read in full, preprint).

## What may be left (hypotheses, to be tested against full reads)

- A multi-seed, paired-difference replication of a *specific* recent paper (the target) with its stated claims checked row by row — no source found that does this for Mohale & Obagbuwa.
- Whether the target paper's `sttl` conclusion survives removal of TTL features across several model families with an across-seed noise control (G3). This is narrower than "TTL is a shortcut", which is already published.
- Official-partition (175,341/82,332) duplicate and leakage effects with multi-seed paired differences (G1); the 2026 preprint above uses the full set and campaign-level splits.

## What we must NOT claim

- That we are the first to find duplicates or leakage in UNSW-NB15.
- That protocol choices inflate UNSW-NB15 scores by any specific amount, citing the Computers & Security paper, until it is read in full.
- That we discovered the TTL shortcut: Sarhan et al. reported it first.
- That `sttl` dominance is a testbed artefact. Sarhan et al. only state this as their more likely explanation; nobody has tested it, and neither have we unless an experiment does.
- That campaign-level splits explain the official-partition gap: the preprint uses a different version of the data.
- Any claim that the official split yields higher or lower scores than a cleaned split from other people's numbers: the sources disagree and use different protocols.

## Next reading steps

1. The Computers & Security paper cannot be obtained (user confirmed 2026-12-11: no access). It stays at SNIPPET level; the final paper must say it was known only through a secondary summary and must not quote its numbers as verified. Optional: email the authors for a copy.
2. ~~Read arXiv:2611.36399 and arXiv:2108.12732 in full~~ done 2026-12-11. Still to read in full: arXiv:2611.04660.
3. Re-search after the gap is chosen, using Crossref and arXiv APIs (Semantic Scholar rate-limited us on 2026-12-11).

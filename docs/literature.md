# Literature note (DRAFT, started 2026-12-11)

**Read levels:** FULL = read the text; ABSTRACT = read the abstract; SNIPPET = only a
search-engine summary of the paper (NOT sufficient to cite a claim in the paper;
must be upgraded first); NOT READ = found the record only.
Nothing below is at FULL level except the target paper.

## Target paper (replication)

| Paper | Read level | Notes |
|---|---|---|
| Mohale & Obagbuwa 2025, Front. Comput. Sci. 7:1520741, doi:10.3389/fcomp.2025.1520741 (CC BY) | FULL for abstract, data section, Table 4 (PDF text extracted locally); other sections read via extraction only | Claims and gaps in `docs/replication_spec.md` |

## Closest prior work found so far

| Paper | Identified from | Read level | What it appears to show | Overlap with our candidate gaps |
|---|---|---|---|---|
| Berhili, Chaieb, Benabdellah, "How evaluation protocol choices inflate intrusion detection accuracy: A three-dataset systematic study", Computers & Security 173, art. 105218 (issue date 2027-02 per Crossref), doi:10.1016/j.cose.2026.105218 (ScienceDirect page S0167404826003949) | Crossref (bibliographic record verified); web-search summary | **SNIPPET** (ScienceDirect refused automated access, 403; Crossref has no abstract; not open access) | Search summary says: Keras `validation_split` on an unshuffled training tail inflates accuracy by 10.46 pp on UNSW-NB15 (19.52 pp NSL-KDD, 0.01 pp CIC-IDS2017); seed choice up to 0.72 pp; preprocessing leakage no measurable effect | **High** for G1 (protocol/leakage). Must be read in full before we claim anything about protocol inflation. Needs institutional access or the authors' copy |
| "An Empirical Evaluation of Validation Practices for Machine Learning-Based Network Intrusion Detection", arXiv:2611.36399 | web search | NOT READ | Title only | Possibly high for G1 — read next |
| "Leakage-free evaluation of residual graph convolutional networks for network intrusion detection", arXiv:2611.04660 | web search | SNIPPET | Label-aware exact-duplicate removal dropped 69% of NF-UNSW-NB15-v2 flows (a different, NetFlow-format version of the data) | Medium for G1; different dataset version, so numbers do not transfer |
| "Feature Analysis for Machine Learning-based IoT Intrusion Detection", arXiv:2108.12732 | web search | SNIPPET | Top-ranked UNSW-NB15 features under three selection methods were all TTL-based (`sttl`, `dttl`, `ct_state_ttl`); authors then removed them for further analysis | **High** for G3 (TTL dependence). Cause of the dominance not established in the snippet |
| Mohale & Obagbuwa 2025 (target paper) | — | see above | Names `sttl` the most influential feature and suggests attackers may manipulate TTL (inference, untested) | The claim G3 would test |
| Moustafa & Slay 2015 (MilCIS) and 2016 (Inf. Security J.) | UNSW official page | NOT READ | Dataset papers; required citations | Background |
| Several GitHub repositories (e.g. leakage-aware IDS projects, IDS-Benchmark) | web search | SNIPPET, not peer reviewed | Report ~10% of official test rows exactly in train; ~42% of train rows duplicated; dedup alone left FPR near 26% on the official split in one project, i.e. shift rather than duplicates | Not citable as evidence; useful only as leads to check against our own counts |

## What exists (so far, at SNIPPET level — to be upgraded)

- Duplicate/leakage problems in UNSW-NB15 are already reported by several sources; our own counts (67,601 train and 26,387 test exact duplicates; 940 test rows identical to a train row) are first-hand and can be cited as ours.
- Protocol inflation from validation-split choices has a 2026 journal study.
- TTL features dominating UNSW-NB15 importance rankings has at least one earlier analysis (arXiv:2108.12732).

## What may be left (hypotheses, to be tested against full reads)

- A multi-seed, paired-difference replication of a *specific* recent paper (the target) with its stated claims checked row by row — no source found that does this for Mohale & Obagbuwa.
- Whether the target paper's `sttl` conclusion survives removal of TTL features across several model families with an across-seed noise control (G3).

## What we must NOT claim

- That we are the first to find duplicates or leakage in UNSW-NB15.
- That protocol choices inflate UNSW-NB15 scores by any specific amount, citing the Computers & Security paper, until it is read in full.
- That `sttl` dominance is a testbed artefact. The evidence found only shows TTL features dominate rankings; cause is unestablished.
- Any claim that the official split yields higher or lower scores than a cleaned split from other people's numbers: the sources disagree and use different protocols.

## Next reading steps

1. Obtain the Computers & Security paper in full (institutional access via the university library, or ask the authors). Until then label it "partially read / abstract-level via secondary summary".
2. Read arXiv:2611.36399, arXiv:2611.04660 and arXiv:2108.12732 in full (open access) with `pdftotext`.
3. Re-search after the gap is chosen, using Crossref and arXiv APIs (Semantic Scholar rate-limited us on 2026-12-11).

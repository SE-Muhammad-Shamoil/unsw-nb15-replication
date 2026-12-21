# Hypothesis verdicts (NON-CONFIRMATORY DRY RUN on development predictions)

Mechanical output of `scripts/p2_tables.py`. Every test is listed, supported or not; Holm-adjusted p values and intervals (primary family m = 15, ablation family m = 5, per protocol). A verdict is a test against the pre-stated practical margin, not a claim about real networks.


## Protocol A

- **H1:B1:BG** [primary] BHBr(B4) - BHBr(B1) on BG < -2.5 points: **INSUFFICIENT DATA** (estimate -0.675, adjusted interval [nan, nan], margin -0.025, Holm p nan). safety gate (BHBr(B4) <= 2.5% and BFL(B4) <= 5% on BG and NZ): NOT MET; BG 0.050/0.156, NZ nan/nan
- **H1:B2:BG** [primary] BHBr(B4) - BHBr(B2) on BG < -2.5 points: **INSUFFICIENT DATA** (estimate -0.925, adjusted interval [nan, nan], margin -0.025, Holm p nan). safety gate (BHBr(B4) <= 2.5% and BFL(B4) <= 5% on BG and NZ): NOT MET; BG 0.050/0.156, NZ nan/nan
- **H1:B3:BG** [primary] BHBr(B4) - BHBr(B3) on BG < -2.5 points: **INSUFFICIENT DATA** (estimate 0.0375, adjusted interval [nan, nan], margin -0.025, Holm p nan). safety gate (BHBr(B4) <= 2.5% and BFL(B4) <= 5% on BG and NZ): NOT MET; BG 0.050/0.156, NZ nan/nan
- **H1:B1:NZ** [primary] BHBr(B4) - BHBr(B1) on NZ < -2.5 points: **INSUFFICIENT DATA** (estimate nan, adjusted interval [nan, nan], margin -0.025, Holm p nan). safety gate (BHBr(B4) <= 2.5% and BFL(B4) <= 5% on BG and NZ): NOT MET; BG 0.050/0.156, NZ nan/nan
- **H1:B2:NZ** [primary] BHBr(B4) - BHBr(B2) on NZ < -2.5 points: **INSUFFICIENT DATA** (estimate nan, adjusted interval [nan, nan], margin -0.025, Holm p nan). safety gate (BHBr(B4) <= 2.5% and BFL(B4) <= 5% on BG and NZ): NOT MET; BG 0.050/0.156, NZ nan/nan
- **H1:B3:NZ** [primary] BHBr(B4) - BHBr(B3) on NZ < -2.5 points: **INSUFFICIENT DATA** (estimate nan, adjusted interval [nan, nan], margin -0.025, Holm p nan). safety gate (BHBr(B4) <= 2.5% and BFL(B4) <= 5% on BG and NZ): NOT MET; BG 0.050/0.156, NZ nan/nan
- **H2:containment:B30** [primary] containment rate (TTC_eff) of B4 on B30 >= 95% (exact one-sided): **NOT SUPPORTED** (estimate 1, adjusted interval [0.3424, 1], margin 0.95, Holm p 1). 2/2 episodes contained
- **H2:leakage:B30** [primary] leakage(B4) - leakage(B2) on B30 < +10 points (non-inferiority): **INSUFFICIENT DATA** (estimate 0.1333, adjusted interval [nan, nan], margin 0.1, Holm p nan). 
- **H3:B1:MIX** [primary] relative reduction of scalar cost (lambda 10) of B4 vs B1 on MIX > 10%: **INSUFFICIENT DATA** (estimate nan, adjusted interval [nan, nan], margin 0.1, Holm p nan). 
- **H3:B2:MIX** [primary] relative reduction of scalar cost (lambda 10) of B4 vs B2 on MIX > 10%: **INSUFFICIENT DATA** (estimate nan, adjusted interval [nan, nan], margin 0.1, Holm p nan). 
- **H3:B3:MIX** [primary] relative reduction of scalar cost (lambda 10) of B4 vs B3 on MIX > 10%: **INSUFFICIENT DATA** (estimate nan, adjusted interval [nan, nan], margin 0.1, Holm p nan). 
- **H5:E3** [primary] RL(B4) - RL(A6) on E3 < -5 points (repeat memory and probation): **INSUFFICIENT DATA** (estimate -0.8262, adjusted interval [nan, nan], margin -5.0, Holm p nan). 
- **H6:R-static** [primary] nDCG@3(ours) - nDCG@3(R-static) > +0.05: **INSUFFICIENT DATA** (estimate 0.7209, adjusted interval [nan, nan], margin 0.05, Holm p nan). harmful top-1 of R-ours = 0.000 (rule: <= 0.02: met; the verdict below is the nDCG margin test only, the rule needs both)
- **H6:R-type** [primary] nDCG@3(ours) - nDCG@3(R-type) > +0.05: **INSUFFICIENT DATA** (estimate 0.7954, adjusted interval [nan, nan], margin 0.05, Holm p nan). harmful top-1 of R-ours = 0.000 (rule: <= 0.02: met; the verdict below is the nDCG margin test only, the rule needs both)
- **H7:MIX** [primary] median I/F of B4 on MIX <= 0.25 (sign test): **INSUFFICIENT DATA** (estimate nan, adjusted interval [nan, nan], margin 0.5, Holm p nan). 
- **A1:BG** [ablation] BHBr(A1 no ratio rules) - BHBr(B4) on BG > +2.5 points: **INSUFFICIENT DATA** (estimate 0.225, adjusted interval [nan, nan], margin 0.025, Holm p nan). 
- **A2:BG** [ablation] best vs worst band variant differ by >= 5% on scalar cost (lambda 10) on BG: **INSUFFICIENT DATA** (estimate 0.1671, adjusted interval [nan, nan], margin 0.05, Holm p nan). 
- **A3:SP_V5_R10** [ablation] victims blocked rise when the validation gate is removed (A3 - B4 > 0) on SP_V5_R10: **INSUFFICIENT DATA** (estimate 4.5, adjusted interval [nan, nan], margin 0.0, Holm p nan). 
- **A5** [ablation] modelled-analyst minutes per incident rise by >= 1 without the recommender (R-static - R-ours): **INSUFFICIENT DATA** (estimate 18.98, adjusted interval [nan, nan], margin 1.0, Holm p nan). 
- **A6:E3** [ablation] RL(A6) - RL(B4) on E3 > +5 points: **INSUFFICIENT DATA** (estimate 0.8262, adjusted interval [nan, nan], margin 5.0, Holm p nan). 

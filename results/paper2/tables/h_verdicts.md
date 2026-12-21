# Hypothesis verdicts (confirmatory (protocol A primary))

Mechanical output of `scripts/p2_tables.py`. Every test is listed, supported or not; Holm-adjusted p values and intervals (primary family m = 15, ablation family m = 5, per protocol). A verdict is a test against the pre-stated practical margin, not a claim about real networks.


## Protocol A

- **H1:B1:BG** [primary] BHBr(B4) - BHBr(B1) on BG < -2.5 points: **SUPPORTED** (estimate -0.7771, adjusted interval [-0.8015, -0.7526], margin -0.025, Holm p 3e-15). safety gate (BHBr(B4) <= 2.5% and BFL(B4) <= 5% on BG and NZ): NOT MET; BG 0.111/0.155, NZ 0.134/0.254
- **H1:B2:BG** [primary] BHBr(B4) - BHBr(B2) on BG < -2.5 points: **SUPPORTED** (estimate -0.8771, adjusted interval [-0.8937, -0.8605], margin -0.025, Holm p 3.88e-17). safety gate (BHBr(B4) <= 2.5% and BFL(B4) <= 5% on BG and NZ): NOT MET; BG 0.111/0.155, NZ 0.134/0.254
- **H1:B3:BG** [primary] BHBr(B4) - BHBr(B3) on BG < -2.5 points: **NOT SUPPORTED** (estimate -0.00475, adjusted interval [-0.01797, 0.008468], margin -0.025, Holm p 1). safety gate (BHBr(B4) <= 2.5% and BFL(B4) <= 5% on BG and NZ): NOT MET; BG 0.111/0.155, NZ 0.134/0.254
- **H1:B1:NZ** [primary] BHBr(B4) - BHBr(B1) on NZ < -2.5 points: **SUPPORTED** (estimate -0.7655, adjusted interval [-0.7837, -0.7472], margin -0.025, Holm p 2.9e-16). safety gate (BHBr(B4) <= 2.5% and BFL(B4) <= 5% on BG and NZ): NOT MET; BG 0.111/0.155, NZ 0.134/0.254
- **H1:B2:NZ** [primary] BHBr(B4) - BHBr(B2) on NZ < -2.5 points: **SUPPORTED** (estimate -0.8542, adjusted interval [-0.8624, -0.846], margin -0.025, Holm p 1.01e-19). safety gate (BHBr(B4) <= 2.5% and BFL(B4) <= 5% on BG and NZ): NOT MET; BG 0.111/0.155, NZ 0.134/0.254
- **H1:B3:NZ** [primary] BHBr(B4) - BHBr(B3) on NZ < -2.5 points: **SUPPORTED** (estimate -0.1087, adjusted interval [-0.1163, -0.1011], margin -0.025, Holm p 2.79e-11). safety gate (BHBr(B4) <= 2.5% and BFL(B4) <= 5% on BG and NZ): NOT MET; BG 0.111/0.155, NZ 0.134/0.254
- **H2:containment:B30** [primary] containment rate (TTC_eff) of B4 on B30 >= 95% (exact one-sided): **SUPPORTED** (estimate 1, adjusted interval [0.9924, 1], margin 0.95, Holm p 3.64e-11). 500/500 episodes contained
- **H2:leakage:B30** [primary] leakage(B4) - leakage(B2) on B30 < +10 points (non-inferiority): **NOT SUPPORTED** (estimate 0.1169, adjusted interval [0.1131, 0.1208], margin 0.1, Holm p 1). 
- **H3:B1:MIX** [primary] relative reduction of scalar cost (lambda 10) of B4 vs B1 on MIX > 10%: **SUPPORTED** (estimate 0.9519, adjusted interval [0.9453, 0.9585], margin 0.1, Holm p 1.25e-20). 
- **H3:B2:MIX** [primary] relative reduction of scalar cost (lambda 10) of B4 vs B2 on MIX > 10%: **SUPPORTED** (estimate 0.9693, adjusted interval [0.9644, 0.9742], margin 0.1, Holm p 8.23e-22). 
- **H3:B3:MIX** [primary] relative reduction of scalar cost (lambda 10) of B4 vs B3 on MIX > 10%: **SUPPORTED** (estimate 0.4051, adjusted interval [0.3241, 0.4861], margin 0.1, Holm p 2.39e-07). 
- **H5:E3** [primary] RL(B4) - RL(A6) on E3 < -5 points (repeat memory and probation): **NOT SUPPORTED** (estimate -1.591, adjusted interval [-1.772, -1.41], margin -5.0, Holm p 1). 
- **H6:R-static** [primary] nDCG@3(ours) - nDCG@3(R-static) > +0.05: **SUPPORTED** (estimate 0.6485, adjusted interval [0.6449, 0.652], margin 0.05, Holm p 1.12e-21). harmful top-1 of R-ours = 0.007 (rule: <= 0.02: met; the verdict below is the nDCG margin test only, the rule needs both)
- **H6:R-type** [primary] nDCG@3(ours) - nDCG@3(R-type) > +0.05: **SUPPORTED** (estimate 0.7089, adjusted interval [0.7064, 0.7115], margin 0.05, Holm p 2.69e-23). harmful top-1 of R-ours = 0.007 (rule: <= 0.02: met; the verdict below is the nDCG margin test only, the rule needs both)
- **H7:MIX** [primary] median I/F of B4 on MIX <= 0.25 (sign test): **SUPPORTED** (estimate 1, adjusted interval [0.9924, 1], margin 0.5, Holm p 4.58e-150). median 0.009
- **A1:BG** [ablation] BHBr(A1 no ratio rules) - BHBr(B4) on BG > +2.5 points: **SUPPORTED** (estimate 0.1393, adjusted interval [0.1266, 0.152], margin 0.025, Holm p 4.54e-10). 
- **A2:BG** [ablation] best vs worst band variant differ by >= 5% on scalar cost (lambda 10) on BG: **SUPPORTED** (estimate 0.3579, adjusted interval [0.2774, 0.4385], margin 0.05, Holm p 5.72e-07). 
- **A3:SP_V5_R10** [ablation] victims blocked rise when the validation gate is removed (A3 - B4 > 0) on SP_V5_R10: **SUPPORTED** (estimate 2.858, adjusted interval [2.748, 2.968], margin 0.0, Holm p 4.74e-14). 
- **A5** [ablation] modelled-analyst minutes per incident rise by >= 1 without the recommender (R-static - R-ours): **SUPPORTED** (estimate 17.13, adjusted interval [17.08, 17.18], margin 1.0, Holm p 1.01e-23). 
- **A6:E3** [ablation] RL(A6) - RL(B4) on E3 > +5 points: **NOT SUPPORTED** (estimate 1.591, adjusted interval [1.443, 1.74], margin 5.0, Holm p 1). 

## Protocol B

- **H1:B1:BG** [primary] BHBr(B4) - BHBr(B1) on BG < -2.5 points: **SUPPORTED** (estimate -0.5645, adjusted interval [-0.6339, -0.4951], margin -0.025, Holm p 2.14e-10). safety gate (BHBr(B4) <= 2.5% and BFL(B4) <= 5% on BG and NZ): NOT MET; BG 0.006/0.088, NZ 0.019/0.189
- **H1:B2:BG** [primary] BHBr(B4) - BHBr(B2) on BG < -2.5 points: **SUPPORTED** (estimate -0.977, adjusted interval [-0.9814, -0.9725], margin -0.025, Holm p 1.03e-22). safety gate (BHBr(B4) <= 2.5% and BFL(B4) <= 5% on BG and NZ): NOT MET; BG 0.006/0.088, NZ 0.019/0.189
- **H1:B3:BG** [primary] BHBr(B4) - BHBr(B3) on BG < -2.5 points: **SUPPORTED** (estimate -0.09775, adjusted interval [-0.1056, -0.08986], margin -0.025, Holm p 6.97e-11). safety gate (BHBr(B4) <= 2.5% and BFL(B4) <= 5% on BG and NZ): NOT MET; BG 0.006/0.088, NZ 0.019/0.189
- **H1:B1:NZ** [primary] BHBr(B4) - BHBr(B1) on NZ < -2.5 points: **SUPPORTED** (estimate -0.6214, adjusted interval [-0.6823, -0.5605], margin -0.025, Holm p 5.45e-11). safety gate (BHBr(B4) <= 2.5% and BFL(B4) <= 5% on BG and NZ): NOT MET; BG 0.006/0.088, NZ 0.019/0.189
- **H1:B2:NZ** [primary] BHBr(B4) - BHBr(B2) on NZ < -2.5 points: **SUPPORTED** (estimate -0.9656, adjusted interval [-0.9711, -0.9601], margin -0.025, Holm p 6.87e-22). safety gate (BHBr(B4) <= 2.5% and BFL(B4) <= 5% on BG and NZ): NOT MET; BG 0.006/0.088, NZ 0.019/0.189
- **H1:B3:NZ** [primary] BHBr(B4) - BHBr(B3) on NZ < -2.5 points: **SUPPORTED** (estimate -0.213, adjusted interval [-0.2212, -0.2048], margin -0.025, Holm p 3.82e-14). safety gate (BHBr(B4) <= 2.5% and BFL(B4) <= 5% on BG and NZ): NOT MET; BG 0.006/0.088, NZ 0.019/0.189
- **H2:containment:B30** [primary] containment rate (TTC_eff) of B4 on B30 >= 95% (exact one-sided): **SUPPORTED** (estimate 1, adjusted interval [0.9924, 1], margin 0.95, Holm p 3.9e-11). 500/500 episodes contained
- **H2:leakage:B30** [primary] leakage(B4) - leakage(B2) on B30 < +10 points (non-inferiority): **NOT SUPPORTED** (estimate 0.1127, adjusted interval [0.1074, 0.118], margin 0.1, Holm p 1). 
- **H3:B1:MIX** [primary] relative reduction of scalar cost (lambda 10) of B4 vs B1 on MIX > 10%: **SUPPORTED** (estimate 0.9822, adjusted interval [0.9797, 0.9847], margin 0.1, Holm p 1.33e-24). 
- **H3:B2:MIX** [primary] relative reduction of scalar cost (lambda 10) of B4 vs B2 on MIX > 10%: **SUPPORTED** (estimate 0.9952, adjusted interval [0.9947, 0.9957], margin 0.1, Holm p 6.83e-31). 
- **H3:B3:MIX** [primary] relative reduction of scalar cost (lambda 10) of B4 vs B3 on MIX > 10%: **SUPPORTED** (estimate 0.8985, adjusted interval [0.8853, 0.9117], margin 0.1, Holm p 7.35e-18). 
- **H5:E3** [primary] RL(B4) - RL(A6) on E3 < -5 points (repeat memory and probation): **INSUFFICIENT DATA** (estimate nan, adjusted interval [nan, nan], margin -5.0, Holm p nan). 
- **H6:R-static** [primary] nDCG@3(ours) - nDCG@3(R-static) > +0.05: **SUPPORTED** (estimate 0.7062, adjusted interval [0.7049, 0.7076], margin 0.05, Holm p 8.46e-26). harmful top-1 of R-ours = 0.000 (rule: <= 0.02: met; the verdict below is the nDCG margin test only, the rule needs both)
- **H6:R-type** [primary] nDCG@3(ours) - nDCG@3(R-type) > +0.05: **SUPPORTED** (estimate 0.743, adjusted interval [0.7403, 0.7456], margin 0.05, Holm p 1.98e-23). harmful top-1 of R-ours = 0.000 (rule: <= 0.02: met; the verdict below is the nDCG margin test only, the rule needs both)
- **H7:MIX** [primary] median I/F of B4 on MIX <= 0.25 (sign test): **SUPPORTED** (estimate 1, adjusted interval [0.9924, 1], margin 0.5, Holm p 4.58e-150). median 0.011
- **A1:BG** [ablation] BHBr(A1 no ratio rules) - BHBr(B4) on BG > +2.5 points: **INSUFFICIENT DATA** (estimate nan, adjusted interval [nan, nan], margin 0.025, Holm p nan). 
- **A2:BG** [ablation] best vs worst band variant differ by >= 5% on scalar cost (lambda 10) on BG: **INSUFFICIENT DATA** (estimate nan, adjusted interval [nan, nan], margin 0.05, Holm p nan). 
- **A3:SP_V5_R10** [ablation] victims blocked rise when the validation gate is removed (A3 - B4 > 0) on SP_V5_R10: **INSUFFICIENT DATA** (estimate nan, adjusted interval [nan, nan], margin 0.0, Holm p nan). 
- **A5** [ablation] modelled-analyst minutes per incident rise by >= 1 without the recommender (R-static - R-ours): **SUPPORTED** (estimate 18.25, adjusted interval [18.21, 18.29], margin 1.0, Holm p 4.68e-25). 
- **A6:E3** [ablation] RL(A6) - RL(B4) on E3 > +5 points: **INSUFFICIENT DATA** (estimate nan, adjusted interval [nan, nan], margin 5.0, Holm p nan). 

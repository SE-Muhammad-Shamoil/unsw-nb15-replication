# Hypothesis verdicts (confirmatory (protocol A primary))

Mechanical output of `scripts/p2_tables.py`. Every test is listed, supported or not; Holm-adjusted p values and intervals (primary family m = 15, ablation family m = 5, per protocol). A verdict is a test against the pre-stated practical margin, not a claim about real networks.


## Protocol A

- **H1:B1:BG** [primary] BHBr(B4) - BHBr(B1) on BG < -2.5 points: **SUPPORTED** (estimate -0.7741, adjusted interval [-0.8075, -0.7408], margin -0.025, Holm p 5.15e-14). safety gate (BHBr(B4) <= 2.5% and BFL(B4) <= 5% on BG and NZ): NOT MET; BG 0.112/0.154, NZ 0.131/0.253
- **H1:B2:BG** [primary] BHBr(B4) - BHBr(B2) on BG < -2.5 points: **SUPPORTED** (estimate -0.8766, adjusted interval [-0.8976, -0.8556], margin -0.025, Holm p 3.3e-16). safety gate (BHBr(B4) <= 2.5% and BFL(B4) <= 5% on BG and NZ): NOT MET; BG 0.112/0.154, NZ 0.131/0.253
- **H1:B3:BG** [primary] BHBr(B4) - BHBr(B3) on BG < -2.5 points: **NOT SUPPORTED** (estimate -0.003375, adjusted interval [-0.02448, 0.01773], margin -0.025, Holm p 1). safety gate (BHBr(B4) <= 2.5% and BFL(B4) <= 5% on BG and NZ): NOT MET; BG 0.112/0.154, NZ 0.131/0.253
- **H1:B1:NZ** [primary] BHBr(B4) - BHBr(B1) on NZ < -2.5 points: **SUPPORTED** (estimate -0.7674, adjusted interval [-0.7926, -0.7421], margin -0.025, Holm p 5.22e-15). safety gate (BHBr(B4) <= 2.5% and BFL(B4) <= 5% on BG and NZ): NOT MET; BG 0.112/0.154, NZ 0.131/0.253
- **H1:B2:NZ** [primary] BHBr(B4) - BHBr(B2) on NZ < -2.5 points: **SUPPORTED** (estimate -0.8564, adjusted interval [-0.8668, -0.846], margin -0.025, Holm p 7.94e-19). safety gate (BHBr(B4) <= 2.5% and BFL(B4) <= 5% on BG and NZ): NOT MET; BG 0.112/0.154, NZ 0.131/0.253
- **H1:B3:NZ** [primary] BHBr(B4) - BHBr(B3) on NZ < -2.5 points: **SUPPORTED** (estimate -0.1089, adjusted interval [-0.1223, -0.09546], margin -0.025, Holm p 4.17e-09). safety gate (BHBr(B4) <= 2.5% and BFL(B4) <= 5% on BG and NZ): NOT MET; BG 0.112/0.154, NZ 0.131/0.253
- **H2:containment:B30** [primary] containment rate (TTC_eff) of B4 on B30 >= 95% (exact one-sided): **SUPPORTED** (estimate 1, adjusted interval [0.9812, 1], margin 0.95, Holm p 0.00014). 200/200 episodes contained
- **H2:leakage:B30** [primary] leakage(B4) - leakage(B2) on B30 < +10 points (non-inferiority): **NOT SUPPORTED** (estimate 0.1172, adjusted interval [0.1135, 0.1208], margin 0.1, Holm p 1). 
- **H3:B1:MIX** [primary] relative reduction of scalar cost (lambda 10) of B4 vs B1 on MIX > 10%: **SUPPORTED** (estimate 0.9496, adjusted interval [0.9417, 0.9574], margin 0.1, Holm p 5.95e-20). 
- **H3:B2:MIX** [primary] relative reduction of scalar cost (lambda 10) of B4 vs B2 on MIX > 10%: **SUPPORTED** (estimate 0.9679, adjusted interval [0.962, 0.9738], margin 0.1, Holm p 4.52e-21). 
- **H3:B3:MIX** [primary] relative reduction of scalar cost (lambda 10) of B4 vs B3 on MIX > 10%: **SUPPORTED** (estimate 0.3782, adjusted interval [0.2386, 0.5178], margin 0.1, Holm p 6.25e-05). 
- **H5:E3** [primary] RL(B4) - RL(A6) on E3 < -5 points (repeat memory and probation): **NOT SUPPORTED** (estimate -1.641, adjusted interval [-1.917, -1.364], margin -5.0, Holm p 1). 
- **H6:R-static** [primary] nDCG@3(ours) - nDCG@3(R-static) > +0.05: **SUPPORTED** (estimate 0.6485, adjusted interval [0.644, 0.653], margin 0.05, Holm p 1.04e-20). harmful top-1 of R-ours = 0.007 (rule: <= 0.02: met; the verdict below is the nDCG margin test only, the rule needs both)
- **H6:R-type** [primary] nDCG@3(ours) - nDCG@3(R-type) > +0.05: **SUPPORTED** (estimate 0.7089, adjusted interval [0.7059, 0.712], margin 0.05, Holm p 1.39e-22). harmful top-1 of R-ours = 0.007 (rule: <= 0.02: met; the verdict below is the nDCG margin test only, the rule needs both)
- **H7:MIX** [primary] median I/F of B4 on MIX <= 0.25 (sign test): **SUPPORTED** (estimate 1, adjusted interval [0.9812, 1], margin 0.5, Holm p 9.33e-60). median 0.009
- **A1:BG** [ablation] BHBr(A1 no ratio rules) - BHBr(B4) on BG > +2.5 points: **SUPPORTED** (estimate 0.1384, adjusted interval [0.1234, 0.1533], margin 0.025, Holm p 2.12e-09). 
- **A2:BG** [ablation] best vs worst band variant differ by >= 5% on scalar cost (lambda 10) on BG: **SUPPORTED** (estimate 0.3536, adjusted interval [0.2556, 0.4516], margin 0.05, Holm p 3.4e-06). 
- **A3:SP_V5_R10** [ablation] victims blocked rise when the validation gate is removed (A3 - B4 > 0) on SP_V5_R10: **SUPPORTED** (estimate 2.995, adjusted interval [2.778, 3.212], margin 0.0, Holm p 1.38e-11). 
- **A5** [ablation] modelled-analyst minutes per incident rise by >= 1 without the recommender (R-static - R-ours): **SUPPORTED** (estimate 17.16, adjusted interval [17.11, 17.21], margin 1.0, Holm p 1.16e-23). 
- **A6:E3** [ablation] RL(A6) - RL(B4) on E3 > +5 points: **NOT SUPPORTED** (estimate 1.641, adjusted interval [1.413, 1.868], margin 5.0, Holm p 1). 

## Protocol B

- **H1:B1:BG** [primary] BHBr(B4) - BHBr(B1) on BG < -2.5 points: **SUPPORTED** (estimate -0.5618, adjusted interval [-0.626, -0.4975], margin -0.025, Holm p 2.25e-10). safety gate (BHBr(B4) <= 2.5% and BFL(B4) <= 5% on BG and NZ): NOT MET; BG 0.007/0.088, NZ 0.020/0.189
- **H1:B2:BG** [primary] BHBr(B4) - BHBr(B2) on BG < -2.5 points: **SUPPORTED** (estimate -0.9764, adjusted interval [-0.9817, -0.971], margin -0.025, Holm p 5.71e-22). safety gate (BHBr(B4) <= 2.5% and BFL(B4) <= 5% on BG and NZ): NOT MET; BG 0.007/0.088, NZ 0.020/0.189
- **H1:B3:BG** [primary] BHBr(B4) - BHBr(B3) on BG < -2.5 points: **SUPPORTED** (estimate -0.09688, adjusted interval [-0.1035, -0.09023], margin -0.025, Holm p 2.78e-11). safety gate (BHBr(B4) <= 2.5% and BFL(B4) <= 5% on BG and NZ): NOT MET; BG 0.007/0.088, NZ 0.020/0.189
- **H1:B1:NZ** [primary] BHBr(B4) - BHBr(B1) on NZ < -2.5 points: **SUPPORTED** (estimate -0.6205, adjusted interval [-0.6926, -0.5484], margin -0.025, Holm p 2.25e-10). safety gate (BHBr(B4) <= 2.5% and BFL(B4) <= 5% on BG and NZ): NOT MET; BG 0.007/0.088, NZ 0.020/0.189
- **H1:B2:NZ** [primary] BHBr(B4) - BHBr(B2) on NZ < -2.5 points: **SUPPORTED** (estimate -0.9659, adjusted interval [-0.9758, -0.956], margin -0.025, Holm p 1.44e-19). safety gate (BHBr(B4) <= 2.5% and BFL(B4) <= 5% on BG and NZ): NOT MET; BG 0.007/0.088, NZ 0.020/0.189
- **H1:B3:NZ** [primary] BHBr(B4) - BHBr(B3) on NZ < -2.5 points: **SUPPORTED** (estimate -0.2118, adjusted interval [-0.2254, -0.1981], margin -0.025, Holm p 3.97e-12). safety gate (BHBr(B4) <= 2.5% and BFL(B4) <= 5% on BG and NZ): NOT MET; BG 0.007/0.088, NZ 0.020/0.189
- **H2:containment:B30** [primary] containment rate (TTC_eff) of B4 on B30 >= 95% (exact one-sided): **SUPPORTED** (estimate 1, adjusted interval [0.9812, 1], margin 0.95, Holm p 7.51e-05). 200/200 episodes contained
- **H2:leakage:B30** [primary] leakage(B4) - leakage(B2) on B30 < +10 points (non-inferiority): **NOT SUPPORTED** (estimate 0.1132, adjusted interval [0.1085, 0.1178], margin 0.1, Holm p 1). 
- **H3:B1:MIX** [primary] relative reduction of scalar cost (lambda 10) of B4 vs B1 on MIX > 10%: **SUPPORTED** (estimate 0.9823, adjusted interval [0.9795, 0.9851], margin 0.1, Holm p 4.19e-24). 
- **H3:B2:MIX** [primary] relative reduction of scalar cost (lambda 10) of B4 vs B2 on MIX > 10%: **SUPPORTED** (estimate 0.9952, adjusted interval [0.9944, 0.996], margin 0.1, Holm p 4.04e-29). 
- **H3:B3:MIX** [primary] relative reduction of scalar cost (lambda 10) of B4 vs B3 on MIX > 10%: **SUPPORTED** (estimate 0.8973, adjusted interval [0.8806, 0.914], margin 0.1, Holm p 6.29e-17). 
- **H5:E3** [primary] RL(B4) - RL(A6) on E3 < -5 points (repeat memory and probation): **INSUFFICIENT DATA** (estimate nan, adjusted interval [nan, nan], margin -5.0, Holm p nan). 
- **H6:R-static** [primary] nDCG@3(ours) - nDCG@3(R-static) > +0.05: **SUPPORTED** (estimate 0.7065, adjusted interval [0.7044, 0.7085], margin 0.05, Holm p 3.78e-24). harmful top-1 of R-ours = 0.000 (rule: <= 0.02: met; the verdict below is the nDCG margin test only, the rule needs both)
- **H6:R-type** [primary] nDCG@3(ours) - nDCG@3(R-type) > +0.05: **SUPPORTED** (estimate 0.743, adjusted interval [0.7402, 0.7457], margin 0.05, Holm p 2.85e-23). harmful top-1 of R-ours = 0.000 (rule: <= 0.02: met; the verdict below is the nDCG margin test only, the rule needs both)
- **H7:MIX** [primary] median I/F of B4 on MIX <= 0.25 (sign test): **SUPPORTED** (estimate 1, adjusted interval [0.9812, 1], margin 0.5, Holm p 9.33e-60). median 0.011
- **A1:BG** [ablation] BHBr(A1 no ratio rules) - BHBr(B4) on BG > +2.5 points: **INSUFFICIENT DATA** (estimate nan, adjusted interval [nan, nan], margin 0.025, Holm p nan). 
- **A2:BG** [ablation] best vs worst band variant differ by >= 5% on scalar cost (lambda 10) on BG: **INSUFFICIENT DATA** (estimate nan, adjusted interval [nan, nan], margin 0.05, Holm p nan). 
- **A3:SP_V5_R10** [ablation] victims blocked rise when the validation gate is removed (A3 - B4 > 0) on SP_V5_R10: **INSUFFICIENT DATA** (estimate nan, adjusted interval [nan, nan], margin 0.0, Holm p nan). 
- **A5** [ablation] modelled-analyst minutes per incident rise by >= 1 without the recommender (R-static - R-ours): **SUPPORTED** (estimate 18.25, adjusted interval [18.2, 18.31], margin 1.0, Holm p 1.68e-23). 
- **A6:E3** [ablation] RL(A6) - RL(B4) on E3 > +5 points: **INSUFFICIENT DATA** (estimate nan, adjusted interval [nan, nan], margin 5.0, Holm p nan). 

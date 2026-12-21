# Demo video narration (template)

Each `## scene-id` section is spoken by the offline Piper voice (nothing leaves the machine).
Numbers are written as `{{fact|format}}` and filled by `scripts/demo/build_video.py` at render time
from `results/paper1/tables`, `results/paper2/tables` and `results/replication` (never hard-code a number here).
Formats: `pct0` `pct1` (fraction to percent), `pts1` (fraction to percentage points), `dec2` `dec3`, `int`, `raw`.
HTML comments are not spoken. Order of scenes is fixed in `build_video.py`.

Rules: short plain sentences; negative results stated plainly; live capture is a limited pilot.

## s1_intro

An intrusion detector is only useful if you can trust its alarms and act on them safely. The base study we start from reports about {{base_acc|raw}} accuracy and a false-positive rate of {{base_fpr|raw}}, but when we re-ran it on the official test file, the same kind of model flagged {{repl_fpr_A|pct1}} of normal flows as attacks.

## s2_overview

This is Flowwatch, the website we built around the detector. The overview shows how a flow is handled: capture, score, explain, and respond. Every verdict comes with a probability and a reason. Responses are safe by default, and they can be undone.

## s2_try

On the Try a flow page, you can edit a connection and watch the verdict change. I start from a normal flow, then switch to a denial of service flow. The page gives a verdict, a probability, and a short explanation. Below that, a chart shows which fields pushed the score toward attack or toward normal. That is the why. Now I take an exploit flow and set the sender's time to live to thirty-one. The model calls it normal. That shows how much it leans on this one field, and our first paper tests exactly that as a stress case.

## s2_live

The Live page scores every flow as it arrives. It starts on sample traffic, so nothing is captured. I can also replay the dataset. The third source, This PC, is real capture. It asks for consent first, and says what it will read. I cancel here, so nothing is captured in this demo. Live capture was only a limited pilot, and both papers say so.

## s2_alerts

The Alerts page collects what the detector flagged. I can filter by status, by attack type, and by time. Opening an alert shows the verdict, the probability, and the fields behind it. An analyst can then confirm it or dismiss it.

## s2_prevention

The Prevention page shows what the system did on its own. It starts as a dry run, so actions are logged and not enforced. Each incident has a timeline, and the riskier steps wait as suggestions for an analyst. I approve one suggestion, still as a dry run, and then undo it. Every response can be undone, and every response ends on its own.

## s2_results

The Results page reads its numbers from the result files. The first table compares our replication with the base paper. Naive Bayes does not match, and the page says so. Further down are the improved pipeline, the results for each attack type, and whether the time to live claim holds.

## s2_method

The Method page explains the data and the method, with links to the dataset, the base paper, and the code.

## s3_stack

<!-- HUB CHECK before the final render: confirm the AWS instance is up and the Ansible runs (run 1 changed, run 2 unchanged) really happened; edit this scene if not. No IPs or console on screen. -->

Behind the website sits a small DevOps stack. Docker Compose starts the web server, the PHP gateway, and the Python scoring service together. Separate continuous integration workflows test the front end, the PHP backend, and the machine learning service. The system runs on one AWS server, behind a Security Group that opens only the ports it needs. An Ansible playbook sets it up: the first run changes the server, and the second run changes nothing. The address and the cloud console are not shown here.

## s3_ci

Every push runs automated checks on GitHub. The PHP backend workflow runs the linter, static analysis and unit tests. The front end workflow tests and builds the Angular app. The machine learning workflow runs the Python tests. And the end to end gate starts the whole Docker Compose stack and checks it through the real API, then publishes the site. These are the green runs on the main branch. Two earlier runs failed, once on a test that needed the dataset and once on a timing edge in the rate limit check, and both were fixed and are kept in the history.

## s4_paper1

Paper one is about a detector you can trust. We re-ran the base study with {{repl_seeds|int}} seeds. Accuracy is reproduced, at {{repl_acc_A|pct1}}. But on the official test file the false-positive rate is {{repl_fpr_A|pct1}}, not {{base_fpr|raw}}. We then add attack types, calibrated probabilities, a review band for unclear flows, and an explanation for each alert. Everything was frozen before the confirmatory runs, which use {{conf_seeds|int}} seeds on two protocols. Calibration lowers the expected calibration error from {{ece_raw_A|dec3}} to {{ece_cal_A|dec3}} on the official split. A compact set of ten features does as well as all forty-two, and beats random sets of ten by {{randomk|pts1}} points of macro F1. Several results go against us. The ten-class model gives {{fpr95_diff_pts|pts1}} points more false alarms, at the same recall, than a binary model. The review band makes more errors than simple max-probability abstention: {{band_err_A|pct1}} against {{maxprob_err_A|pct1}}. And when the time to live field is disturbed, the recall of the compact set falls to {{stress_recall_A|pct1}}. Live capture was only a limited pilot.

## s5_paper2

Paper two asks what should happen after an alert. A wrong block can take a real user offline, and forged traffic can turn a blocker into a weapon. So we built a ladder of reversible actions, evidence rules, a protected list, a limit on concurrent blocks, and a recommender for the analyst's next step. We tested it on generated streams, with {{p2_streams|int}} streams per cell and a frozen policy. The safety layer held: {{prot_viol|int}} protected host violations, and at most {{max_conc|int}} blocks at once. But the engine did not pass its own safety gate. On the shifted split it blocks {{bhbr_BG|pct1}} of benign hosts and loses {{bfl_BG|pct1}} of benign flows. It also leaks {{leak_pts|pts1}} points more attack flows than the plain threshold, so that claim is not supported. Of the primary tests on protocol A, {{p2_sup|int}} were supported and {{p2_not|int}} were not. The recommender beats a static order, {{ndcg_ours|dec2}} against {{ndcg_static|dec2}} on nDCG at three, but only against our own rubric. Live capture was a limited pilot.

## s5_live

The live capture was tested on one real computer. For about {{live_hours|dec1}} hours of ordinary use, the agent read only packet headers and we kept only counts. It scored {{live_flows|int}} flows. {{live_attack|pct0}} were labelled attacks and {{live_review|pct0}} were sent to review, although nothing hostile was running. The model itself marked {{live_unreliable|pct0}} of the flows as unreliable. The reason is that it learned from a lab network from 2015, and modern video traffic looks very different. So this is a negative result, and the papers say so.

## s6_future

What is left? The live pilot was short and negative, so a longer study on several networks, with recalibration on local traffic, is the next step. Both papers use benchmark traffic and generated streams, not production networks. And the recommender still needs to be tested with real analysts. Thank you for watching.

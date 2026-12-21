# Voice script: read these aloud and send the recordings

Read each block in your normal speaking voice, at an easy pace, as if explaining to Sir. Do not rush: the video follows your timing, so a longer recording simply makes that scene longer.

## How to record

1. Quiet room, windows closed, fan and notifications off. Phone or laptop microphone about a hand-span from your mouth.
2. Record **one file per scene**, named exactly `s1_intro`, `s2_overview` and so on (any normal audio format: m4a, aac, wav, mp3).
3. Leave about one second of silence before and after each block. If you stumble, stay quiet for a second and read the sentence again; I cut the mistakes out.
4. Say numbers as words, for example 7303 is "seven thousand three hundred and three", 52% is "fifty-two percent", 87.5% is "eighty-seven point five percent". Say UNSW-NB15 as "U N S W N B fifteen" and XGBoost as "X G boost".
5. Put all the files in `~/Downloads/voice/` (or attach them in the chat) and tell me when they are there. Total reading time is about 6 to 7 minutes.

You can change any wording to sound like you. If you change a sentence, keep the facts and numbers the same, and tell me, so the paper and video stay in agreement.

---

## s1_intro  (55 words, about 22 s)
*On screen: README page on GitHub*

An intrusion detector is only useful if you can trust its alarms and act on them safely. The base study we start from reports about 87% accuracy and a false-positive rate of 7%, but when we re-ran it on the official test file, the same kind of model flagged 25.4% of normal flows as attacks.

## s2_overview  (42 words, about 17 s)
*On screen: Flowwatch overview page*

This is Flowwatch, the website we built around the detector. The overview shows how a flow is handled: capture, score, explain, and respond. Every verdict comes with a probability and a reason. Responses are safe by default, and they can be undone.

## s2_try  (101 words, about 42 s)
*On screen: Try a flow page (you edit a flow)*

On the Try a flow page, you can edit a connection and watch the verdict change. I start from a normal flow, then switch to a denial of service flow. The page gives a verdict, a probability, and a short explanation. Below that, a chart shows which fields pushed the score toward attack or toward normal. That is the why. Now I take an exploit flow and set the sender's time to live to thirty-one. The model calls it normal. That shows how much it leans on this one field, and our first paper tests exactly that as a stress case.

## s2_live  (65 words, about 27 s)
*On screen: Live traffic page and the consent dialog*

The Live page scores every flow as it arrives. It starts on sample traffic, so nothing is captured. I can also replay the dataset. The third source, This PC, is real capture. It asks for consent first, and says what it will read. I cancel here, so nothing is captured in this demo. Live capture was only a limited pilot, and both papers say so.

## s2_alerts  (41 words, about 17 s)
*On screen: Alerts page*

The Alerts page collects what the detector flagged. I can filter by status, by attack type, and by time. Opening an alert shows the verdict, the probability, and the fields behind it. An analyst can then confirm it or dismiss it.

## s2_prevention  (64 words, about 26 s)
*On screen: Prevention page (dry run, approve, undo)*

The Prevention page shows what the system did on its own. It starts as a dry run, so actions are logged and not enforced. Each incident has a timeline, and the riskier steps wait as suggestions for an analyst. I approve one suggestion, still as a dry run, and then undo it. Every response can be undone, and every response ends on its own.

## s2_results  (50 words, about 20 s)
*On screen: Results page, scrolling*

The Results page reads its numbers from the result files. The first table compares our replication with the base paper. Naive Bayes does not match, and the page says so. Further down are the improved pipeline, the results for each attack type, and whether the time to live claim holds.

## s2_method  (20 words, about 8 s)
*On screen: Method page*

The Method page explains the data and the method, with links to the dataset, the base paper, and the code.

## s3_stack  (85 words, about 35 s)
*On screen: compose.yaml, workflow file, Ansible playbook and its second-run output on GitHub*

Behind the website sits a small DevOps stack. Docker Compose starts the web server, the PHP gateway, and the Python scoring service together. Separate continuous integration workflows test the front end, the PHP backend, and the machine learning service. The system runs on one AWS server, behind a Security Group that opens only the ports it needs. An Ansible playbook sets it up: the first run changes the server, and the second run changes nothing. The address and the cloud console are not shown here.

## s3_ci  (102 words, about 42 s)
*On screen: the four green GitHub Actions runs*

Every push runs automated checks on GitHub. The PHP backend workflow runs the linter, static analysis and unit tests. The front end workflow tests and builds the Angular app. The machine learning workflow runs the Python tests. And the end to end gate starts the whole Docker Compose stack and checks it through the real API, then publishes the site. These are the green runs on the main branch. Two earlier runs failed, once on a test that needed the dataset and once on a timing edge in the rate limit check, and both were fixed and are kept in the history.

## s4_paper1  (166 words, about 69 s)
*On screen: pages of Paper 1*

Paper one is about a detector you can trust. We re-ran the base study with 5 seeds. Accuracy is reproduced, at 87.5%. But on the official test file the false-positive rate is 25.4%, not 7%. We then add attack types, calibrated probabilities, a review band for unclear flows, and an explanation for each alert. Everything was frozen before the confirmatory runs, which use 10 seeds on two protocols. Calibration lowers the expected calibration error from 0.097 to 0.066 on the official split. A compact set of ten features does as well as all forty-two, and beats random sets of ten by 14.4 points of macro F1. Several results go against us. The ten-class model gives 2.3 points more false alarms, at the same recall, than a binary model. The review band makes more errors than simple max-probability abstention: 11.2% against 9.7%. And when the time to live field is disturbed, the recall of the compact set falls to 23.8%. Live capture was only a limited pilot.

## s5_paper2  (167 words, about 69 s)
*On screen: pages of Paper 2*

Paper two asks what should happen after an alert. A wrong block can take a real user offline, and forged traffic can turn a blocker into a weapon. So we built a ladder of reversible actions, evidence rules, a protected list, a limit on concurrent blocks, and a recommender for the analyst's next step. We tested it on generated streams, with 500 streams per cell and a frozen policy. The safety layer held: 0 protected host violations, and at most 6 blocks at once. But the engine did not pass its own safety gate. On the shifted split it blocks 11.1% of benign hosts and loses 15.5% of benign flows. It also leaks 11.7 points more attack flows than the plain threshold, so that claim is not supported. Of the primary tests on protocol A, 12 were supported and 3 were not. The recommender beats a static order, 0.96 against 0.31 on nDCG at three, but only against our own rubric. Live capture was a limited pilot.

## s5_live  (86 words, about 35 s)
*On screen: live pilot page and the hour-by-hour counts file*

The live capture was tested on one real computer. For about 3.5 hours of ordinary use, the agent read only packet headers and we kept only counts. It scored 7303 flows. 52% were labelled attacks and 19% were sent to review, although nothing hostile was running. The model itself marked 95% of the flows as unreliable. The reason is that it learned from a lab network from 2015, and modern video traffic looks very different. So this is a negative result, and the papers say so.

## s6_future  (52 words, about 21 s)
*On screen: README sections*

What is left? The live pilot was short and negative, so a longer study on several networks, with recalibration on local traffic, is the next step. Both papers use benchmark traffic and generated streams, not production networks. And the recommender still needs to be tested with real analysts. Thank you for watching.


---
Total: about 7 min 30 s of speech.

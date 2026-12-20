# Paper revision guidelines from the instructor (saved 2026-12-20)

Source: message from the user, forwarded from the instructor ("Sir"). These are common guidelines for the whole class; each student applies them to their own topic, data, models and results. **They apply to both Paper 1 (detection) and Paper 2 (prevention).** Not every model-specific item applies to every paper. When drafting, check every section against this file.

## 1. Introduction
- 800–1000 words.
- State the research problem, research gap and motivation clearly.
- Revisit and strengthen the major research contributions.
- Add a high-level diagram of the complete research framework.

## 2. Related Work
- 1200–1800 words.
- Add a comparative literature review table (Table 1).
- Include relevant studies and explain how our work differs from them.

## 3. Methodology
- Explain each operation in proper academic paragraphs.
- Cite the source of formulas wherever required.
- Clearly explain the methodology, dataset, preprocessing and experimental setup.
- Justify the important decisions made during the research.

## 4. Dataset and Experiments
- Strongly justify the selected sample size (e.g. "why 300K samples", if applicable).
- Explain the experimental procedure and the four iterations, where applicable.
- Describe the purpose of each experimental stage and how the stages differ.

## 5. Results and Model Evaluation
- Review and correct Tables 3, 4 and 5.
- Present the top 10 important features in a separate table.
- Explain why the selected model performs better than the others.
- Justify the selection of each model used.
- Discuss the experimental results in detail.

## 6. Discussion
- Expand it using our own experimental findings.
- Explain the significance of the results and the practical implications.
- **No references or citations in the Discussion section.**
- Avoid unnecessary subsections and bullet-point explanations.

## 7. Limitations and Conclusion
- Add a separate Limitations heading. One acceptable heading: **"Limitations and Future Work"**.
- Expand the original research contributions.
- Write a more comprehensive, stronger Conclusion.

## 8. References and Formatting
- About **30–35** relevant academic references.
- Follow the required academic formatting.
- **Paragraphs, not bullet points**, throughout the paper.
- Review the whole paper for consistency and presentation.

## 9. DevOps pipeline placement (stated twice in the message)
Place the semester DevOps pipeline under a logical heading that best describes the work. Proposed heading, matching the capstone brief's own wording: **"System Architecture, DevOps Pipeline and Reproducibility"**. It covers PHP/Angular/Python architecture, Docker Compose, the three GitHub Actions workflows, AWS EC2 deployment metrics and Ansible automation.

## Checklist for every draft (tick before showing the user)
- [ ] Introduction 800–1000 words, gap and motivation explicit, contributions listed in prose, framework diagram present
- [ ] Related Work 1200–1800 words, Table 1 comparison, "how we differ" stated
- [ ] Formulas have citations
- [ ] Sample-size justification and the iteration/stage descriptions present
- [ ] Results tables checked against `results/` files; top-10 feature table; model-choice justification; why the best model wins
- [ ] Discussion has zero citations and no sub-headings or bullets
- [ ] "Limitations and Future Work" heading; expanded contributions; full Conclusion
- [ ] 30–35 references, each verified (`scripts/verify_refs.py`)
- [ ] DevOps section under the heading above
- [ ] No bullet lists anywhere in the paper body; consistent terminology

## Notes on fit with our project (suggestions, to confirm with the user)
- "Four iterations" can map to our experiment stages (e.g. baseline replication, multi-class, probability/uncertainty, explanation-guided features). Decide in the Paper 1 design hand-off.
- Word-count limits apply per section; check with a script, not by eye.
- Honesty rules from `03_WORKFLOW.md` still hold: every number comes from `results/`, and non-replicated or negative results are reported.

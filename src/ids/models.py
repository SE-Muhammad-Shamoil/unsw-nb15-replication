"""The five model families from the paper, with library defaults (paper gives none)."""
from __future__ import annotations

from sklearn.naive_bayes import GaussianNB
from sklearn.neural_network import MLPClassifier
from sklearn.tree import DecisionTreeClassifier

MODEL_NAMES = ["decision_tree", "gaussian_nb", "xgboost", "catboost", "mlp"]


def build(name: str, seed: int, n_jobs: int = 4):
    if name == "decision_tree":
        return DecisionTreeClassifier(random_state=seed)
    if name == "gaussian_nb":
        return GaussianNB()  # deterministic; seeds only vary under Protocol B
    if name == "xgboost":
        from xgboost import XGBClassifier

        import os

        return XGBClassifier(
            random_state=seed, n_jobs=n_jobs, tree_method="hist", eval_metric="logloss",
            device=os.environ.get("IDS_XGB_DEVICE", "cpu"),  # "cuda" on a Colab GPU runtime
        )
    if name == "catboost":
        from catboost import CatBoostClassifier

        return CatBoostClassifier(random_seed=seed, thread_count=n_jobs, verbose=0)
    if name == "mlp":
        return MLPClassifier(random_state=seed, early_stopping=True)
    raise ValueError(name)

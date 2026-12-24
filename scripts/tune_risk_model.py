"""Find good settings for the risk model, using only the training and validation days.

Usage: uv run python scripts/tune_risk_model.py

Both feature sets get the same 16 random settings, so neither has an unfair advantage. The best
ones are saved in results/risk_model_parameters.json, which the final test then reads.
"""

import json
from concurrent.futures import ProcessPoolExecutor, as_completed

import mlflow
import numpy as np
from sklearn.metrics import average_precision_score

from moneytrail import risk_model
from moneytrail.metrics import best_threshold, summarise
from moneytrail.tracking import start_experiment

SETTINGS_TO_TRY = 16
THREADS_PER_PROCESS = 3


def random_settings(seed: int = 0) -> list[dict]:
    rng = np.random.default_rng(seed)
    return [
        {
            "trees": int(rng.integers(100, 501)),
            "max_depth": int(rng.integers(4, 13)),
            "learning_rate": round(float(10 ** rng.uniform(-1.5, -0.8)), 4),
            "min_child_weight": round(float(10 ** rng.uniform(0, 1.5)), 2),
            "lambda": round(float(10 ** rng.uniform(-1, 2)), 3),
            "scale_pos_weight": round(float(rng.uniform(1, 10)), 2),
            "subsample": round(float(rng.uniform(0.5, 1)), 2),
            "colsample_bytree": round(float(rng.uniform(0.5, 1)), 2),
        }
        for _ in range(SETTINGS_TO_TRY)
    ]


def try_settings(name: str, settings: list[dict]) -> list[dict]:
    train_data, validation_data = risk_model.load("train"), risk_model.load("validation")
    features = risk_model.feature_sets(train_data)[name]
    actual = validation_data["is_laundering"].to_numpy()
    train_matrix = risk_model.matrix(train_data, features)
    validation_matrix = risk_model.matrix(validation_data, features, train_matrix)
    del train_data, validation_data

    runs = []
    for parameters in settings:
        model = risk_model.train(train_matrix, parameters, seed=1, threads=THREADS_PER_PROCESS)
        scores = model.predict(validation_matrix)
        run = {
            "features": name,
            "parameters": parameters,
            "average_precision": float(average_precision_score(actual, scores)),
            **summarise(actual, scores >= best_threshold(actual, scores)),
        }
        print(f"{name}: F1 {run['f1']:.1f}, {parameters}", flush=True)
        runs.append(run)
    return runs


def main() -> None:
    settings = random_settings()
    # The network features take longer, so they are shared between three processes.
    jobs = [("basic", settings)] + [("network", settings[i::3]) for i in range(3)]
    runs = []
    with ProcessPoolExecutor(max_workers=len(jobs)) as pool:
        for future in as_completed([pool.submit(try_settings, *job) for job in jobs]):
            runs.extend(future.result())

    start_experiment("risk model: tuning")
    for run in runs:
        with mlflow.start_run(run_name=run["features"]):
            mlflow.log_params({"features": run["features"], **run["parameters"]})
            mlflow.log_metrics(
                {k: run[k] for k in ["average_precision", "f1", "precision", "recall"]}
            )

    chosen = {}
    for name in ["basic", "network"]:
        best = max(
            (run for run in runs if run["features"] == name),
            key=lambda run: run["average_precision"],
        )
        chosen[name] = best["parameters"]
        print(
            f"Best for {name}: validation F1 {best['f1']:.1f}, "
            f"average precision {best['average_precision']:.3f}"
        )
    risk_model.PARAMETERS_FILE.parent.mkdir(exist_ok=True)
    risk_model.PARAMETERS_FILE.write_text(json.dumps(chosen, indent=2) + "\n")


if __name__ == "__main__":
    main()

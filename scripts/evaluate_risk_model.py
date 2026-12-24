"""Score the test period once, following docs/risk_model_test_plan.md.

Usage: uv run python scripts/evaluate_risk_model.py
       uv run python scripts/evaluate_risk_model.py --rehearse   (checks the code, no test data)

Saves the results, the network model, and a score for every validation and test transaction.
The scores above the threshold are the alerts that the agent will investigate.
"""

import argparse
import json
from concurrent.futures import ProcessPoolExecutor

import duckdb
import mlflow
import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score

from moneytrail import risk_model
from moneytrail.metrics import best_threshold, bootstrap_f1, interval, summarise
from moneytrail.tracking import start_experiment

SEEDS = [1, 2, 3, 4, 5]
THREADS_PER_PROCESS = 3
MODEL_FILE = risk_model.ROOT / "data" / "risk_model.ubj"


def train_and_score(name: str, seeds: list[int], parameters: dict, test_split: str) -> list[dict]:
    train_data, validation_data = risk_model.load("train"), risk_model.load("validation")
    test_data = risk_model.load(test_split)
    features = risk_model.feature_sets(train_data)[name]
    train_matrix = risk_model.matrix(train_data, features)
    validation_matrix = risk_model.matrix(validation_data, features, train_matrix)
    test_matrix = risk_model.matrix(test_data, features, train_matrix)

    runs = []
    for seed in seeds:
        model = risk_model.train(train_matrix, parameters, seed, THREADS_PER_PROCESS)
        validation_scores = model.predict(validation_matrix)
        runs.append(
            {
                "features": name,
                "seed": seed,
                "threshold": best_threshold(
                    validation_data["is_laundering"].to_numpy(), validation_scores
                ),
                "validation_scores": validation_scores,
                "test_scores": model.predict(test_matrix),
                "model": bytes(model.save_raw("ubj")),
            }
        )
        print(f"{name}, seed {seed}: done", flush=True)
    return runs


def evaluate_period(data: pd.DataFrame, runs: list[dict], period: np.ndarray) -> dict:
    """Results of both rules and both models on one part of the test data."""
    actual = data["is_laundering"].to_numpy()[period]
    results = {
        "transactions": int(period.sum()),
        "laundering": int(actual.sum()),
        "ach_rule": summarise(actual, (data["payment_format"] == "ACH").to_numpy()[period]),
        "date_rule": summarise(actual, data["is_after_main_period"].to_numpy()[period]),
    }

    flagged = np.column_stack([run["test_scores"][period] >= run["threshold"] for run in runs])
    repeats = bootstrap_f1(actual, flagged, data["bootstrap_group"].to_numpy()[period])
    mean_f1 = {}
    for name in ["basic", "network"]:
        columns = [i for i, run in enumerate(runs) if run["features"] == name]
        per_seed = pd.DataFrame([summarise(actual, flagged[:, i]) for i in columns])
        mean_f1[name] = repeats[:, columns].mean(axis=1)
        results[name] = {
            **per_seed.mean().to_dict(),
            "f1_spread_between_seeds": float(per_seed["f1"].std()),
            "f1_interval": interval(mean_f1[name]),
            "average_precision": float(
                np.mean(
                    [
                        average_precision_score(actual, runs[i]["test_scores"][period])
                        for i in columns
                    ]
                )
            ),
        }
    results["network_minus_basic"] = {
        "f1": results["network"]["f1"] - results["basic"]["f1"],
        "f1_interval": interval(mean_f1["network"] - mean_f1["basic"]),
    }
    return results


def schemes_with_an_alert(data: pd.DataFrame, run: dict) -> dict:
    laundering = data[data["is_laundering"]].assign(
        found=(run["test_scores"] >= run["threshold"])[data["is_laundering"]]
    )
    named = laundering.dropna(subset=["scheme_id"])
    per_scheme = named.groupby(["scheme_type", "scheme_id"], observed=True)["found"].any()
    per_type = per_scheme.groupby("scheme_type").agg(["sum", "size"])
    result = {
        name: {"schemes": int(row["size"]), "with_an_alert": int(row["sum"])}
        for name, row in per_type.iterrows()
    }
    unnamed = laundering[laundering["scheme_id"].isna()]
    result["no_named_scheme"] = {
        "transactions": len(unnamed),
        "with_an_alert": int(unnamed["found"].sum()),
    }
    return result


def save_scores(validation_data: pd.DataFrame, test_data: pd.DataFrame, run: dict) -> int:
    scores = pd.DataFrame(
        {
            "transaction_id": pd.concat(
                [validation_data["transaction_id"], test_data["transaction_id"]]
            ),
            "score": np.concatenate([run["validation_scores"], run["test_scores"]]),
        }
    )
    scores["is_alert"] = scores["score"] >= run["threshold"]
    with duckdb.connect(str(risk_model.DATABASE)) as db:
        db.execute("create schema if not exists risk")
        db.register("new_scores", scores)
        db.execute("create or replace table risk.transaction_scores as select * from new_scores")
    return int(scores["is_alert"].sum())


def main() -> None:
    arguments = argparse.ArgumentParser(description=__doc__)
    arguments.add_argument("--rehearse", action="store_true", help="use validation as the test")
    rehearse = arguments.parse_args().rehearse

    if risk_model.RESULTS_FILE.exists() and not rehearse:
        raise SystemExit(
            f"{risk_model.RESULTS_FILE.name} already exists. The test period is used only once, so "
            "this does not run again. Delete the file only to reproduce the published results."
        )

    parameters = json.loads(risk_model.PARAMETERS_FILE.read_text())
    if rehearse:
        parameters = {name: {**values, "trees": 20} for name, values in parameters.items()}
    test_split = "validation" if rehearse else "test"

    jobs = [("basic", SEEDS), ("network", [1, 2]), ("network", [3, 4]), ("network", [5])]
    with ProcessPoolExecutor(max_workers=len(jobs)) as pool:
        futures = [
            pool.submit(train_and_score, name, seeds, parameters[name], test_split)
            for name, seeds in jobs
        ]
        runs = [run for future in futures for run in future.result()]

    validation_data, test_data = risk_model.load("validation"), risk_model.load(test_split)
    main_period = ~test_data["is_after_main_period"].to_numpy()
    # The first network model is the one that raises the alerts.
    alert_run = next(run for run in runs if run["features"] == "network")
    results = {
        "main_period": evaluate_period(test_data, runs, main_period),
        "full_test_period": evaluate_period(test_data, runs, np.ones(len(test_data), dtype=bool)),
        "schemes_with_an_alert": schemes_with_an_alert(test_data, alert_run),
        "alert_threshold": alert_run["threshold"],
    }
    print(json.dumps(results, indent=2))
    if rehearse:
        print("Rehearsal only: nothing was saved.")
        return

    risk_model.RESULTS_FILE.write_text(json.dumps(results, indent=2) + "\n")
    MODEL_FILE.write_bytes(alert_run["model"])
    alerts = save_scores(validation_data, test_data, alert_run)
    print(f"Saved the model and {alerts:,} alerts.")

    start_experiment("risk model: test")
    for name in ["basic", "network"]:
        with mlflow.start_run(run_name=name):
            mlflow.log_params({"features": name, **parameters[name]})
            for period in ["main_period", "full_test_period"]:
                scores = results[period][name]
                mlflow.log_metrics(
                    {f"{period}_{k}": scores[k] for k in ["f1", "precision", "recall"]}
                )


if __name__ == "__main__":
    main()

"""Where experiments are logged. Browse them with `make experiments`."""

import mlflow

from moneytrail.risk_model import ROOT


def start_experiment(name: str) -> None:
    mlflow.set_tracking_uri(f"sqlite:///{ROOT / 'data' / 'mlflow.db'}")
    if mlflow.get_experiment_by_name(name) is None:
        mlflow.create_experiment(name, artifact_location=(ROOT / "data" / "mlflow").as_uri())
    mlflow.set_experiment(name)

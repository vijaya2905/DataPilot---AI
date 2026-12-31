from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend import main

client = TestClient(main.app)
samples = Path(__file__).resolve().parents[1] / "data/samples"


def upload(name="regression", previous=None, data=None):
    result = client.post("/api/upload?extension=csv",
                         content=data or (samples / f"{name}.csv").read_bytes(),
                         headers={"Content-Type": "application/octet-stream", **(previous or {})})
    assert result.status_code == 200, result.text
    return {"X-Session": result.json()["token"]}


def train(headers, algorithm="linear", features=("Hours", "Team"), target="Output", **extra):
    return client.post("/api/ml/train", headers=headers, json=dict(
        algorithm=algorithm, features=features, target=target, **extra))


def predict(headers, **values):
    return client.post("/api/ml/predict", headers=headers, json={"values": values})


@pytest.mark.parametrize("algorithm", ["linear", "forest_reg"])
def test_regression(algorithm):
    h = upload()
    result = train(h, algorithm)
    assert result.status_code == 200, result.text
    body = result.json()
    assert set(body["metrics"]) == {"MAE", "RMSE", "R-squared"}
    assert len(body["rows"]) == body["testing"] == 18
    assert body["metrics"]["MAE"] >= 0
    assert body["duplicates_excluded"] > 0
    errors = [a-b for _, a, b in body["rows"]]
    mean = sum(a for _, a, _ in body["rows"]) / len(errors)
    total = sum((a-mean)**2 for _, a, _ in body["rows"])
    squared = sum(e**2 for e in errors)
    assert body["metrics"] == pytest.approx({
        "MAE": sum(map(abs, errors))/len(errors),
        "RMSE": (squared/len(errors))**0.5,
        "R-squared": 1-squared/total})
    a = predict(h, Hours=5, Team="B").json()["prediction"]
    b = predict(h, Hours=45, Team="B").json()["prediction"]
    assert a < b
    assert predict(h, Hours="oops", Team="C").status_code == 422
    assert predict(h, Hours=5).status_code == 422
    assert predict(h, Hours=5, Team="unknown").status_code == 422


def test_classification():
    h = upload("classification")
    body = train(h, "forest_class", ["Length", "Surface"], "Grade").json()
    assert sum(map(sum, body["matrix"])) == body["testing"]
    matrix = body["matrix"]
    scores = dict(Accuracy=0, Precision=0, Recall=0, F1=0)
    for i, row in enumerate(matrix):
        hits, actual, predicted = row[i], sum(row), sum(col[i] for col in matrix)
        scores["Accuracy"] += hits
        scores["Precision"] += actual*hits/max(1, predicted)
        scores["Recall"] += hits
        scores["F1"] += actual*2*hits/(actual+predicted)
    assert body["metrics"] == pytest.approx({k:v/body["testing"] for k,v in scores.items()})
    assert all(0 <= v <= 1 for v in body["metrics"].values())
    assert predict(h, Length=12, Surface="Matte").json()["prediction"] in body["labels"]


def test_unsupervised():
    h = upload("clustering")
    body = train(h, "kmeans", ["Width", "Height"], None).json()
    assert sum(body["sizes"]) == len(body["rows"]) == 90
    assert -1 <= body["metrics"]["Silhouette"] <= 1
    h = upload("anomaly")
    body = train(h, "isolation", ["Temperature", "Pressure"], None).json()
    assert body["metrics"]["Flagged"] == sum(row[1] > 0 for row in body["rows"])
    assert len(body["rows"]) == 90
    assert predict(h).status_code == 409


def test_invalid_training():
    h = upload()
    for features in [[], ["Absent"], ["Output"], ["Hours", "Hours"]]:
        assert train(h, features=features).status_code == 422
    assert train(h, features=["Hours"], target="Team").status_code == 422
    assert train(h, target="missing").status_code == 422
    assert train(h, algorithm="unknown").status_code == 422
    assert train(h, algorithm="forest_class").status_code == 422
    assert train(upload(data=b"Hours,Team,Output\n1,A,2")).status_code == 422


def test_changed_dataset_invalidates_model():
    h = upload()
    assert train(h).status_code == 200
    options = {"missing": "fill"}
    assert client.post("/api/clean", headers=h, json=options).status_code == 200
    assert predict(h, Hours=1, Team="A").status_code == 200
    options["confirm"] = True
    saved = client.post("/api/clean", headers=h, json=options).json()
    fresh = {"X-Session": saved["token"]}
    assert predict(h).status_code == 404
    assert predict(fresh).status_code == 409
    assert train(fresh).status_code == 200
    replacement = upload(previous=fresh)
    assert predict(fresh).status_code == 404
    assert predict(replacement).status_code == 409

def test_preprocessing_only_sees_training_data():
    from sklearn.model_selection import train_test_split

    _, held_out = train_test_split(range(30), test_size=0.2, random_state=42)
    rows = ["Hours,Team,Output"]
    for i in range(30):
        rows.append(f"999,HeldOut,{i}" if i in held_out else f"{i},Seen,{i}")
    h = upload(data="\n".join(rows).encode())
    body = train(h).json()
    assert body["schema"][1]["choices"] == ["Seen"]
    model, _ = main.models[h["X-Session"]]
    transform = model.steps[0][1]
    imputer = transform.named_transformers_["numbers"].steps[0][1]
    assert imputer.statistics_[0] < 30


def test_constant_holdout_and_target_copy():
    from sklearn.model_selection import train_test_split

    _, held_out = train_test_split(range(20), test_size=0.2, random_state=42)
    rows = ["Hours,Copy,Output"]
    for i in range(20):
        value = 7 if i in held_out else i+1
        rows.append(f"{i},{value},{value}")
    h = upload(data="\n".join(rows).encode())
    assert train(h, features=["Copy", "Hours"]).status_code == 422
    first = train(h, features=["Hours"]).json()
    assert first["metrics"]["R-squared"] is None
    assert first["rows"] == train(h, features=["Hours"]).json()["rows"]


def test_limits_and_retraining():
    h = upload()
    assert train(h).status_code == 200
    assert train(h, "kmeans", ["Hours"], None, clusters=1).status_code == 422
    assert predict(h, Hours=3, Team="A").status_code == 200
    assert train(h, "kmeans", ["Hours"], None).status_code == 200
    assert predict(h, Hours=3, Team="A").status_code == 409
    large = upload(data=b"Hours,Team,Output\n" + b"1,A,3\n" * 10001)
    response = train(large)
    assert response.status_code == 422 and "10,000" in response.json()["detail"]


def test_missing_target_and_session_isolation():
    raw = (samples / "regression.csv").read_bytes() + b"12,A,\n"
    h = upload(data=raw)
    assert train(h).json()["excluded"] == 1
    other = upload()
    assert predict(other, Hours=10, Team="B").status_code == 409
    assert predict(h, Hours=10, Team="B").status_code == 200

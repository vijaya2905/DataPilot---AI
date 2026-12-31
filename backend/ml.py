"""Local training. Only supervised pipelines are retained for new predictions."""
from math import isfinite
from typing import Literal

import numpy as np
import pandas as pd
from pydantic import BaseModel, Field
from sklearn.cluster import KMeans
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import IsolationForest, RandomForestClassifier, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LinearRegression
from sklearn.metrics import (accuracy_score, confusion_matrix, mean_absolute_error,
                             precision_recall_fscore_support, r2_score,
                             root_mean_squared_error, silhouette_score)
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from .analysis import infer


class Training(BaseModel):
    algorithm: Literal["linear", "forest_reg", "forest_class", "kmeans", "isolation"]
    features: list[str] = Field(max_length=20)
    target: str | None = None
    clusters: int = Field(default=3, ge=2, le=10)


class Prediction(BaseModel):
    values: dict[str, str | float | None]


class InvalidML(ValueError):
    """A validation message suitable for display to the user."""


def check(condition, message):
    if not condition:
        raise InvalidML(message)


def prepare(train):
    """Choose column roles and construct unfitted transforms from training rows only."""
    schema, numeric, categories = [], [], []
    for name, series in train.items():
        kind, _ = infer(series)
        check(kind != "date", f"Exclude date column {name} or convert it to a number.")
        check(series.notna().any(), f"{name} has no training values. Remove it.")
        field = dict(name=name, kind=kind)
        if kind == "numeric":
            numeric.append(name)
        else:
            choices = series.dropna().astype(str).unique()
            check(len(choices) <= 50 and all(len(s) <= 120 for s in choices),
                  f"{name} has too many categories or long text. Exclude identifiers and free text.")
            field["choices"] = sorted(choices.tolist())
            categories.append(name)
        schema.append(field)
    width = len(numeric) + sum(len(f.get("choices", [])) for f in schema)
    check(width <= 200, "Too many encoded columns. Select fewer categories.")
    transforms = []
    if numeric:
        transforms.append(("numbers", make_pipeline(SimpleImputer(strategy="median"),
                                                      StandardScaler()), numeric))
    if categories:
        transforms.append(("labels", make_pipeline(SimpleImputer(strategy="most_frequent"),
                           OneHotEncoder(handle_unknown="ignore", sparse_output=False)), categories))
    return schema, ColumnTransformer(transforms, verbose_feature_names_out=False)


def inputs(frame, schema):
    result = pd.DataFrame(index=frame.index)
    for field in schema:
        name = field["name"]
        series = frame[name]
        if field["kind"] == "numeric":
            numbers = pd.to_numeric(series, errors="coerce").astype(float)
            check(numbers.notna().equals(series.notna()) and (numbers.dropna().abs() <= 1e15).all(),
                  f"Enter finite numbers within +/- 10^15 for {name}.")
            result[name] = numbers
        else:
            result[name] = series.map(lambda v: str(v) if pd.notna(v) else np.nan).astype(object)
    return result


def supervised(frame, options):
    classifier = options.algorithm == "forest_class"
    target = options.target
    check(target in frame.columns, "Choose an existing target column.")
    known = frame.dropna(subset=[target])
    # Exclude exact repetitions of the modeling columns before the holdout split.
    usable = known.drop_duplicates(subset=[*options.features, target])
    check(len(usable) >= 10, "At least 10 distinct feature and target rows with known targets are required.")
    y = usable[target].astype(str)
    if classifier:
        counts = y.value_counts()
        check(2 <= len(counts) <= 20 and counts.min() >= 5 and y.str.len().max() <= 120,
              "Choose 2 to 20 classes with at least 5 examples each and short labels.")
    else:
        y = pd.to_numeric(y, errors="coerce").astype(float)
        check((y.abs() <= 1e15).all() and y.nunique() > 1,
              "Regression needs a varying numeric target with finite values within +/- 10^15.")
    train, test, truth, actual = train_test_split(
        usable[options.features], y, test_size=0.2, random_state=42,
        stratify=y if classifier else None)
    check(truth.nunique() > 1, "The training target is constant. Add more varied rows.")
    for name in options.features:
        feature = usable[name].astype(str) if classifier else pd.to_numeric(usable[name], errors="coerce")
        check(not (feature.notna().all() and feature.eq(y).all()),
              f"{name} copies the target. Remove it from the inputs.")
    schema, transform = prepare(train)
    forest = dict(n_estimators=60, max_depth=10, n_jobs=1, random_state=42)
    estimator = {"linear": LinearRegression, "forest_reg": RandomForestRegressor,
                 "forest_class": RandomForestClassifier}[options.algorithm]
    model = make_pipeline(transform, estimator(**({} if options.algorithm == "linear" else forest)))
    prepared = inputs(train, schema)
    check((prepared.nunique() > 1).any(), "Choose a feature that varies across training rows.")
    model.fit(prepared, truth)
    predicted = model.predict(inputs(test, schema))
    report = dict(schema=schema, training=len(train), testing=len(test),
                  excluded=len(frame)-len(known), duplicates_excluded=len(known)-len(usable),
                  columns=["Row", "Actual", "Predicted"],
                  rows=[[int(i)+1, a, b] for i, a, b in zip(test.index, actual.tolist(), predicted.tolist())])
    if classifier:
        labels = model.classes_.tolist()
        p, r, f, _ = precision_recall_fscore_support(actual, predicted, labels=labels,
                                                      average="weighted", zero_division=0)
        report.update(metrics={"Accuracy": accuracy_score(actual, predicted),
                               "Precision": float(p), "Recall": float(r), "F1": float(f)},
                      labels=labels, matrix=confusion_matrix(actual, predicted, labels=labels).tolist())
    else:
        report["metrics"] = {"MAE": mean_absolute_error(actual, predicted),
                             "RMSE": root_mean_squared_error(actual, predicted),
                             "R-squared": r2_score(actual, predicted) if actual.nunique() > 1 else None}
    return report, (model, schema)


def unsupervised(frame, options):
    data = frame[options.features]
    schema, transform = prepare(data)
    values = inputs(data, schema)
    clustering = options.algorithm == "kmeans"
    if clustering:
        check(options.clusters < len(data), "Choose fewer clusters than rows.")
        estimator = KMeans(n_clusters=options.clusters, random_state=42, n_init=10)
    else:
        estimator = IsolationForest(n_estimators=80, random_state=42, n_jobs=1)
    encoded = transform.fit_transform(values)
    check(np.unique(encoded, axis=0).shape[0] >= (options.clusters if clustering else 2),
          "Too few distinct feature combinations. Select more varied features.")
    estimator.fit(encoded)
    if clustering:
        labels = estimator.labels_
        sizes = np.bincount(labels, minlength=options.clusters).tolist()
        score = None
        sample = np.random.default_rng(42).choice(len(labels), min(1000, len(labels)), replace=False)
        if 1 < len(set(labels[sample])) < len(sample):
            score = float(silhouette_score(encoded[sample], labels[sample]))
        return dict(metrics={"Clusters": len(sizes), "Silhouette": score}, sizes=sizes,
                    columns=["Row", "Cluster"],
                    rows=[[i+1, int(label)+1] for i, label in enumerate(labels)]), None

    scores = -estimator.decision_function(encoded)
    labels = np.where(scores > 0, -1, 1)
    rows = [[int(i)+1, float(scores[i]), "Flagged" if labels[i] == -1 else "Typical"]
            for i in np.argsort(-scores)]
    return dict(metrics={"Flagged": int((labels == -1).sum()), "Records": len(data)},
                columns=["Row", "Anomaly score", "Status"], rows=rows), None


def train(frame, options):
    check(10 <= len(frame) <= 10000, "Use 10 to 10,000 rows for local training.")
    fields = options.features
    check(1 <= len(fields) <= 20 and len(set(fields)) == len(fields)
          and set(fields).issubset(frame.columns), "Choose 1 to 20 distinct existing features.")
    check(options.target not in fields, "Remove the target from the input features.")
    if options.algorithm in ("kmeans", "isolation"):
        check(options.target is None, "This task uses no target.")
        return unsupervised(frame, options)
    return supervised(frame, options)


def predict(saved, values):
    model, schema = saved
    check(set(values) == {f["name"] for f in schema}, "Provide exactly the selected features.")
    for field in schema:
        value = values[field["name"]]
        if "choices" in field and value is not None:
            check(value in field["choices"], "Choose a known category.")
    result = model.predict(inputs(pd.DataFrame([values]), schema)).tolist()[0]
    check(isinstance(result, str) or isfinite(result), "Prediction outside numeric range.")
    return {"prediction": result}

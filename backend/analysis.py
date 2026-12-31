"""Profile columns by their values, without assuming a particular industry."""
import math

import numpy as np
import pandas as pd


def infer(series):
    text = series.dropna().astype(str).str.strip()
    if text.empty:
        return "categorical", series
    numbers = pd.to_numeric(text, errors="coerce")
    if np.isfinite(numbers).all() and not text.str.match(r"^0\d").any():
        return "numeric", numbers
    # Avoid treating identifiers and arbitrary short strings as timestamps.
    if text.str.contains(r"[-/.]|[A-Za-z]{3,}").all():
        dates = pd.to_datetime(text, format="mixed", errors="coerce", utc=True)
        if dates.notna().all():
            return "date", dates
    return "categorical", series


def summary(frame):
    missing = int(frame.isna().sum().sum())
    return dict(rows=len(frame), columns=len(frame.columns), missing=missing,
                duplicates=int(frame.duplicated().sum()),
                completeness=100 * (frame.size - missing) / frame.size if frame.size else None)


def profile(frame, counts=None):
    fields = []
    for name, series in frame.items():
        kind, values = infer(series)
        field = dict(name=name, kind=kind, missing=int(series.isna().sum()))
        if kind == "numeric":
            stats = values.astype(float).agg(["sum", "min", "max", "mean", "median", "std"])
            field["stats"] = {k: float(v) if math.isfinite(v) else None for k, v in stats.items()}
        fields.append(field)
    return {**(counts if counts is not None else summary(frame)), "fields": fields}


def clean(frame, duplicates, missing, audit=None):
    result = frame.copy()
    if missing == "drop":
        result = result.dropna()
    elif missing == "fill":
        for name, series in result.items():
            if not series.isna().any() or series.dropna().empty:
                continue
            kind, values = infer(series)
            fill = float(values.median()) if kind == "numeric" else series.dropna().value_counts().index[0]
            if kind == "numeric":
                if not math.isfinite(fill):
                    continue
                # Match the original representation where possible.
                matches = values[values == fill]
                if not matches.empty:
                    fill = series.loc[matches.index[0]]
            result[name] = series.fillna(fill)
    if duplicates:
        result = result.drop_duplicates()
    if audit is not None:
        removed = frame.index.difference(result.index)
        filled = frame.loc[result.index].isna() & result.notna()
        audit.update(affected_records=len(removed)+int(filled.any(axis=1).sum()),
                     removed_rows=len(removed), filled_cells=int(filled.sum().sum()),
                     affected_columns=list(frame.columns if len(removed) else frame.columns[filled.any()]))
    return result.reset_index(drop=True)


def chart(frame, kind, x, y):
    if kind == "distribution":
        counts = frame[x].dropna().astype(str).value_counts().head(12)
        return [[str(label), int(count)] for label, count in counts.items()]
    category, values = infer(frame[x])
    if kind == "histogram":
        if category != "numeric":
            raise ValueError
        counts, edges = np.histogram(values.astype(float), bins=min(10, len(values)))
        return [[f"{a:.5g} to {b:.5g}", int(n)]
                for a, b, n in zip(edges, edges[1:], counts)]
    if not y:
        raise ValueError
    measure, numeric = (category, values) if x == y else infer(frame[y])
    if measure != "numeric":
        raise ValueError
    numbers = numeric.astype(float)
    axis = values if category != "categorical" else frame[x].dropna().astype(str)
    pairs = pd.DataFrame({"axis": axis, "value": numbers}).dropna()
    grouped = pairs.groupby("axis")["value"].mean()
    grouped = grouped.nlargest(12) if kind == "bar" else grouped.head(100)
    return [[str(label), float(v)] for label, v in grouped.items() if math.isfinite(v)]

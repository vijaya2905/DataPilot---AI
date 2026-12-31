"""One dataset snapshot and one section builder for previews and downloads."""
from dataclasses import dataclass
from datetime import datetime, timezone
import math
import re
from typing import Literal

import pandas as pd
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .analysis import infer, summary
from .datasets import export_csv

MIME = {"pdf": "application/pdf", "csv": "text/csv",
        "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}
SECTIONS = {
    "executive": "Executive Summary", "overview": "Dataset Overview",
    "columns": "Column Information", "quality": "Data Quality",
    "missing": "Missing Values", "duplicates": "Duplicate Records",
    "cleaning": "Cleaning Summary", "statistics": "Descriptive Statistics",
    "categories": "Category Analysis", "correlation": "Correlation Analysis",
    "charts": "Charts", "insights": "Insights", "ml": "ML Results",
    "recommendations": "Recommendations", "limitations": "Limitations"
}
MODELS = {"linear":"Linear Regression", "forest_reg":"Random Forest Regression",
          "forest_class":"Random Forest Classification", "kmeans":"K-Means",
          "isolation":"Isolation Forest"}


class Unavailable(ValueError):
    pass


def basename(name):
    return re.sub(r"[\x00-\x1f\x7f]", "", re.split(r"[\\/:]", name)[-1]).strip()[:255] or "Dataset"


class Config(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)
    title: str = Field(default="Dataset report", min_length=1, max_length=120)
    organization: str = Field(default="", max_length=100)
    description: str = Field(default="", max_length=600)
    source: Literal["active","original","cleaned"] = "active"
    format: Literal["pdf","xlsx","csv"] = "pdf"
    sections: list[str] | None = Field(default=None, max_length=16)
    table: Literal["data","statistics","quality","ml"] = "data"

    @model_validator(mode="after")
    def validate_config(self):
        for text in (self.title, self.description, self.organization):
            if re.search(r"[\x00-\x08\x0b-\x1f\ud800-\udfff]", text):
                raise ValueError("Remove control characters from the report text.")
        if self.format == "csv":
            if self.sections:
                raise ValueError("CSV accepts one table only.")
        else:
            if self.table != "data":
                raise ValueError("Table selection is only for CSV.")
            if self.sections is None:
                self.sections = list(SECTIONS)
            allowed = set(SECTIONS) | ({"data"} if self.format == "xlsx" else set())
            if not self.sections or len(set(self.sections)) != len(self.sections) or set(self.sections)-allowed:
                raise ValueError("Choose at least one valid, distinct report section.")
        return self


@dataclass
class Source:
    name: str
    original: pd.DataFrame
    cleanings: int = 0
    evaluation: tuple | None = None

    def cleaned(self):
        return Source(self.name, self.original, self.cleanings+1)


def scalar(v):
    if pd.isna(v):
        return None
    if isinstance(v, str):
        return v
    if isinstance(v, (int, float)):
        return v if math.isfinite(v) else None
    return str(v)


def quality(stats):
    return [["Rows", stats["rows"]], ["Columns", stats["columns"]], ["Missing cells", stats["missing"]],
            ["Duplicate rows", stats["duplicates"]], ["Completeness (%)", stats["completeness"]]]


def analyze(frame):
    """Keep numeric/date vectors aligned with the original row index."""
    numbers, categories, dates, columns, stats = {}, [], {}, [], []
    for name, series in frame.items():
        kind, values = infer(series)
        columns.append([name, kind, int(series.count()), int(series.isna().sum())])
        if kind == "numeric":
            x = values.astype(float)
            numbers[name] = x
            stats.append([name, len(x), float(x.mean()), float(x.median()), float(x.min()),
                          float(x.max()), float(x.std()) if len(x)>1 else None])
        elif kind == "date":
            dates[name] = values
        else:
            counts = series.dropna().astype(str).value_counts()
            if len(counts):
                categories.append((name, counts))
    numeric = pd.DataFrame(numbers)
    varying = [c for c in numeric if numeric[c].nunique() > 1][:12]
    corr = numeric[varying].corr(min_periods=3)
    pairs = []
    for i, a in enumerate(varying):
        for b in varying[i+1:]:
            r = corr.loc[a,b]
            if pd.notna(r):
                pairs.append([a,b,float(r),int((numeric[a].notna() & numeric[b].notna()).sum())])
    pairs.sort(key=lambda row: -abs(row[2]))
    return dict(numeric=numeric, categories=categories, dates=dates, columns=columns, stats=stats,
                corr=corr, pairs=pairs, summary=summary(frame))


def findings(a):
    """Evidence and suggested actions stay separate. No model or generated prose."""
    s = a["summary"]
    facts, actions = [], []
    if not s["rows"]:
        return [["No observations are available."]], [["Add records before interpreting distributions."]]
    if s["missing"]:
        c = max(a["columns"], key=lambda row: row[3])
        facts.append([f"{c[0]} has the most missing cells ({c[3]:,} of {s['rows']:,})."])
        actions.append([f"Review missing values in {c[0]} before choosing whether to fill or exclude them."])
    facts.append([f"{s['duplicates']:,} rows repeat an earlier row across every column."])
    if s["duplicates"]:
        actions.append(["Check whether identical records represent distinct events before removing them."])
    for name, n, mean, median, low, high, _ in a["stats"][:6]:
        facts.append([f"{name} ranges from {low:,.6g} to {high:,.6g} across {n:,} recorded values."])
        x = a["numeric"][name].dropna()
        if n >= 4:
            q1, q3 = x.quantile([.25,.75])
            width = 1.5*(q3-q1)
            count = int(((x < q1-width) | (x > q3+width)).sum())
            if count:
                facts.append([f"{name}: {count} potential outlier{'s' if count != 1 else ''} outside the 1.5 IQR fences."])
                actions.append([f"Verify extreme values in {name} against their source before changing them."])
    for name, counts in a["categories"][:4]:
        facts.append([f"{name}: {str(counts.index[0])[:100]} accounts for {counts.iloc[0]:,} of "
                      f"{counts.sum():,} recorded values ({counts.iloc[0]/counts.sum():.1%})."])
    for left,right,r,n in a["pairs"][:3]:
        if abs(r) >= .7:
            facts.append([f"{left} and {right} have a strong sample correlation (r = {r:.3f}, {n} pairs). "
                          "This does not establish causation."])
            actions.append([f"Check the relationship between {left} and {right} on independent records."])
    if not actions:
        actions.append(["Check that the recorded rows represent the intended population before generalizing."])
    return facts, actions


def ml_section(evaluation):
    options, result = evaluation
    rows = [["Model", MODELS[options.algorithm]]]
    rows += [["Feature", f] for f in options.features]
    if options.target:
        rows += [["Target",options.target],["Training rows",result["training"]],
                 ["Testing rows",result["testing"]],["Excluded missing targets",result["excluded"]]]
        if "duplicates_excluded" in result:
            rows.append(["Excluded duplicate examples",result["duplicates_excluded"]])
    metrics = result["metrics"]
    rows.extend([k,v] for k,v in metrics.items())
    if "matrix" in result:
        rows.append(["Averages", "Precision, recall and F1 are weighted by class frequency."])
        baseline = max(map(sum,result["matrix"]))/result["testing"]
        rows.append(["Majority-class test accuracy",baseline])
        if metrics["Accuracy"] <= baseline:
            rows.append(["Caution","Accuracy does not beat predicting the most frequent test class."])
        if len(result["labels"]) <= 3:
            for label, counts in zip(result["labels"], result["matrix"]):
                rows.extend([f"Actual {label} / predicted {other}",n] for other,n in zip(result["labels"],counts))
    elif "sizes" in result:
        rows.extend([f"Cluster {i}",v] for i,v in enumerate(result["sizes"],1))
        score = metrics["Silhouette"]
        if score is None or score < .25:
            rows.append(["Caution","Separation is weak or unavailable. Review the cluster count and features."])
    elif "Flagged" in metrics:
        rows.append(["Interpretation","Positive scores flag unusual records for review and cannot establish fraud."])
        rows.extend([f"Flagged row {i}",v] for i,v,status in result["rows"][:10] if status=="Flagged")
        rows.append(["Scope","Up to 10 highest flagged scores shown."])
    else:
        score = metrics["R-squared"]
        if score is None or score <= 0:
            rows.append(["Caution","R-squared is undefined or the model does not beat the test mean baseline."])
        rows.append(["Errors","MAE and RMSE use target units. Compare their sizes with acceptable errors."])
    if options.target:
        rows.append(["Validation","One held-out split. Test results may change on new data, especially with few rows."])
    return rows

def generate(source, active, config, preview):
    from . import report_charts as charts

    cleaned = bool(source.cleanings and config.source != "original")
    if config.source == "cleaned" and not cleaned:
        raise Unavailable("Confirm a cleaning operation first.")
    frame = active if cleaned else source.original
    evaluation = source.evaluation if frame is active else None
    selected = config.sections or []
    csv = config.format == "csv"
    if csv and config.table == "data" and not preview:
        return export_csv(frame)
    if csv and config.table == "ml":
        if not evaluation:
            raise Unavailable("Train a model on the selected dataset first.")
        results = evaluation[1]
        table = pd.DataFrame(results["rows"], columns=results["columns"])
    elif csv and config.table == "data":
        table = frame
    elif csv and config.table == "quality":
        table = pd.DataFrame(quality(summary(frame)), columns=["Metric","Value"])
    elif csv:
        table = pd.DataFrame(analyze(frame)["stats"],columns=STAT_COLUMNS)
        if table.empty:
            raise Unavailable("No numeric columns for descriptive statistics.")
    if csv:
        if not preview:
            return export_csv(table)
        sample = table.iloc[:5,:12]
        return {"sections":[dict(title=config.table.title(), columns=[c[:120] for c in sample],
                rows=[[str(v)[:120] if pd.notna(v) else None for v in row]
                      for row in sample.itertuples(index=False,name=None)],
                note=f"Preview up to 5 rows and 12 columns. CSV exports all {len(table):,} rows and {len(table.columns)} columns.")]}
    a = analyze(frame)
    s = a["summary"]
    parts = []
    skipped = []
    meta = dict(title=config.title,organization=config.organization,description=config.description,
                name=source.name,version="Cleaned" if cleaned else "Original",
                date=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"))

    def add(key, columns, rows, note="", plots=None):
        if key not in selected:
            return
        if not len(rows) and not plots:
            skipped.append(SECTIONS[key])
            return
        if len(rows)>40:
            note += f" Showing 40 of {len(rows):,} rows."
        if any(isinstance(v,str) and len(v)>180 for row in rows[:40] for v in row):
            note += " Long entries shortened to 180 characters."
        limited = [[v[:140]+"..."+v[-37:] if isinstance(v,str) and len(v)>180 else scalar(v) for v in row]
                   for row in rows[:40]]
        parts.append(dict(title=SECTIONS[key],columns=columns,rows=limited,note=note,plots=plots or []))

    q = quality(s)
    add("executive", ["Indicator","Value"], q,
        f"The {meta['version'].lower()} table contains {len(frame):,} records across {len(frame.columns)} columns. "
        + ("Review incomplete records before analysis." if s["missing"] else
           "All cells are populated." if len(frame) else "Only column headers are present."))
    add("overview", ["Property","Value"], q[:2]+[[kind.title()+" columns",sum(r[1]==kind for r in a["columns"])]
        for kind in ("numeric","categorical","date")]+[["Total cells",frame.size]])
    add("columns",["Column","Type","Present","Missing"],a["columns"])
    add("quality",["Metric","Value"],q,"Completeness counts populated cells as a percentage of all cells. "
        "It is unavailable without cells and does not measure correctness.")
    add("missing",["Column","Missing","Missing (%)"],
        [[c,m,100*m/len(frame) if len(frame) else None] for c,_,_,m in sorted(a["columns"],key=lambda v:-v[3])])
    add("duplicates",["Measure","Value"],[q[3],["Rows after deduplication",len(frame)-s["duplicates"]]],
        "Identical rows across all columns are counted after their first occurrence.")
    if "cleaning" in selected:
        if cleaned:
            before = quality(summary(source.original))
            add("cleaning",["Metric","Original","Cleaned"],[[x[0],x[1],y[1]] for x,y in zip(before,q)],
                f"Changes across {source.cleanings} confirmed cleaning operations.")
        else:
            skipped.append("Cleaning Summary")
    add("statistics", STAT_COLUMNS, a["stats"],"Missing values excluded. Standard deviation uses the sample formula.")
    add("categories",["Column","Most frequent","Count","Distinct","Share (%)"],
        [[c,str(counts.index[0]),int(counts.iloc[0]),len(counts),100*int(counts.iloc[0])/int(counts.sum())]
         for c,counts in a["categories"]],"Shares exclude missing values. Ties show one leading value.")
    add("correlation",["First column","Second column","Pearson r","Pairs"],a["pairs"],
        "First 12 varying numeric columns, at least three complete pairs. Sorted by absolute correlation, not causation.")
    if "charts" in selected:
        add("charts",[],[], "Charts exclude missing inputs. Long labels may be abbreviated.",list(charts.plans(a)))
    facts, actions = findings(a)
    add("insights",["Statistical observations"],facts,"Checks cover up to six numeric and four categorical columns and three strong pairs.")
    if "ml" in selected:
        if evaluation:
            model, result = evaluation
            plots = [charts.regression(result)] if model.algorithm in {"linear","forest_reg"} else []
            if "matrix" in result:
                matrix = pd.DataFrame(result["matrix"],index=result["labels"],columns=result["labels"])
                plots.append(("confusion","Confusion matrix | Actual rows and predicted columns",matrix))
            add("ml",["Measure","Result"],ml_section(evaluation),"Latest training on this version.",plots)
        else:
            skipped.append("ML Results")
    add("recommendations",["Suggested actions"],actions)
    add("limitations",["Interpretation"],[
        ["Only the selected dataset version is represented. Column types are inferred from values."],
        ["Missing cells can affect comparisons. Outlier flags are screening rules, not proof of an error."],
        ["Correlations describe associations and cannot establish cause. Small samples may be unstable."]])
    if "data" in selected:
        width = min(50,len(frame.columns))
        height = min(len(frame),5000,50000//width)
        sample = frame.iloc[:height,:width]
        parts.append(dict(title=meta["version"]+" Data",columns=[c[:200] for c in sample],
            rows=[[scalar(v) if not isinstance(v,str) else v[:500] for v in r]
                  for r in sample.itertuples(index=False,name=None)],plots=[],
            note=f"Showing {height:,} of {len(frame):,} rows and {width} of {len(frame.columns)} columns. "
                 "Headers limited to 200 and text to 500 characters. CSV includes the full table."))
    if not parts:
        raise Unavailable("No selected section applies to this version. Check the column types, cleaning and training status.")
    if skipped:
        parts[0]["note"] += " Unavailable sections omitted: " + ", ".join(skipped) + "."
    if preview:
        return {"sections":[dict(title=p["title"],columns=p["columns"][:12],rows=[r[:12] for r in p["rows"][:5]],
                                 note=p["note"],charts=[chart[1][:180] for chart in p["plots"]]) for p in parts]}
    from .report_files import pdf, workbook
    return (pdf if config.format == "pdf" else workbook)(meta,parts)


STAT_COLUMNS = ["Column","Count","Mean","Median","Min","Max","Std dev"]

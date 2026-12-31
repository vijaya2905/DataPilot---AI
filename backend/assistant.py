"""Execute bounded Pandas operations from a validated NLP request."""
import math
import operator

import pandas as pd

from .analysis import infer, summary
from .nlp import Clarify, NUMERIC, parse

OPS = {"=": operator.eq, "==": operator.eq, "!=": operator.ne, ">": operator.gt,
       ">=": operator.ge, "<": operator.lt, "<=": operator.le}
ALIASES = {"is": "=", "equal": "=", "equals": "=", "is not": "!=",
           "more than": ">", "greater than": ">", "over": ">", "above": ">",
           "less than": "<", "under": "<", "below": "<", "at least": ">=", "at most": "<="}
NAMES = {"mean": "Average", "sum": "Sum", "min": "Minimum", "max": "Maximum", "median": "Median",
         "std":"Sample standard deviation", "var":"Sample variance"}


def number(value):
    if not math.isfinite(value):
        raise Clarify("This calculation is undefined or outside the supported numeric range.")
    return value.item() if hasattr(value, "item") else value


def filtered(frame, condition):
    if not condition:
        return frame, ""
    name, op, value = condition
    op = ALIASES.get(op, op)
    kind, values = infer(frame[name])
    if kind == "numeric":
        threshold = pd.to_numeric(value, errors="coerce")
        if not math.isfinite(threshold):
            raise Clarify("This filter needs a finite number.")
    elif kind == "date":
        if not value[:4].isdigit():
            raise Clarify("Use an ISO date such as 2026-01-15.")
        threshold = pd.to_datetime(value, utc=True, errors="coerce")
        if pd.isna(threshold):
            raise Clarify("Use a valid date such as 2026-01-15.")
    else:
        if op not in {"=", "==", "!="}:
            raise Clarify("Use = or != to compare text categories.")
        values = values.dropna().astype(str).str.strip().str.casefold()
        threshold = value.casefold()
        if not values.eq(threshold).any():
            raise Clarify("That value wasn't found. Ask for unique values of the filter column.")
    keep = OPS[op](values, threshold)
    subset = frame.loc[keep[keep].index]
    return subset, (f"Filter: {name} {op} {value}. {len(subset)} matching rows. "
                    f"{frame[name].isna().sum()} missing filter values excluded. ")


def execute(frame, query):
    data, prefix = filtered(frame, query.condition)
    op, names, group = query.intent, query.fields, query.group

    def answer(message, value=None, columns=None, rows=None):
        return dict(status="answer", operation=op, fields=names, group=group,
                    answer=prefix+message, value=value, columns=columns or [], rows=rows or [])

    if query.condition and data.empty:
        return answer("No rows matched this comparison.", 0 if op == "rows" else None)
    if len(set(names)) != len(names) or group in names:
        raise Clarify("Use a different column for each role.")
    if op in {"rows","columns","summary","duplicates","completeness"} and names:
        raise Clarify("Do you want a dataset count or a column calculation? Use 'Count rows' or 'Unique values of' with a column.")
    if op == "rows" and not group:
        return answer(f"Row count: {len(data):,}. Includes rows with missing cells.", len(data))
    if op == "columns":
        return answer(f"Column count: {len(data.columns)}.", len(data.columns))
    if op in {"summary", "completeness", "duplicates"}:
        stats = summary(data)
        percent = stats["completeness"]
        display = f"{percent:.2f}%" if percent is not None else "N/A (no cells)"
        if op == "completeness":
            return answer(f"Completeness: {display}. Non-missing cells divided by all cells, multiplied by 100.", percent)
        if op == "duplicates":
            return answer(f"Duplicate rows: {stats['duplicates']}. Counts identical rows after the first copy.", stats["duplicates"])
        return answer("Dataset summary. Duplicate counts exclude the first copy.", columns=["Metric","Value"],
                      rows=[["Rows",stats["rows"]],["Columns",stats["columns"]],["Missing cells",stats["missing"]],
                            ["Duplicates",stats["duplicates"]],["Completeness",display]])
    if op == "describe" or op.startswith(("missing","complete_rows")):
        selected = data[names] if names else data
        missing = selected.isna()
        counts = missing.sum()
        if "_rows" in op or op == "missing_percent":
            row_scope = "_rows" in op
            total = int(missing.any(axis=1).sum()) if row_scope else int(counts.sum())
            denominator = len(selected) if row_scope else selected.size
            label = "Rows with at least one missing cell" if row_scope else "Missing cells"
            if op.startswith("complete"):
                total = denominator-total
                label = "Rows with no missing cells"
            scope = ", ".join(names) if names else "all columns"
            if op.endswith("_percent"):
                if not denominator:
                    return answer("Percentage unavailable because the table has no data rows.")
                percent = 100*total/denominator
                return answer(f"{label} across {scope}: {total} of {denominator} ({percent:.2f}%).",percent)
            return answer(f"{label} across {scope}: {total}.", total)
        if op == "missing":
            total = int(counts.sum())
            return answer(f"Missing cells: {total} across {len(counts)} column(s). Showing up to 25 columns.",
                          total, ["Column","Missing"], [[k,int(v)] for k,v in counts.nlargest(25).items()])
        return answer("Column types are inferred from values. Showing up to 25 columns.",
                      columns=["Column","Type","Non-missing","Missing","Distinct non-missing"],
                      rows=[[c,infer(frame[c])[0],int(selected[c].count()),int(counts[c]),int(selected[c].nunique())]
                            for c in selected.columns[:25]])

    def numeric(name):
        kind, series = infer(frame[name])
        if kind != "numeric":
            raise Clarify(f"{name} needs numeric values for this calculation. Try 'List columns'.")
        return series.reindex(data.index).astype(float)

    if query.all_numeric and op in NUMERIC and not group and not names:
        results = []
        for column in data.columns:
            kind, values = infer(frame[column])
            if kind != "numeric":
                continue
            usable = values.reindex(data.index).dropna().astype(float)
            minimum = 2 if op in {"var","std"} else 1
            result = number(usable.agg(op)) if len(usable)>=minimum else None
            results.append([column, result, len(data)-len(usable)])
            if len(results) > 25:
                raise Clarify("More than 25 numeric columns. Ask about one column at a time.")
        if not results:
            raise Clarify("No numeric columns found. Try 'List columns'.")
        return answer(f"{NAMES[op]} for each numeric column, ignoring missing values.",
                      columns=["Column", NAMES[op], "Missing excluded"], rows=results)

    if op == "correlation":
        if len(names) != 2:
            raise Clarify("Which two numeric columns should I correlate? Name both using 'correlation between ... and ...'.")
        pair = pd.concat([numeric(c) for c in names], axis=1).dropna()
        if len(pair) < 2 or pair.nunique().min() < 2:
            raise Clarify("Correlation requires two varying columns with at least two complete pairs.")
        result = number(pair.corr(method="pearson").iloc[0,1])
        return answer(f"Pearson correlation of {names[0]} and {names[1]}: {result:.6g}. "
                      f"Used {len(pair)} pairs and excluded {len(data)-len(pair)} incomplete pairs.", result)

    if group and op in {"rows","frequency"}:
        if names:
            raise Clarify("Ask for row count by one group, or the frequency of one column.")
        names = [group]
        query.fields = names
    if len(names) != 1:
        choices = [c for c in frame.columns if c != group][:5]
        raise Clarify("Which one column should I use? Repeat the question with its exact name. "
                      "Available columns include " + ", ".join(c[:80] for c in choices) + ".")
    name = names[0]
    if op in {"unique","frequency","rows"}:
        series = data[name].dropna().astype(str)
        counts = series.value_counts()
        return answer(f"{name}: {len(counts)} distinct values. Excluded {len(data)-len(series)} missing. "
                      "Showing the 25 most frequent values at most.", len(counts), [name,"Frequency"],
                      [[k[:160],int(v)] for k,v in counts.head(25).items()])
    values = numeric(name)
    valid = values.dropna()
    if valid.empty:
        raise Clarify("There are no non-missing numbers for this calculation.")
    note = f"Used {len(valid)} rows and excluded {len(data)-len(valid)} missing values."
    if op in {"top","bottom"}:
        ordered = valid.sort_values(ascending=op=="bottom", kind="stable").head(query.limit)
        cols = [name] + [c for c in data.columns if c != name][:11]
        rows = [[int(i)+1] + [None if pd.isna(v) else str(v)[:160] for v in row]
                for i,row in data.loc[ordered.index,cols].iterrows()]
        return answer(f"{op.title()} {len(rows)} records by {name}. {note} Showing up to 12 columns.",
                      number(ordered.iloc[0]), ["Row"]+cols, rows)
    if op not in NUMERIC:
        raise Clarify("Try a numeric sum or a category frequency.")
    if group:
        pairs = pd.DataFrame({"key":data[group],"metric":values}).dropna()
        if pairs.empty:
            raise Clarify("No complete group and measurement pairs were available.")
        result = pairs.groupby("key", sort=False)["metric"].agg(op).sort_values(ascending=False)
        if op in {"std","var"}:
            result = result.dropna()
            note = " Groups with fewer than two measurements are omitted."
        else:
            note = ""
        return answer(f"{NAMES[op]} of {name} by {group}. Excluded {len(data)-len(pairs)} incomplete rows. "
                      f"Showing up to 25 of {len(result)} groups.{note}", columns=[group,NAMES[op]+" of "+name],
                      rows=[[str(k)[:160],number(v)] for k,v in result.head(25).items()])
    if op in {"std","var"} and len(valid)<2:
        raise Clarify("Sample spread requires at least two non-missing numbers.")
    result = number(valid.agg(op))
    return answer(f"{NAMES[op]} of {name}: {result:,.10g}. {note}", result)


def ask(frame, question):
    try:
        if len(frame) > 100_000 or frame.size > 1_000_000 or any(len(c)>150 for c in frame.columns):
            raise Clarify("Use up to 100,000 rows, one million cells and headers up to 150 characters.")
        return execute(frame, parse(question, list(frame.columns)))
    except Clarify as error:
        return {"status":"clarify", "answer":str(error)}
    except (ValueError, ArithmeticError, TypeError):
        return {"status":"clarify", "answer":"Check the column types and filter value. Try 'List columns'."}

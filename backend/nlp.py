"""Map short English questions to a small, closed set of operations."""
import re
from dataclasses import dataclass

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


class Clarify(ValueError):
    """A safe message asking the user to rephrase."""


# These examples describe operations only. No data is used to train the recognizer.
EXAMPLES = {
    "summary": ["give me an overview", "summarize the dataset", "dataset summary", "quick snapshot"],
    "rows": ["how many rows", "record count", "number of observations", "how many entries"],
    "columns": ["number of columns", "how many fields", "how many features"],
    "describe": ["describe columns", "list column names", "what fields are available", "data types"],
    "sum": ["sum", "grand total", "add up", "combined amount", "how much altogether"],
    "mean": ["mean", "average", "arithmetic mean", "typical average"],
    "median": ["median", "middle value", "50th percentile"],
    "min": ["minimum", "smallest", "lowest value"],
    "max": ["maximum", "largest", "highest value"],
    "missing": ["missing values", "blank cells", "null count", "how many empty cells", "gaps in data"],
    "duplicates": ["duplicate records", "repeated rows", "how many duplicates"],
    "completeness": ["data completeness", "how complete", "percentage of filled cells"],
    "unique": ["unique values", "distinct entries", "different values"],
    "frequency": ["frequency", "distribution", "most common", "how often", "value counts"],
    "correlation": ["correlation", "how strongly related", "linear relationship", "correlate"],
}
SAMPLES = [(intent, text) for intent, texts in EXAMPLES.items() for text in texts]
VECTOR = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5))
INDEX = VECTOR.fit_transform(text for _, text in SAMPLES)

RULES = {
    "std": r"(?:sample )?standard deviation|std(?: dev)?",
    "var": r"(?:sample )?variance",
    "mean": r"average|avg|mean",
    "median": r"median|middle value|50th percentile",
    "min": r"min|minimum|smallest|lowest|least",
    "max": r"max|maximum|largest|highest|greatest",
    "sum": r"sum|add up|combined|altogether",
    "missing": r"missing|empty|blanks?|nulls?|absent",
    "duplicates": r"duplicates?|duplicated|repeated",
    "completeness": r"completeness|complete|filled cells",
    "unique": r"unique|distinct|different",
    "frequency": r"frequenc(?:y|ies)|distribution|breakdown|most common|most frequent|value counts|how often",
    "correlation": r"correlation|correlated|correlate|relationship|related",
    "summary": r"summary|summari[sz]e|overview|snapshot",
}
NUMERIC = {"mean", "median", "min", "max", "sum", "std", "var"}
HELP = ("I can answer descriptive questions about this table. Try 'Dataset summary', "
        "'List columns' or 'Average' followed by a numeric column.")
COMPARISON = re.compile(
    r"\s*(>=|<=|!=|==|=|>|<|\bat least\b|\bat most\b|\bgreater than\b|\bmore than\b|"
    r"\bless than\b|\babove\b|\bbelow\b|\bover\b|\bunder\b|\bis not\b|\bis\b|\bequals?\b)\s*", re.I)


@dataclass
class Request:
    intent: str
    fields: list[str]
    group: str | None = None
    condition: tuple | None = None
    limit: int = 1
    all_numeric: bool = False


# After removing real column names and filters, reject unknown qualifiers.
# Otherwise "average revenue in London" could accidentally average every city.
VOCABULARY = set("""
a an the is are was were has have had does do can could you please me my our this that
of on in with for from per each by grouped group grouping to up between and as there
what what's which who how many much often strongly give tell show get display find
calculate compute provide return list count counts total number all any available
dataset data set table file spreadsheet sheet uploaded current whole entire overall
rows row records record entries entry observations samples fields field features
columns column values value cells cell numeric numerical categories category
quick overview summary snapshot summarize summarise describe description descriptions types type names name
sum combined amount add altogether grand mean avg average arithmetic typical median middle percentile th
min max minimum maximum lowest highest smallest largest least greatest top bottom
missing blanks blank nulls null empty absent gaps duplicates duplicate duplicated repeated
complete completeness filled percentage percent unique distinct different
frequency frequencies distribution common most frequent correlation correlated correlate
linear relationship related pearson more about look like size shape contain contains
breakdown statistics stats help out kind explain ordered sorted order compare across
each any at least one gaps correlations correlates categories including
sample standard deviation std dev variance proportion rate
report provide taken into consideration exist present given individual separately
""".split())


def normalize(text):
    return " ".join(re.findall(r"[^\W_]+", text.casefold()))


def resolve(name, columns, exact=False):
    if name in columns:
        return name
    key = normalize(name)
    matches = [c for c in columns if key and normalize(c) == key]
    if not matches and not exact and key:
        matches = [c for c in columns if f" {key} " in f" {normalize(c)} "]
    if len(matches) == 1:
        return matches[0]
    if matches:
        raise Clarify("Which column did you mean? Use the exact name in double quotes: "
                      + ", ".join(c[:80] for c in matches[:5]))
    raise Clarify("I couldn't identify that column. Try 'List columns' and use the exact name.")


def mask_columns(text, columns):
    """Prefer quoted names and longest matches, so overlapping names stay distinct."""
    hits = []
    def quoted(match):
        hits.append((match.start(), match.end(), resolve(match[1], columns, exact=True)))
        return " " * len(match[0])

    remaining = re.sub(r'"([^"]+)"', quoted, text)
    if '"' in remaining:
        raise Clarify("Use matching double quotes around each column name.")
    spans = list(re.finditer(r"[^\W_]+", remaining))
    tokens = [s[0].casefold() for s in spans]
    names = {}
    for column in columns:
        name = normalize(column)
        if name:
            names.setdefault(name, []).append(column)
    i = 0
    while i < len(tokens):
        for end in range(len(tokens), i, -1):
            key = " ".join(tokens[i:end])
            if key not in names and key.endswith("s") and key[:-1] in names:
                key = key[:-1]
            if key not in names:
                continue
            a, b = spans[i].start(), spans[end-1].end()
            if key in {"count", "sum", "total", "average", "mean", "min", "max", "median",
                       "rows", "columns", "record", "records", "value", "values", "by", "top"}:
                if i == 0 or key in {"rows", "columns", "records", "values", "by", "top"}:
                    continue
            name = names[key][0] if len(names[key]) == 1 else resolve(text[a:b], names[key])
            hits.append((a, b, name))
            i = end
            break
        else:
            i += 1
    hits.sort()
    for a, b, _ in reversed(hits):
        text = text[:a] + " @ " + text[b:]
    return " ".join(text.casefold().split()), [c for _, _, c in hits]


def classify(text):
    found = {op for op, pattern in RULES.items() if re.search(r"\b(?:" + pattern + r")\b", text)}
    if len(found) > 1:
        raise Clarify("Which calculation should I use? Ask for one operation at a time.")
    if found:
        return found.pop()
    if re.search(r"\b(?:shape|size|stats|statistics|dataset description)\b", text):
        return "summary"
    if re.search(r"\b(?:correlations?|correlates)\b", text):
        return "correlation"
    if re.search(r"\b(?:how many|number of|count)\b.*\b(?:columns?|fields?|features)\b", text) and not re.search(r"\b(?:rows?|records?)\b", text):
        return "columns"
    if re.search(r"\b(describe|descriptions?|types?|names?|list columns|list fields|which columns|what columns|what fields|show (?:me )?(?:all )?columns)\b", text):
        return "describe"
    rows = re.search(r"\b(rows?|records?|entries|observations|samples)\b", text)
    cols = re.search(r"\b(columns?|fields?|features)\b", text)
    if rows and cols:
        return "summary"
    if cols:
        return "columns"
    if rows or re.search(r"\bcount\b", text):
        return "rows"
    if re.search(r"\btotal\b", text):
        return "sum"
    scores = cosine_similarity(VECTOR.transform([text.replace("@", "")]), INDEX)[0]
    best = {}
    for (intent, _), score in zip(SAMPLES, scores):
        best[intent] = max(best.get(intent, 0), score)
    ranked = sorted(best, key=best.get, reverse=True)
    if best[ranked[0]] < .52:
        raise Clarify(HELP)
    if best[ranked[0]] - best[ranked[1]] < .12:
        raise Clarify("Which calculation do you want? Please name one operation and its column.")
    return ranked[0]


def parse(question, columns):
    text = question.strip().rstrip("?.!").strip()
    if not text or re.search(r'[;\x00-\x1f\x7f{}\x60]|__\w+__', text):
        raise Clarify(HELP)
    # Ignore syntax inside quoted labels. Never pass text to a query evaluator.
    plain = re.sub(r'"[^"]*"', lambda m: " " * len(m[0]), text)
    if re.search(r"\b(predict|forecast|why|tomorrow|future|execute|import|select|delete|drop|"
                 r"ignore|password|system|sql|python|shell|run|script|instead|not including|excluding)\b", plain, re.I):
        raise Clarify(HELP)
    condition = None
    split = re.search(r"\b(?:where|when|with|having|for(?! each))\b(?=.*(?:[<>=!]|\bis\b|\bequals?\b|"
                      r"\babove\b|\bbelow\b|\bthan\b|\bat least\b|\bat most\b|\bover\b|\bunder\b))", plain, re.I)
    if split:
        clause = text[split.end():].strip()
        protected = re.sub(r'"[^"]*"', lambda m: "_" * len(m[0]), clause)
        # Keep offsets intact for the original column and quoted comparison text.
        protected = re.sub(r"\bis(?=\s+(?:greater than|less than|more than|at least|at most|above|below|over|under)\b)",
                           "  ", protected, flags=re.I)
        match = COMPARISON.search(protected)
        if not match or COMPARISON.search(protected, match.end()):
            raise Clarify("Use one comparison, for example 'where column >= 10'.")
        name = clause[:match.start()].strip().strip('"')
        value = clause[match.end():].strip()
        if not value or len(value) > 120 or re.search(r"\b(and|or)\b", protected[match.end():], re.I):
            raise Clarify("Use one filter value. Put text values in double quotes.")
        condition = (resolve(name, columns, exact=True), match[1].casefold(), value.strip('"'))
        text = text[:split.start()].strip()
    masked, fields = mask_columns(text, columns)
    masked = re.sub(r"\b(?:no|without) (?:missing|null|empty|blank) (?:values|cells)\b",
                    "complete", masked)
    masked = masked.replace("%"," percentage ") if re.search(r"\b(missing|null|blank)\b",masked) else masked
    if re.search(r"@[^\w\s]*(?:[+*/%-])|[+*/%]|-\s*\d|\d\.\d", masked):
        raise Clarify("Use a single calculation without expressions, or an explicit 'where' filter.")
    words = set(re.findall(r"[^\W\d_]+", masked.replace("what's", "what")))
    if words - VOCABULARY:
        if fields:
            raise Clarify("I couldn't match part of the question. Check the column names or use 'where column = value'.")
        if any(re.search(r"\b(?:" + pattern + r")\b", masked) for pattern in RULES.values()):
            raise Clarify("Which column do you mean? Use the exact name in double quotes. Try 'List columns'.")
        raise Clarify(HELP)
    if re.search(r"[<>=!]|(?:\bwhere\b|\bwhen\b)", masked):
        raise Clarify("Use one filter such as 'where column = value'.")
    rank = re.search(r"\b(top|bottom|highest|lowest|largest|smallest)\s*(\d+)?\b", masked)
    if rank and (rank[2] or rank[1] in {"top","bottom"} or
                 re.search(r"\b(rows?|records?|entries|which|who|highest|lowest)\b", masked)):
        if (len(fields) == 2 and re.search(r"\bwhich @ (?:has|had|have)", masked)
                and masked.index("@") < rank.start() < masked.rindex("@")):
            fields = fields[1:]
        if (len(fields) != 1 or len(re.findall(r"\b(top|bottom|highest|lowest|largest|smallest)\b", masked)) != 1
                or re.search(r"\b(sum|total|average|avg|mean|median|per|grouped)\b", masked)):
            raise Clarify("Which one numeric column should I rank the records by?")
        n = int(rank[2] or (5 if rank[1] in {"top","bottom"} else 1))
        if not 1 <= n <= 25:
            raise Clarify("Choose a record count from 1 to 25.")
        return Request("bottom" if rank[1] in {"bottom","lowest","smallest"} else "top",
                       fields, condition=condition, limit=n)
    if re.search(r"\d", masked.replace("50th percentile","")):
        raise Clarify("Use 'where column >= value' for a comparison, or ask for top N records.")
    group = None
    grouping = re.search(r"\b(?:by|per|for each|grouped by|across)\s+@", masked)
    if grouping:
        if masked.count("@") != len(fields):
            raise Clarify("Use exact column names without placeholders.")
        group = fields.pop(masked[:grouping.start()].count("@"))
        masked = masked[:grouping.start()] + masked[grouping.end():]
    intent = classify(masked)
    row_scope = re.search(r"\b(?:rows?|records?)\b", masked)
    if intent == "missing":
        intent = "missing_rows" if row_scope else "missing"
        if re.search(r"\b(percent|percentage|rate|proportion)\b",masked):
            intent += "_percent"
    elif intent == "completeness" and row_scope:
        intent = "complete_rows_percent" if re.search(r"\b(percent|percentage|rate|proportion)\b",masked) else "complete_rows"
    elif re.search(r"\b(percent|percentage|rate|proportion)\b",masked) and intent != "completeness":
        raise Clarify("I can calculate missing-value percentages or completeness. Which do you need?")
    if group and intent not in NUMERIC | {"rows","frequency"}:
        raise Clarify("Group by one column using sum, average, median, min, max or row count.")
    if intent == "describe" and not fields and "dataset" in masked and "column" not in masked:
        intent = "summary"
    all_numeric = bool(re.search(r"\bnumer(?:ic|ical) columns\b", masked))
    return Request(intent, fields, group, condition, all_numeric=all_numeric)

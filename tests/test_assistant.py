"""Exercise the real upload, assistant and cleaning endpoints together."""
import pytest
from fastapi.testclient import TestClient

from backend.main import app

client = TestClient(app)
CSV = b"""Sales_Total,Unit Price,Sales Region,Order Date
10,2,East,2026-01-01
20,4,West,2026-01-02
20,4,West,2026-01-02
,6,East,2026-01-03
40,8,,2026-01-04
"""


def upload(data=CSV, previous=None):
    response = client.post("/api/upload?extension=csv", content=data,
                           headers={"Content-Type":"application/octet-stream", **(previous or {})})
    assert response.status_code == 200
    return {"X-Session":response.json()["token"]}


@pytest.fixture
def headers():
    return upload()


def ask(headers, question):
    response = client.post("/api/assistant/ask", headers=headers, json={"question":question})
    assert response.status_code == 200, response.text
    return response.json()


@pytest.mark.parametrize("question,expected", [
    ("How many rows are there?",5), ("Number of observations",5),
    ("How many columns does my dataset have?",4),
    ("What is the average sales total?",22.5), ("Mean of Sales_Total",22.5),
    ("What is the typical Sales_Total?",22.5),
    ("Add up sales total",90), ("Total Sales_Total",90),
    ("median of unit_price",4), ("50th percentile of Unit Price",4),
    ("Sample standard deviation of Unit Price", 5.2 ** 0.5),
    ("Variance of Unit Price", 5.2),
    ("What percentage of Sales Total is missing?", 20),
    ("How many rows have no missing values?", 3),
    ("Count rows where Unit Price is greater than 4", 2),
    ("Maximum Unit Price",8), ("Minimum Sales Total",10),
    ("How many missing values?",2), ("Null count in sales total",1),
    ("Repeated records",1), ("Data completeness",90),
    ("How many distinct values in sales region?",2),
    ("Correlation between Sales_Total and Unit Price",1),
    ('Sum of Sales_Total where Sales Region = "east"',10),
    ("Average unit price where Sales_Total >= 20",16/3),
    ("Count rows with Unit Price above 4",2),
    ("Count rows where Order Date >= 2026-01-03",2),
    ("Count rows where Sales Region != East",2),
])
def test_calculation(headers, question, expected):
    result = ask(headers, question)
    assert result["status"] == "answer", result
    assert result["value"] == pytest.approx(expected)


def test_tables(headers):
    assert ask(headers,"Dataset summary")["rows"][0] == ["Rows",5]
    assert ask(headers,"Describe Sales_Total")["rows"][0] == ["Sales_Total","numeric",4,1,3]
    assert ask(headers,"Frequency of sales region")["rows"] == [["East",2],["West",2]]
    assert ask(headers,"Average sales total by sales region")["rows"] == [["West",20],["East",10]]
    assert ask(headers,"Count rows per Sales Region")["rows"] == [["East",2],["West",2]]
    assert ask(headers,"Sum of all numeric columns")["rows"] == [["Sales_Total",90,1],["Unit Price",24,0]]
    assert [r[0] for r in ask(headers,"Top 2 records by Unit Price")["rows"]] == [5,4]
    assert ask(headers,"Lowest record by Sales_Total")["rows"][0][0] == 1
    assert ask(headers,"Highest Sales_Total")["rows"][0][0] == 5


@pytest.mark.parametrize("question", [
    "Average", "Average Sales", "Average Sales Total and Unit Price", "Sum and median unit price",
    "Average nonexistent column", "Average sales region", "Average unit price for East",
    "Total sales total in 2025", "How many people live on Mars?", "Predict tomorrow's numbers",
    "Show secrets", "SELECT * FROM data", "import os; os.system('whoami')",
    "Count rows where Unit Price > abc", "Average Unit Price where Sales Region = Mars",
    "Count rows where Unit Price > 2 or Unit Price < 8", "Top 999 records by Unit Price",
    "Top -3 Sales_Total", "Correlation of Unit Price", "Sum of Sales_Total / Unit Price",
])
def test_clarification(headers, question):
    result = ask(headers, question)
    assert result["status"] == "clarify" and "value" not in result


def test_ambiguous_normalization_and_quoted_names():
    h = upload(b"Air Temp,Air_Temp\n1,3\n2,6\n")
    assert ask(h,"Average air temp")["status"] == "clarify"
    assert ask(h,'Average "Air_Temp"')["value"] == 4.5


def test_session_replacement_and_cleaning(headers):
    path = "/api/assistant/ask"
    body = {"question":"count rows"}
    cleaned = client.post("/api/clean", headers=headers, json={"duplicates":True,"confirm":True}).json()
    new = {"X-Session":cleaned["token"]}
    assert client.post(path,headers=headers,json=body).status_code == 404
    assert ask(new,"Sum Sales_Total")["value"] == 70
    replaced = upload(b"Height\n5\n7",new)
    assert client.post(path,headers=new,json=body).status_code == 404
    assert ask(replaced,"Mean height")["value"] == 6
    assert ask(replaced,"Mean Sales_Total")["status"] == "clarify"


def test_empty_and_untrusted_content():
    h = upload(b"A,B\n")
    assert ask(h,"completeness")["value"] is None
    assert ask(h,"average A")["status"] == "clarify"
    h = upload(b"Label\n<img src=x onerror=alert(1)>\n")
    assert ask(h,"Unique values of Label")["rows"][0][0] == "<img src=x onerror=alert(1)>"


@pytest.mark.parametrize("payload", [{},None,{"question":42},{"question":"  "},{"question":"x"*401},
                                      {"question":"test","extra":"secret"}])
def test_bad_request(headers,payload):
    response = client.post("/api/assistant/ask",headers=headers,json=payload)
    assert response.status_code in {415,422}
    assert "secret" not in response.text

def test_alternative_phrases_and_zero_matches(headers):
    assert dict(ask(headers,"Compare average Unit Price across Sales Region")["rows"]) == {"West":4,"East":4}
    assert ask(headers,"Which Sales Region has the highest Sales_Total?")["rows"][0][0] == 5
    assert ask(headers,"How many rows have missing values?")["value"] == 2
    assert ask(headers,"Count rows where Unit Price < 0")["value"] == 0
    assert ask(headers,"How many columns are there?")["value"] == 4


def test_message_bounds_and_session(headers):
    path = "/api/assistant/ask"
    assert client.post(path,headers=headers,json={"question":"x"*4096}).status_code == 413
    assert client.post(path,headers=headers,json={"question":"x"*400}).status_code == 200
    assert client.post(path,headers={"X-Session":"unknown"},json={"question":"Summary"}).status_code == 404


def test_missing_rows_and_cells_are_different():
    h = upload(b"A,B\n,\n,3\n")
    assert ask(h,"Missing cells")["value"] == 3
    assert ask(h,"Rows with missing values")["value"] == 2
    assert ask(h,"Completeness")["value"] == 25

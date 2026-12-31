import csv
from io import BytesIO, StringIO
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook

from backend import main

client = TestClient(main.app)
DATA = b"Area,Count,Day\nA,1,2025-01-01\nA,1,2025-01-01\nB,,2025-01-03\nC,7,2025-01-02\n"


@pytest.fixture(autouse=True)
def reset():
    main.sessions.clear()


def upload(data=DATA, extension="csv"):
    return client.post("/api/upload", params={"extension": extension}, content=data,
                       headers={"Content-Type": "application/octet-stream"})


def session(result):
    return {"X-Session": result["token"]}


def test_statistics():
    result = upload().json()
    report = result["report"]
    assert (report["rows"], report["columns"]) == (4, 3)
    assert report["duplicates"] == report["missing"] == 1
    assert report["completeness"] == pytest.approx(100 * 11 / 12)
    assert [f["kind"] for f in report["fields"]] == ["categorical", "numeric", "date"]
    assert report["fields"][1]["stats"]["mean"] == 3
    assert report["fields"][1]["stats"]["median"] == 1


def test_preview_isolation_and_static_app():
    assert "DataPilot AI" in client.get("/").text
    sample = Path(__file__).resolve().parents[1] / "data/samples/shipments.csv"
    first = session(upload(sample.read_bytes()).json())
    second = session(upload(b"Zero,One\n001,42").json())
    assert len(client.get("/api/preview?page=2", headers=first).json()["rows"]) == 3
    assert client.get("/api/preview", headers=second).json()["rows"] == [["001", "42"]]
    assert client.get("/api/preview", headers={"X-Session": "unknown"}).status_code == 404


def test_workbook():
    book = Workbook()
    book.active.append(["Order", "Total"])
    book.active.append(["=1+1", 12])
    content = BytesIO()
    book.save(content)
    result = upload(content.getvalue(), "XLSX").json()
    assert result["report"]["missing"] == 1
    assert result["report"]["fields"][1]["stats"]["mean"] == 12


@pytest.mark.parametrize("missing,remaining", [("drop", 2), ("fill", 3)])
def test_cleaning_requires_confirmation(missing, remaining):
    headers = session(upload().json())
    options = {"missing": missing, "duplicates": True}
    preview = client.post("/api/clean", headers=headers, json=options).json()
    assert preview["before"]["rows"] == 4
    assert preview["after"]["rows"] == remaining
    assert preview["after"]["missing"] == 0
    assert len(client.get("/api/preview", headers=headers).json()["rows"]) == 4
    options["confirm"] = True
    saved = client.post("/api/clean", headers=headers, json=options).json()
    assert saved["report"]["duplicates"] == 0
    assert saved["report"]["completeness"] == 100
    assert client.get("/api/download", headers=headers).status_code == 404
    csv = client.get("/api/download", headers=session(saved))
    assert len(csv.text.splitlines()) == remaining + 1


def test_header_only():
    result = upload(b"x,y\n").json()
    assert result["report"]["completeness"] is None
    assert result["report"]["rows"] == 0


@pytest.mark.parametrize("extension", ["csv", "xlsx"])
def test_unicode_and_mixed_values(extension):
    rows = [["地域", "Menge", "Code"], ["東京", 2, "alpha"], ["Lima", 4, 3], [None, 6, "x"]]
    if extension == "xlsx":
        book = Workbook()
        for row in rows:
            book.active.append(row)
        stream = BytesIO()
        book.save(stream)
        data = stream.getvalue()
    else:
        data = "地域,Menge,Code\n東京,2,alpha\nLima,4,3\n,6,x".encode()
    fields = upload(data, extension).json()["report"]["fields"]
    assert fields[0]["name"] == "地域" and fields[0]["missing"] == 1
    assert fields[1]["stats"] == dict(sum=12, min=2, max=6, mean=4, median=4, std=2)
    assert fields[2]["kind"] == "categorical"


def test_large_upload():
    data = b"Label,Amount\n" + (b"X"*1024 + b",2\n")*19000
    report = upload(data).json()["report"]
    assert report["rows"] == 19000
    assert report["fields"][1]["stats"]["sum"] == 38000


def test_chart_reuse_and_fill(monkeypatch):
    headers = session(upload(b"Area,Units\nA,1\nA,3\nB,9\n,\n").json())
    calls = []
    original = main.chart
    def tracked(*args):
        calls.append(1)
        return original(*args)
    monkeypatch.setattr(main, "chart", tracked)
    path = "/api/chart?kind=distribution&x=Area"
    for _ in range(2):
        assert ["A", 2] in client.get(path, headers=headers).json()
    assert len(calls) == 1
    saved = client.post("/api/clean", headers=headers, json={"missing":"fill","confirm":True}).json()
    assert ["A", 3] in client.get(path, headers=session(saved)).json()
    assert len(calls) == 2
    download = client.get("/api/download", headers=session(saved))
    assert list(csv.reader(StringIO(download.content.decode("utf-8-sig"))))[-1] == ["A", "3"]


def test_startup_and_private_errors():
    with TestClient(main.app) as browser:
        home = browser.get("/")
        assert home.status_code == 200 and "frame-ancestors 'none'" in home.headers["content-security-policy"]
        result = browser.get("/api/preview?page=private-example", headers={"X-Session":"missing"})
        assert result.status_code == 422 and "private-example" not in result.text


@pytest.mark.parametrize("kind", ["bar", "line", "histogram", "distribution"])
def test_chart(kind):
    headers = session(upload().json())
    params = {"kind": kind, "x": "Count" if kind == "histogram" else "Area", "y": "Count"}
    points = client.get("/api/chart", headers=headers, params=params).json()
    if kind == "histogram":
        assert sum(v for _, v in points) == 3
    elif kind == "distribution":
        assert ["A", 2] in points
    else:
        assert ["C", 7] in points


@pytest.mark.parametrize("content,extension,status", [
    (b"", "csv", 422), (b"x,y\n1", "csv", 422), (b'"broken', "csv", 422),
    (b"\x00", "csv", 422), (b"not excel", "xlsx", 422), (DATA, "exe", 415),
    (b"x,x\n1,2", "csv", 422), (b"\xff\xfe", "csv", 422),
])
def test_invalid_files(content, extension, status):
    assert upload(content, extension).status_code == status


def test_size_limit(monkeypatch):
    assert main.MAX_BYTES == 20 * 1024 * 1024
    monkeypatch.setattr(main, "MAX_BYTES", 4)
    assert upload(b"x\n12").status_code == 200
    assert upload(b"x\n123").status_code == 413


def test_formula_escape():
    headers = session(upload(b"Label\n=1+2\n-15\n").json())
    text = client.get("/api/download", headers=headers).text
    assert "'=1+2" in text and '"-15"' in text

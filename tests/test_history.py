"""Integration tests run against the disposable store in conftest.py."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sqlite3

from fastapi.testclient import TestClient
import pytest

from backend import main
from backend.history import History

client = TestClient(main.app)
DATA = b"Place,Units\nA,3\nB,5\nB,5\nC,\n"


def upload(data=DATA,name="example.csv"):
    response = client.post("/api/upload?extension=csv",content=data,
                           headers={"Content-Type":"application/octet-stream","X-Dataset-Name":name})
    assert response.status_code == 200, response.text
    return response.json()


def headers(d):
    return {"X-Session":d["token"]}


def clean(d, **changes):
    response = client.post("/api/clean",headers=headers(d),json={"confirm":True,**changes})
    assert response.status_code == 200, response.text
    return response.json()


def restore(d):
    result = client.post("/api/versions/"+d["version_id"]+"/restore")
    assert result.status_code == 200, result.text
    return result.json()


def listing(**params):
    result = client.get("/api/history",params=params)
    assert result.status_code == 200, result.text
    return result.json()


def detail(key):
    return client.get("/api/history/"+key).json()


def delete(key, confirm=True):
    return client.request("DELETE","/api/history/"+key,json={"confirm":confirm})


def ask(d,conversation=None):
    return client.post("/api/assistant/ask",headers=headers(d),
                       json={"question":"Count rows","conversation_id":conversation})


def test_initialized_empty_and_rollback(private_history):
    assert listing()["total"] == 0
    with private_history.transaction() as db:
        assert db.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        assert db.execute("PRAGMA user_version").fetchone()[0] >= 1
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
    with pytest.raises(sqlite3.IntegrityError):
        with private_history.transaction(True) as db:
            private_history.put("reports",b"discard on rollback")
            db.execute("INSERT INTO activities VALUES('x','missing','analytics','x','x')")
    assert not list((private_history.root/"reports").iterdir())


def test_reopen_after_restart(monkeypatch,private_history):
    first = upload()
    second = clean(first,missing="fill",duplicates=True)
    assert first["version"] == 1 and second["version"] == 2
    saved = detail(second["version_id"])
    assert saved["changes"]["before"]["missing"] == 1
    assert saved["changes"]["after"]["missing"] == 0
    assert saved["changes"]["affected_records"] == 2
    assert saved["changes"]["filled_cells"] == 1
    assert saved["changes"]["removed_rows"] == 1
    assert "Units" in saved["changes"]["affected_columns"]
    client.put("/api/preferences",json={"theme":"light"})
    main.clear_sessions()
    monkeypatch.setattr(main,"store",History(private_history.root))
    assert client.get("/api/storage").json()["theme"]=="light"
    assert listing()["total"]==2
    assert restore(first)["report"]["rows"] == 4
    again = restore(second)
    assert again["report"]==second["report"]
    assert again["original"]["missing"] == 1
    assert float(client.get("/api/preview",headers=headers(again)).json()["rows"][-1][1])==5


def test_history_search_injection_and_pages():
    for i in range(14):
        upload(name=f"Example-{i}.csv")
    assert len(listing()["items"])==12
    assert len(listing(page=2)["items"])==2
    assert listing(q="EXAMPLE-13",category="upload")["total"]==1
    assert listing(q="' OR 1=1 --")["total"]==0
    assert listing(end="2000-01-01")["total"]==0
    assert listing(start="2000-01-01")["counts"]["upload"]==14
    for params in [{"page":0},{"category":"unknown"},{"start":"not-a-date"},{"start":"2026-01-01","end":"2020-01-01"}]:
        assert client.get("/api/history",params=params).status_code==422


def test_chart_history_isolation():
    d = upload()
    url = "/api/chart?kind=bar&x=Place&y=Units"
    points = client.get(url,headers=headers(d)).json()
    client.get(url,headers=headers(d))
    history = listing(category="analytics")
    assert history["total"]==1
    record = detail(history["items"][0]["id"])
    assert record["points"]==points
    assert record["config"]=={"kind":"bar","x":"Place","y":"Units"}
    assert restore(d)["analysis"]["points"]==points
    cleaned = clean(d,duplicates=True)
    assert restore(cleaned)["analysis"] is None
    assert delete(record["id"]).status_code==200
    assert restore(d)["analysis"] is None


def test_model_results_are_not_executable():
    raw = (Path(__file__).resolve().parents[1]/"data/samples/regression.csv").read_bytes()
    d = upload(raw)
    config = {"algorithm":"linear","target":"Output","features":["Hours","Team"]}
    result = client.post("/api/ml/train",headers=headers(d),json=config).json()
    values = {"values":{"Hours":12,"Team":"B"}}
    prediction = client.post("/api/ml/predict",headers=headers(d),json=values).json()
    record = detail(result["training_id"])
    assert record["report"]["metrics"]==result["metrics"]
    assert record["predictions"][0]["prediction"]==prediction["prediction"]
    main.clear_sessions()
    restored = restore(d)
    assert restored["training"]["saved"] is True
    assert client.post("/api/ml/predict",headers=headers(restored),json=values).status_code==409
    next_version = clean(restored,missing="fill")
    assert restore(next_version)["training"] is None
    assert delete(result["training_id"]).status_code==200
    assert restore(d)["training"] is None


def test_chats_are_bound_to_versions():
    d = upload()
    key = ask(d).json()["conversation_id"]
    path = "/api/conversations/"+key
    assert ask(d,key).status_code==200
    assert len(client.get(path).json()["messages"])==4
    assert client.patch(path,json={"title":"Review"}).json()["title"]=="Review"
    assert listing(q="Review")["total"]==1
    second = clean(d,duplicates=True)
    assert ask(second,key).status_code==404
    assert ask(restore(d),key).status_code==200
    assert delete(key,False).status_code==409
    assert delete(key).status_code==200
    assert client.get(path).status_code==404


def test_report_download_and_missing_file(private_history):
    d = upload()
    cleaned = clean(d,duplicates=True)
    config = {"format":"csv","source":"original","title":"Original export"}
    generated = client.post("/api/reports/download",json=config,headers=headers(cleaned))
    assert generated.status_code==200
    record = listing(category="reports")["items"][0]
    assert record["version_id"]==d["version_id"]
    assert detail(record["id"])["bytes"]==len(generated.content)
    url = "/api/reports/"+record["id"]+"/file"
    assert client.get(url).content==generated.content
    next((private_history.root/"reports").iterdir()).unlink()
    assert client.get(url).status_code==404
    assert delete(record["id"]).status_code==200


def test_deduplication_and_shared_blob_deletion(private_history):
    with ThreadPoolExecutor(3) as workers:
        items = list(workers.map(lambda _:upload(),range(3)))
    assert len({d["version_id"] for d in items})==1
    other = upload(name="Copy.csv")
    assert len(list((private_history.root/"datasets").iterdir()))==1
    assert delete(items[0]["version_id"]).status_code==200
    assert restore(other)["report"]["rows"]==4
    assert delete(other["version_id"]).status_code==200
    assert client.get("/api/storage").json()["datasets"]==0


def test_traversal_and_missing_dataset(private_history):
    d = upload(name="..%2F..%2Fprivate%2Fexample.csv")
    assert d["name"]=="example.csv"
    path = "/api/versions/"+d["version_id"]+"/restore"
    next((private_history.root/"datasets").iterdir()).unlink()
    assert client.post(path).status_code==404
    with private_history.transaction(True) as db:
        db.execute("UPDATE dataset_versions SET path='../secret'")
    assert client.post(path).status_code==409
    assert delete(d["version_id"]).status_code==409
    assert client.get("/api/reports/..%5Csecret/file").status_code==422
    assert listing()["total"]==1


def test_delete_version_then_dataset(private_history):
    d = upload()
    v = clean(d,missing="drop")
    newer = clean(v,duplicates=True)
    assert delete(v["version_id"]).status_code==409
    assert delete(newer["version_id"]).status_code==200
    assert delete(v["version_id"]).status_code==200
    original = restore(d)
    ask(original)
    client.post("/api/reports/download",headers=headers(original),json={"format":"csv"})
    assert delete(d["version_id"]).status_code==200
    assert listing()["total"]==0
    assert client.get("/api/storage").json()["reports"]==0
    assert client.get("/api/preview",headers=headers(original)).status_code==404
    with private_history.transaction() as db:
        assert db.execute("SELECT count(*) FROM messages").fetchone()[0]==0

def test_locked_file_preserves_dataset(private_history,monkeypatch):
    d = upload()
    original = Path.rename
    def simulate_lock(path,target):
        if path.parent == private_history.root/"datasets":
            raise PermissionError("File busy")
        return original(path,target)
    monkeypatch.setattr(Path,"rename",simulate_lock)
    assert delete(d["version_id"]).status_code==503
    assert restore(d)["report"]["rows"]==4
    usage = client.get("/api/storage").json()
    assert usage["records"]>=3 and usage["activities"]==1


def test_history_of_excel_and_conversation_pages():
    from io import BytesIO
    from datetime import datetime
    from openpyxl import Workbook
    book = Workbook()
    book.active.append(["Start","Value"])
    book.active.append([datetime(2026,1,2),5])
    book.active.append([datetime(2026,1,3),None])
    stream = BytesIO()
    book.save(stream)
    uploaded = client.post("/api/upload?extension=xlsx",content=stream.getvalue(),
        headers={"Content-Type":"application/octet-stream","X-Dataset-Name":"log.xlsx"}).json()
    version = clean(uploaded,missing="fill")
    assert restore(version)["report"]==version["report"]
    key = ask(version).json()["conversation_id"]
    for _ in range(20):
        assert ask(version,key).status_code==200
    url = "/api/conversations/"+key
    assert len(client.get(url).json()["messages"])==40
    assert len(client.get(url+"?page=2").json()["messages"])==2


@pytest.mark.parametrize("fmt",["pdf","xlsx","csv"])
def test_reports_survive_database_reopen(fmt,private_history,monkeypatch):
    d = upload()
    config = {"format":fmt}
    if fmt!="csv":
        config["sections"]=["quality"]
    body = client.post("/api/reports/download",headers=headers(d),json=config)
    assert body.status_code==200
    main.clear_sessions()
    monkeypatch.setattr(main,"store",History(private_history.root))
    key = listing(category="reports")["items"][0]["id"]
    assert client.get(f"/api/reports/{key}/file").content==body.content
    assert delete(key).status_code==200
    assert client.get("/api/storage").json()["reports"]==0

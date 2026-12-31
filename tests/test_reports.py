"""Exercise real report downloads, reopen files and check their source values."""
import csv
from io import BytesIO, StringIO
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from pypdf import PdfReader

from backend.main import app

client = TestClient(app)
sample = Path(__file__).resolve().parents[1] / "data/samples"
DATA = b"Team,Units,Hours,Date\nA,1,2,2025-01-01\nB,3,6,2025-01-02\nB,3,6,2025-01-02\nA,,8,2025-01-03\n"


def upload(data=DATA, name="metrics.csv"):
    response = client.post("/api/upload?extension=csv",content=data,
                           headers={"Content-Type":"application/octet-stream","X-Dataset-Name":name})
    assert response.status_code == 200
    return {"X-Session":response.json()["token"]}


def report(h, fmt="pdf", preview=False, **options):
    response = client.post("/api/reports/"+("preview" if preview else "download"),
                           headers=h,json={"format":fmt, **options})
    assert response.status_code == 200, response.text[:300]
    return response


def read_csv(h, **options):
    return list(csv.reader(StringIO(report(h,"csv",**options).content.decode("utf-8-sig"))))


def test_pdf_branding_pages_and_unicode():
    response = report(upload(),title="Résumé Ω <Study>",organization="R&D",description="Cost & volume")
    assert response.headers["content-type"] == "application/pdf"
    assert response.content.startswith(b"%PDF-")
    pages = PdfReader(BytesIO(response.content)).pages
    assert len(pages) >= 2
    text = "\n".join(p.extract_text() for p in pages)
    for label in ("DataPilot AI","Résumé Ω <Study>","metrics.csv","Page 1","Executive Summary","Pearson","Median"):
        assert label in text
    assert sum(len(p.images) for p in pages) >= 5


def test_excel_and_custom_sections():
    h = upload()
    doc = report(h,"xlsx",sections=["statistics","charts","quality"])
    book = load_workbook(BytesIO(doc.content))
    assert book.sheetnames == ["Data Quality","Descriptive Statistics","Charts"]
    assert book["Descriptive Statistics"]["C7"].value == pytest.approx(7/3)
    assert book["Data Quality"]["B9"].value == 1
    assert book["Data Quality"]["B10"].value == 1
    assert book["Data Quality"]["B11"].value == 93.75
    assert book["Data Quality"].freeze_panes == "B7"
    assert book["Data Quality"].auto_filter.ref
    assert book["Charts"]._charts and book["Charts"]._images
    pdf = report(h,sections=["missing"])
    text = PdfReader(BytesIO(pdf.content)).pages[0].extract_text()
    assert "Missing Values" in text and "Executive Summary" not in text


def test_csv_and_cleaned_snapshot():
    original = upload()
    cleaned = client.post("/api/clean",headers=original,
                          json={"duplicates":True,"missing":"drop","confirm":True}).json()
    h = {"X-Session":cleaned["token"]}
    assert read_csv(h,source="original") == list(csv.reader(StringIO(DATA.decode())))
    assert len(read_csv(h,source="cleaned")) == 3
    assert float(read_csv(h,table="statistics")[1][2]) == 2
    assert float(read_csv(h,table="quality")[-1][1]) == 100
    assert client.post("/api/reports/download",headers=original,json={}).status_code == 404
    book = load_workbook(BytesIO(report(h,"xlsx",sections=["cleaning","data"]).content))
    assert book["Cleaning Summary"]["B7"].value == 4
    assert book["Cleaning Summary"]["C7"].value == 2
    assert book["Cleaned Data"].max_row == 8


def test_charts_require_valid_dates_and_measurements():
    titles = report(upload(),preview=True,sections=["charts"]).json()["sections"][0]["charts"]
    assert any("Daily mean" in title for title in titles)
    no_time = upload(b"Group,Depth\nX,1\nY,2\nZ,3\n")
    titles = report(no_time,preview=True,sections=["charts"]).json()["sections"][0]["charts"]
    assert not any("Daily mean" in title for title in titles)
    assert any("interval" in title for title in titles)


def test_injection_and_safe_filename():
    h = upload(b"=Name,Amount\n=1+1,-42\n +SUM(1),2\n@item,4\n",r"..%2Fsecret%2Fevil%0D%0A.csv")
    doc = report(h,"xlsx",sections=["data"],title="=1+1")
    assert doc.headers["content-disposition"] == 'attachment; filename="DataPilot-report.xlsx"'
    sheet = load_workbook(BytesIO(doc.content)).active
    assert "secret" not in sheet["A3"].value
    assert all(c.data_type != "f" for row in sheet for c in row)
    rows = read_csv(h)
    assert all(r[0].startswith("'") for r in rows)
    assert rows[1][1] == "-42"


@pytest.mark.parametrize("config", [
    {"format":"exe"},{"sections":[]},{"sections":["arbitrary"]},{"source":"cleaned"},
    {"format":"csv","table":"ml"},{"format":"csv","sections":["quality"]},
    {"title":" "},{"organization":"a"*101},{"path":"../test"},{"sections":["ml"]},
])
def test_invalid_config(config):
    assert client.post("/api/reports/download",headers=upload(),json=config).status_code == 422


def test_missing_session_empty_and_long_columns():
    assert client.post("/api/reports/preview",json={}).status_code == 422
    assert client.post("/api/reports/download",headers={"X-Session":"invalid"},json={}).status_code == 404
    h = upload(b"A,B\n")
    assert report(h).content.startswith(b"%PDF")
    assert read_csv(h) == [["A","B"]]
    assert report(h,preview=True,sections=["quality"]).json()["sections"][0]["rows"][-1][1] is None
    data = (",".join("long"*65+str(i) for i in range(55))+"\n"+",".join("1" for i in range(55))).encode()
    response = report(upload(data),sections=["columns","statistics"])
    pages = PdfReader(BytesIO(response.content)).pages
    assert len(pages)>1
    assert "40 of 55" in pages[0].extract_text()


@pytest.mark.parametrize("file,algorithm,features,target,metric",[
    ("regression","linear",["Hours","Team"],"Output","RMSE"),
    ("classification","forest_class",["Length","Surface"],"Grade","Accuracy"),
    ("clustering","kmeans",["Width","Height"],None,"Clusters"),
    ("anomaly","isolation",["Temperature","Pressure"],None,"Flagged"),
])
def test_ml_results(file,algorithm,features,target,metric):
    h = upload((sample/(file+".csv")).read_bytes())
    result = client.post("/api/ml/train",headers=h,json=dict(algorithm=algorithm,features=features,target=target)).json()
    preview = report(h,preview=True,sections=["ml"]).json()
    assert preview["sections"][0]["title"] == "ML Results"
    sheet = load_workbook(BytesIO(report(h,"xlsx",sections=["ml"]).content)).active
    rows = dict(sheet.iter_rows(min_row=7,max_col=2,values_only=True))
    assert rows[metric] == pytest.approx(result["metrics"][metric])
    if algorithm=="linear":
        assert sheet._images
    if algorithm=="forest_class":
        assert any(str(k).startswith("Actual ") for k in rows)
    assert len(read_csv(h,table="ml")) == len(result["rows"])+1

def test_repeated_cleaning_preserves_original_and_isolates_ml():
    raw = (sample/"regression.csv").read_bytes()
    headers = upload(raw)
    for choice in ({"missing":"fill"},{"duplicates":True}):
        saved = client.post("/api/clean",headers=headers,json={**choice,"confirm":True}).json()
        headers = {"X-Session":saved["token"]}
    assert read_csv(headers,source="original") == list(csv.reader(StringIO(raw.decode())))
    result = client.post("/api/ml/train",headers=headers,
                         json={"algorithm":"linear","features":["Hours","Team"],"target":"Output"})
    assert result.status_code == 200
    assert report(headers,source="cleaned",sections=["ml"]).content.startswith(b"%PDF-")
    assert client.post("/api/reports/download",headers=headers,
                       json={"source":"original","format":"csv","table":"ml"}).status_code == 422


def test_insights_and_preview_numbers():
    headers = upload(b"Cost,Units\n1,2\n2,4\n3,6\n4,8\n100,200\n")
    result = report(headers,preview=True,sections=["insights","correlation","recommendations"]).json()
    sections = {part["title"]:part for part in result["sections"]}
    assert sections["Correlation Analysis"]["rows"][0][2] == pytest.approx(1)
    facts = str(sections["Insights"]["rows"])
    assert "1 potential outlier" in facts and "100" in facts
    assert "Verify" in str(sections["Recommendations"]["rows"])


def test_schema_variation_and_csv_width():
    raw = (",".join(f"X{i}" for i in range(51))+"\n"+",".join("2" for _ in range(51))).encode()
    h = upload(raw)
    assert len(read_csv(h)[0]) == 51
    assert len(read_csv(h,table="statistics")) == 52
    preview = report(h,"xlsx",preview=True,sections=["data"]).json()["sections"][0]
    assert "50 of 51" in preview["note"]
    assert len(preview["columns"]) == 12
    assert load_workbook(BytesIO(report(h,"xlsx",sections=["data"]).content)).active.max_column == 50

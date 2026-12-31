"""DataPilot API with temporary live sessions and persistent local history."""
import csv
import json
import sqlite3
from datetime import date
from pathlib import Path
from secrets import token_urlsafe
from threading import Lock, RLock
from time import monotonic
from typing import Annotated, Literal
from urllib.parse import unquote

from fastapi import FastAPI, Header, HTTPException, Query, Request, Response, Path as ApiPath
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from fastapi.concurrency import run_in_threadpool
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, StrictBool
from threadpoolctl import threadpool_limits

from . import assistant, ml, reports
from .analysis import chart, clean, profile, summary
from .datasets import MAX_BYTES, InvalidDataset, export_csv, read_table
from .history import History
from .database import StorageError

app = FastAPI(title="DataPilot AI", docs_url=None, redoc_url=None)
store = History(Path(__file__).resolve().parents[1] / "data" / "private")
versions = {}
training_ids = {}
sessions = {}
models = {}
sources = {}
reporting = Lock()
training = Lock()
answering = Lock()
lock = RLock()


@app.exception_handler(RequestValidationError)
async def validation_error(request, error):
    # Never echo request bodies, header values, uploaded data or internal paths.
    issue = error.errors()[0]
    field = issue["loc"][-1] if issue.get("loc") else None
    if field not in {"format","title","sections","table","source","features","target","clusters",
                     "algorithm","page","start","end","category","missing","description","organization"}:
        field = "request"
    return JSONResponse({"detail":f"Invalid {field}. Check the required fields and limits."},status_code=422)


@app.exception_handler(StorageError)
async def storage_error(request, error):
    return JSONResponse({"detail":str(error)}, status_code=error.status)


@app.exception_handler(sqlite3.Error)
@app.exception_handler(OSError)
async def database_error(request, error):
    return JSONResponse({"detail":"Local storage unavailable. Check disk space, permissions and file locks."},status_code=503)


@app.middleware("http")
async def prevent_caching(request: Request, call_next):
    host = request.url.hostname
    testing = request.client and request.client.host == "testclient" and host == "testserver"
    if host not in {"localhost","127.0.0.1","::1"} and not testing:
        return JSONResponse({"detail":"Use a loopback address."},status_code=400)
    origin = request.headers.get("origin")
    if request.url.path.startswith("/api/") and (request.headers.get("sec-fetch-site") == "cross-site"
            or (origin and origin != f"{request.url.scheme}://{request.url.netloc}")):
        return JSONResponse({"detail":"Open DataPilot locally."},status_code=403)
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


def discard(token):
    versions.pop(token, None)
    training_ids.pop(token, None)
    sessions.pop(token, None)
    models.pop(token, None)
    sources.pop(token, None)


def clear_sessions():
    with lock:
        for token in list(versions):
            discard(token)


def version_for(token):
    with lock:
        current(token)
        return versions[token]["id"]


def expire():
    for token, (timestamp, _) in list(sessions.items()):
        if monotonic() - timestamp >= 3600:
            discard(token)


def current(token):
    with lock:
        expire()
        if token not in sessions:
            raise HTTPException(404, "Session expired. Upload the dataset again.")
        frame = sessions[token][1]
        sessions[token] = (monotonic(), frame)
        return frame


def save(frame, previous=None, name="Dataset", upload_data=None, changes=None, restored=None):
    counts = changes["after"] if changes else summary(frame)
    report = profile(frame,counts)
    token = token_urlsafe(32)
    with lock:
        expire()
        if changes and previous not in sessions:
            raise HTTPException(409, "Dataset changed. Refresh your selection.")
        extras = {}
        if changes:
            origin = sources[previous].cleaned()
            version = store.cleaned(versions[previous]["id"],frame,changes)
        elif restored:
            version,original,_,depth,change,training_result,analysis = restored
            origin = reports.Source(version["name"],original,depth)
            extras.update(original=summary(original) if depth else counts,comparison=change,analysis=analysis,training=None)
            if training_result:
                key,config,results = training_result
                training_ids[token] = key
                origin.evaluation = (ml.Training(**config),results)
                extras["training"] = dict(id=key,config=config,report=results,saved=True)
        else:
            origin = reports.Source(name, frame)
            version = store.upload(name,*upload_data,counts)
        discard(previous)
        if len(sessions) >= 8:
            oldest = min(sessions, key=lambda key: sessions[key][0])
            discard(oldest)
        sessions[token] = (monotonic(), frame)
        sources[token] = origin
        versions[token] = version
    return dict(token=token, report=report, name=version["name"], dataset_id=version["dataset_id"],
                version_id=version["id"],version=version["number"],**extras)


def parse(data, extension, previous, name):
    try:
        frame = read_table(data, extension)
    except UnicodeDecodeError as error:
        raise HTTPException(422, "Save the CSV as UTF-8 and try again.") from error
    except csv.Error as error:
        raise HTTPException(422, "Check CSV quoting and the length of individual fields.") from error
    except InvalidDataset as error:
        raise HTTPException(422, str(error)) from error
    except Exception as error:
        raise HTTPException(422, "Cannot read file. Use a UTF-8 CSV or valid XLSX workbook.") from error
    return save(frame,previous,name=name,upload_data=(extension,data))


@app.post("/api/upload")
async def upload(request: Request, extension: str, x_session: str | None = Header(None)):
    if extension.lower() not in {"csv", "xlsx"}:
        raise HTTPException(415, "Only CSV and XLSX are accepted.")
    if request.headers.get("content-type") != "application/octet-stream":
        raise HTTPException(415, "Send the file as raw binary data.")
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > MAX_BYTES:
            raise HTTPException(413, "File exceeds 20 MB.")
        data.extend(chunk)
    name = reports.basename(unquote(request.headers.get("X-Dataset-Name", "Dataset")[:3072]))
    return await run_in_threadpool(parse, data, extension.lower(), x_session, name)


@app.get("/api/preview")
def preview(x_session: str = Header(), page: int = Query(1, ge=1)):
    frame = current(x_session)
    start = (page - 1) * 10
    rows = frame.iloc[start:start + 10]
    return {"rows": [[None if v is None else str(v) for v in row]
                     for row in rows.where(rows.notna(), None).itertuples(index=False, name=None)]}


@app.get("/api/chart")
def plot(kind: Literal["bar", "line", "histogram", "distribution"], x: str,
         y: str | None = None, x_session: str = Header()):
    try:
        version = version_for(x_session)
        config = dict(kind=kind,x=x,y=y if kind in {"line","bar"} else None)
        points = store.saved_chart(version,config)
        if points is None:
            points = chart(current(x_session), kind, x, y)
            store.analysis(version_for(x_session),config,points)
        return points
    except (KeyError, ValueError, OverflowError, IndexError) as error:
        raise HTTPException(422, "Choose compatible columns or a different chart.") from error


class Options(BaseModel):
    duplicates: StrictBool = False
    missing: Literal["keep", "drop", "fill"] = "keep"
    confirm: StrictBool = False


@app.post("/api/clean")
def cleaning(options: Options, x_session: str = Header()):
    frame = current(x_session)
    if not options.duplicates and options.missing == "keep":
        raise HTTPException(422, "Select a cleaning operation.")
    audit = {}
    result = clean(frame, options.duplicates, options.missing, audit if options.confirm else None)
    changes = dict(before=summary(frame), after=summary(result))
    if options.confirm:
        changes.update(save(result,x_session,changes=dict(**changes,**audit,
                            operation=options.model_dump(exclude={"confirm"}))))
    return changes


@app.get("/api/download")
def download(x_session: str = Header()):
    return Response(export_csv(current(x_session)), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="datapilot.csv"'})


@app.post("/api/assistant/ask")
async def ask_dataset(request: Request, x_session: str = Header()):
    frame = await run_in_threadpool(current,x_session)
    if request.headers.get("content-type", "").split(";")[0].strip() != "application/json":
        raise HTTPException(415, "Send a JSON question.")
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > 4096:
            raise HTTPException(413, "Question request exceeds 4 KB.")
        body.extend(chunk)
    try:
        payload = json.loads(body)
        if not isinstance(payload, dict) or set(payload) not in ({"question"},{"question","conversation_id"}):
            raise ValueError
        chat_id = payload.get("conversation_id")
        if chat_id is not None and (not isinstance(chat_id,str) or len(chat_id)!=32 or
                                    any(c not in "0123456789abcdef" for c in chat_id)):
            raise ValueError
        question = payload["question"]
        if not isinstance(question, str) or not question.strip() or len(question) > 400:
            raise ValueError
        question.encode("utf8")
    except (ValueError, RecursionError):
        raise HTTPException(422, "Send one question of 1 to 400 characters.") from None
    if not answering.acquire(blocking=False):
        raise HTTPException(429, "Another question is being processed. Try again shortly.")
    try:
        result = await run_in_threadpool(assistant.ask, frame, question)
        version = await run_in_threadpool(version_for,x_session)
        result["conversation_id"] = await run_in_threadpool(store.exchange,version,
                                                            chat_id,question,result)
        return result
    finally:
        answering.release()


@app.post("/api/ml/train")
def train_model(options: ml.Training, x_session: str = Header()):
    frame = current(x_session)
    if not training.acquire(blocking=False):
        raise HTTPException(429, "Training is in progress. Try again shortly.")
    try:
        with threadpool_limits(limits=1):
            report, saved = ml.train(frame, options)
        with lock:
            if x_session not in sessions:
                raise HTTPException(409, "Dataset changed during training. Train again.")
            training_id = store.model(version_for(x_session),options.model_dump(),report,
                                      reports.MODELS[options.algorithm])
            training_ids[x_session] = training_id
            models.pop(x_session, None)
            if saved:
                models[x_session] = saved
            sources[x_session].evaluation = (options, report)
        return dict(report,training_id=training_id)
    except ml.InvalidML as error:
        raise HTTPException(422, str(error)) from error
    except (ValueError, ArithmeticError) as error:
        raise HTTPException(422, "Check feature values and select more varied data.") from error
    finally:
        training.release()


@app.post("/api/ml/predict")
def predict(options: ml.Prediction, x_session: str = Header()):
    current(x_session)
    with lock:
        saved = models.get(x_session)
        training_id = training_ids.get(x_session)
    if saved is None:
        raise HTTPException(409, "Train a supervised model for this dataset first.")
    try:
        prediction = ml.predict(saved, options.values)
        with lock:
            if models.get(x_session) is not saved:
                raise HTTPException(409,"The model changed. Predict again.")
            store.prediction(training_id,options.values,prediction)
        return prediction
    except ml.InvalidML as error:
        raise HTTPException(422, str(error)) from error


def make_report(token, config, preview):
    frame = current(token)
    with lock:
        source = sources.get(token)
        if source is None:
            raise HTTPException(409, "Dataset changed. Refresh the report.")
        evaluation = source.evaluation
    if not reporting.acquire(blocking=False):
        raise HTTPException(429, "Another report is being prepared. Try again shortly.")
    try:
        result = reports.generate(source, frame, config, preview)
        with lock:
            if sources.get(token) is not source or source.evaluation is not evaluation:
                raise HTTPException(409, "Dataset or model changed. Regenerate the report.")
            if not preview:
                version = versions[token]
                store.report(version["original_id"] if config.source=="original" else version["id"],config,result)
        if preview:
            return result
        return Response(result, media_type=reports.MIME[config.format],
                        headers={"Content-Disposition": f'attachment; filename="DataPilot-report.{config.format}"'})
    except reports.Unavailable as error:
        raise HTTPException(422, str(error)) from None
    except HTTPException:
        raise
    except (OSError,sqlite3.Error,StorageError):
        raise
    except Exception:
        raise HTTPException(500, "Report generation failed. Try fewer sections or a smaller table.") from None
    finally:
        reporting.release()


@app.post("/api/reports/preview")
def report_preview(config: reports.Config, x_session: str = Header()):
    return make_report(x_session, config, True)


@app.post("/api/reports/download")
def report_download(config: reports.Config, x_session: str = Header()):
    return make_report(x_session, config, False)


RecordId = Annotated[str, ApiPath(pattern="^[a-f0-9]{32}$")]
Page = Annotated[int, Query(ge=1,le=1_000_000)]


@app.get("/api/history")
def history(q: str = Query("",max_length=120), page: Page = 1,
            category: Literal["upload","cleaning","analytics","ml","assistant","reports"] | None = None,
            start: date | None = None, end: date | None = None):
    if start and end and start > end:
        raise HTTPException(422,"The start date must not be later than the end date.")
    return store.listing(q.strip(),category,start,end,page)


@app.get("/api/history/{key}")
def details(key: RecordId):
    return store.detail(key)


@app.post("/api/versions/{key}/restore")
def restore(key: RecordId, x_session: str | None = Header(None)):
    with lock:
        snapshot = store.restore(key)
        return save(snapshot[2],x_session,restored=snapshot)


@app.get("/api/conversations/{key}")
def messages(key: RecordId, page: Page = 1):
    return store.conversation(key,page)


class Rename(BaseModel):
    title: str


@app.patch("/api/conversations/{key}")
def rename(key: RecordId, options: Rename):
    title = options.title.strip()
    if not title.isprintable() or not 1 <= len(title) <= 100:
        raise HTTPException(422,"Choose a conversation name of 1 to 100 characters.")
    store.rename(key,title)
    return {"title":title}


@app.get("/api/reports/{key}/file")
def saved_report(key: RecordId):
    fmt,content = store.download(key)
    return Response(content,media_type=reports.MIME[fmt],headers={
        "Content-Disposition":f'attachment; filename="DataPilot-report.{fmt}"'})


class Deletion(BaseModel):
    confirm: StrictBool


@app.delete("/api/history/{key}")
def delete_activity(key: RecordId, options: Deletion):
    if not options.confirm:
        raise HTTPException(409,"Confirm removal first.")
    with lock:
        removed = store.delete(key)
        for token,version in list(versions.items()):
            if version["id"] in removed:
                discard(token)
            elif training_ids.get(token) == key:
                models.pop(token,None)
                training_ids.pop(token,None)
                sources[token].evaluation = None
    return {"removed_versions":removed}


@app.get("/api/storage")
def storage():
    return store.storage()


class Preferences(BaseModel):
    theme: Literal["light","dark"]


@app.put("/api/preferences")
def preferences(options: Preferences):
    store.theme(options.theme)
    return options


app.mount("/", StaticFiles(directory=Path(__file__).resolve().parents[1] / "frontend",
                          html=True), name="frontend")

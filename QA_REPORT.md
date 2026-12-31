# DataPilot AI | Phase 10 quality review

**Decision** — Suitable for local portfolio demonstrations with synthetic data. Publishing the source requires a final Git file review. Public hosting is blocked by the single-user security and storage design.

## Automated evidence

Windows, Python 3.15.3. The original suite passed 123 tests in 41.76 s with a test-client deprecation warning. The expanded suite initially had one incorrect assertion that assumed unquoted CSV. Reading the download with Python's CSV reader verified the actual cell values. A further test covers a constant holdout and copied targets.

| Final project environment | Collected | Passed | Failed | Skipped | Time |
|---|---:|---:|---:|---:|---:|
| pytest | 134 | 134 | 0 | 0 | 45.85 s |
| Fresh temporary Windows venv | 134 | 134 | 0 | 0 | 30.31 s |

The clean environment installed wheels from requirements.txt, passed pip check and ran the same suite including FastAPI startup. The two times describe separate runs and do not establish a suite speedup.

Reproduce from the repository root after [installation](README.md#start-on-windows).

```powershell
.\.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider --tb=short -ra
.\.venv\Scripts\python.exe -m pip check
Get-ChildItem frontend/*.js | ForEach-Object { node --check $_.FullName }
```

Node is optional for syntax checks. All frontend scripts passed that check. The project environment passed pip check. Tests used temporary stores and synthetic inputs.

| Area | Evidence |
|---|---|
| API and data | Startup, empty and invalid inputs, limits, 19,000-row CSV of about 18.6 MiB, mixed Unicode CSV/XLSX, pagination, independent sessions, sums, ranges, means, median, sample deviation and completeness |
| Cleaning and analytics | Preview and explicit confirmation, median and category mode checked in a downloaded CSV, removal of duplicates, original preservation, histogram counts, group means, frequencies and separate chart results after cleaning |
| ML | Linear and forest regression errors recalculated from holdout rows, weighted classification metrics checked against the confusion matrix, K-Means, Isolation Forest, prediction inputs, train-only preprocessing, repeatability, constant holdout and invalidation |
| Assistant | Alternative wording, spaces and underscores, sample variance and deviation, missing percentages, complete rows, comparisons, group summaries, correlation, unsupported and ambiguous requests |
| Reports | PDF text and pagination via pypdf, workbooks via openpyxl, CSV data, customization, charts, safe cell text, model results and version isolation |
| SQLite | Temporary initialization, version and activity records, search, filters, restoration, report retrieval, deletion and simulated restart by reopening the same temporary store |

## Manual browser checks

1. Started Uvicorn on loopback with a disposable history containing three synthetic datasets. The first browser connection timed out. A second isolated server loaded successfully and was stopped after testing.
2. Opened History, restored shipments.csv version 1 and checked its overview, preview and column profile. Navigated to all nine pages, including Report Studio and Settings.
3. Selected the duplicate question and pressed Enter. The assistant returned one duplicate, matching the fixture.
4. Switched to light mode and back to dark. At 360 x 780, opened mobile navigation and returned to Overview. Assistant and Overview each measured 345 px of document width within the 360 px viewport. Restored the normal viewport and checked the synthetic dashboard label and demo chart headings. No console errors were reported during this pass.

Browser coverage was a smoke test. File picking, drag-and-drop, every dropdown, loading transitions, keyboard-only navigation, report printing and downloads in native Office were not exhaustively verified. API and file-reader tests cover the underlying operations. Check these interactions on a physical phone and desktop before release, including long text, theme contrast and page breaks.

## Changes by file

- **backend/analysis.py, backend/history.py, backend/main.py** — Added numeric totals, reused upload counts and saved chart points, and avoided repeated column inference. Assistant calculations run in a worker thread. API validation errors omit submitted values. Loopback host and origin checks, a same-origin content policy and no-referrer policy reduce browser exposure.
- **backend/datasets.py** — Clarified empty uploads, checked workbook structure and tightened handling of formula-like CSV values with a leading byte order mark.
- **backend/ml.py, backend/reports.py, frontend/ml.js** — Repeated examples could cross the random split. Supervised runs now exclude exact input/target repeats and reject copied targets. Reports disclose exclusions. The UI explains weak baseline comparisons and undefined R-squared. Unsupervised runs reuse transformed inputs.
- **backend/nlp.py, backend/assistant.py** — Missing percentages previously returned counts. Added percentage handling, complete-row questions, sample spread, plural matching and more comparison wording. Answers still use deterministic calculations.
- **frontend/index.html, frontend/script.js, frontend/workspace.js, frontend/style.css** — Improved accessible labels, focus and narrow layouts, demo labeling, chart defaults and aggregation descriptions. Numeric profiles now include totals.
- **.env.example, .gitignore, requirements.txt** — Refreshed setup guidance, excluded private exports and environment variants, declared Pydantic directly and switched the test client dependency to httpx2.
- **tests/test_api.py, tests/test_assistant.py, tests/test_ml.py** — Added integration cases and independent metric checks. **README.md** and **QA_REPORT.md** document setup, behavior and release evidence.

## Performance

Using FastAPI TestClient with temporary SQLite storage, the same 50,000-row synthetic CSV and four groups, the first bar-chart request took 322 ms before and 342 ms after. The median of the next five requests fell from 327 ms to 16 ms. Both runs returned East 133, North 120, South 54 and West 34. The speedup applies to repeated identical requests for one immutable version. Changes to a version or chart configuration require a separate result.

History pages contain 12 activities. Training limits, bounded chart series and noninteractive report figures help contain resource use. No peak RAM measurement or 8 GB stress certification was performed. Expanded workbooks, multiple live sessions and accumulated reports can still consume substantial memory or disk.

## Privacy and release gates

The defensive review covered parameterized SQLite values, file references, text rendering, upload limits, spreadsheet escaping, errors and model loading. No user-supplied serialized models are loaded. Ignore checks covered private databases, reports, environment overrides, conversations and uploads. This review does not certify all inputs or third-party dependencies.

**GitHub** — Required backend modules, frontend scripts, tests and synthetic samples are currently untracked. Review `git status --short --untracked-files=all` and include those sources when publishing. Verify every sample is synthetic and review tracked files for secrets. No commit, push or deployment was made.

**Deployment** — Browsers share local history. There is no account boundary, application-level storage encryption or per-user quota. Keep the server on loopback. See the [security checklist](README.md#security-limitations-and-future-work) before considering public traffic. Random model splits also require independent observations. Review derived inputs and avoid whole-table imputation before evaluating a model.

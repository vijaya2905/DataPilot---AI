# DataPilot AI

**Transform Data into Intelligent Insights**

DataPilot AI is an intelligent data analytics and machine learning platform that transforms uploaded datasets into statistical insights, interactive visualizations, predictive models and automated business reports.

[Quick start](#start-on-windows) | [Walkthrough](#try-a-complete-workflow) | [Screenshots](#screenshots) | [API](#frontend-and-api) | [Test results](#automated-tests) | [QA report](QA_REPORT.md)

**Local, single-user application** &nbsp; / &nbsp; **5 ML algorithms** &nbsp; / &nbsp; **134 tests passed**

## The problem

A logistics analyst receives a weekly spreadsheet with duplicate shipments and missing transit times. A chart copied into a presentation can quickly lose its connection to the source rows. When someone asks which records were excluded, the analyst has to reconstruct the cleanup.

## How DataPilot helps

Upload a spreadsheet, preview the cleanup and compare results before saving. Each confirmed change creates a dataset version. Return to that version to inspect a chart, check an answer or download an archived report.

| Capability | What you can do |
| --- | --- |
| Data quality | Inspect inferred types, missing cells and duplicate records. Compare a cleaning plan with the original. |
| Analytics | Select columns for bar charts, line charts, histograms and frequency distributions. Inspect the values behind a chart. |
| Machine learning | Train five algorithms, inspect evaluation metrics and try new inputs with a supervised model. |
| NLP assistant | Ask questions about the active table in English. Review the calculation and its result. |
| Report Studio | Preview selected sections and generate PDF, Excel or CSV exports. |
| History | Search saved activity, restore an earlier version and reopen conversations. |

## Technology stack

| Layer | Tools |
| --- | --- |
| Interface | HTML5, CSS, vanilla JavaScript and SVG |
| API | Python, FastAPI, Pydantic and Uvicorn |
| Analysis and modeling | Pandas, NumPy and scikit-learn |
| Reports | Matplotlib, ReportLab and openpyxl |
| Storage | SQLite metadata and private local files |
| Testing | pytest, FastAPI TestClient, pypdf and openpyxl |

## System architecture

```mermaid
flowchart TD
    UI["Browser dashboard"] <-->|"Local HTTP"| API["FastAPI"]
    API --> Session["In-memory dataset session"]
    Session --> Data["Pandas profiling and cleaning"]
    Session --> ML["scikit-learn pipelines"]
    Session --> NLP["NLP intent and column matching"]
    NLP --> Calc["Pandas calculations"]
    Session --> Reports["Report Studio"]
    Reports --> Export["PDF, XLSX and CSV"]
    API <--> History["Version and activity store"]
    History <--> DB[("SQLite")]
    History <--> Files["Private datasets and reports"]
```

The browser sends uploads, cleaning plans, chart selections, model inputs and questions to FastAPI on the same computer. A short-lived session token identifies the active table. Pandas and NumPy calculate the results. Scikit-learn trains models and helps the lightweight NLP-based analytical assistant match questions to supported calculations. It is not a general-purpose language model.

SQLite links each saved analysis, training run, conversation and report to its dataset version. Private files stay outside the public frontend directory. ReportLab, Matplotlib and openpyxl produce portable reports. The dashboard draws its own SVG charts. The **Sample dashboard** switch displays synthetic examples.

See [Phase 10 QA results](QA_REPORT.md) for measured timings, browser checks and release limitations.

## Project structure

```text
DataPilot-AI/
|-- backend/           FastAPI routes, data services, ML, NLP and reports
|-- frontend/          Browser interface, styles and JavaScript
|-- data/
|   |-- samples/       Five synthetic CSV files included in Git
|   `-- private/       Created locally on use and excluded from Git
|-- docs/screenshots/  Capture guide and future verified images
|-- tests/             API and integration tests
|-- .env.example       No credentials required
|-- requirements.txt   Python dependencies
|-- QA_REPORT.md       Detailed QA evidence and limitations
`-- README.md
```

## Start on Windows

Download and extract the repository or clone it with GitHub Desktop. Open the folder containing `requirements.txt`. Install 64-bit Python with the Windows Python launcher. The verified Windows environment used Python 3.15.3. Internet access is needed to download dependencies. The app runs locally without API keys.

Run these commands in PowerShell. Calling the virtual environment's Python directly avoids activation restrictions.

```powershell
# Open PowerShell in your local repository folder.
if (!(Test-Path .\.venv\Scripts\python.exe)) { py -3 -m venv .venv }
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

Open [DataPilot AI](http://127.0.0.1:8000/) in a browser. Keep PowerShell open. Press Ctrl+C to stop the server. Opening index.html directly will not connect to the API. Use one server process because data lives in that process.

If pip reports missing compatible wheels for your Python version, use installed Python 3.13 in a separate virtual environment with `py -3.13 -m venv venv`, then replace `.venv` with `venv` in the commands. Keep virtual environments out of Git.

## Try a complete workflow

1. Choose **Upload Dataset**, select `data/samples/shipments.csv` and click **Upload and analyze**. This synthetic file exercises the real backend. The separate **Sample dashboard** switch displays illustrative data only.
2. Expect 13 rows, 4 columns, 3 missing cells and 1 duplicate beyond the first copy. Completeness is (52 - 3) / 52 x 100 = 94.23%. Browse both preview pages.
3. In **Data Analytics**, try a bar chart of mean Units by Region, a line chart using Dispatch date, a histogram of Transit hours and a distribution of Region. Expand the chart values for exact labels.
4. In **Data Cleaning**, choose to drop rows with missing cells and remove duplicates. **Preview changes** should show 9 rows and 100% completeness. Check the comparison before choosing **Confirm and apply changes**. Re-upload the original to undo.
5. Use **Download CSV** to save the current table. The source file is never overwritten.
6. Ask **AI Assistant** for the average Units by Region. Open **Reports**, preview the quality section and generate a PDF. Use **History** to find the report and its dataset version.

## Synthetic demonstration datasets

All five files contain synthetic examples. Use **Upload Dataset** to run the real calculations.

| File | Rows | Suggested use |
| --- | ---: | --- |
| [shipments.csv](data/samples/shipments.csv) | 13 | Cleaning and descriptive analytics |
| [regression.csv](data/samples/regression.csv) | 90 | Predict Output from Hours and Team |
| [classification.csv](data/samples/classification.csv) | 90 | Classify Grade using Length and Surface |
| [clustering.csv](data/samples/clustering.csv) | 90 | Explore groups using Width and Height |
| [anomaly.csv](data/samples/anomaly.csv) | 90 | Review unusual Temperature and Pressure pairs |

## Screenshots

Screenshots are pending. The [capture guide](docs/screenshots/README.md) describes how to reproduce each view with synthetic data.

| View | Planned image |
| --- | --- |
| Overview dashboard | `overview.png` |
| Data cleaning | `cleaning.png` |
| Data analytics | `analytics.png` |
| ML predictions | `ml.png` |
| NLP AI Assistant | `assistant.png` |
| Report Studio | `reports.png` |
| Activity History | `history.png` |

## SQLite and activity history

Python includes SQLite. The first storage operation automatically initializes the database. No database installation, separate service or API key is required. The Windows command above disables request logging to keep search terms and column names out of the console.

### Save and restore work

1. Upload a file. DataPilot saves its original bytes, filename, time, size, dimensions and quality. A byte-identical upload with the same name and format reuses the original record. Identical files under different names share storage.
2. Preview a cleanup without changing history. Confirming creates a version linked to its parent. Cleaning an earlier version can create another branch. Original files remain unchanged.
3. Open **History** to see totals and recent activity. Search filenames and activity titles, filter by type and UTC dates, and browse 12 records per page. Timestamps display in local time. SQLite's default case folding is limited to ASCII.
4. Use **Details** for the saved result. **Restore** reopens the exact dataset version with a fresh token and replaces the current tab session. Look for the active filename and version above the workspace. The latest chart and ML evaluation for that version become available. Restoring a specific chart opens its controls in Analytics. A chart configuration is recorded once per version, including automatic dashboard charts.
5. ML details show the first 20 evaluation rows and up to 20 recent manual predictions. Restore the version to inspect its latest evaluation. Train again for interactive predictions. The app never loads user-supplied pickle or joblib files.
6. **New conversation** starts a separate thread when you send the first question. **Saved chats** opens filtered history. **Continue** reopens the conversation and its version. You can rename and delete chats. The local NLP engine still processes each question independently.
7. Report Studio archives successful exports at generation time. Use **Download** in History after a restart. If a file is missing, the record remains visible. Previews and the dashboard's quick CSV download do not create report entries.

### Database and local files

```text
data/private/
  history.sqlite3    SQLite metadata, results, messages and preferences
  datasets/          Original files and compressed cleaned snapshots
  reports/           Generated PDF, XLSX and CSV files
```

| Tables | Purpose |
| --- | --- |
| datasets, dataset_versions | Upload metadata, version numbers, parent links, quality and managed file references |
| activities | Searchable timeline linking each event to one version |
| cleaning_operations | Options, before and after measurements, affected columns and changed or removed records |
| analytics_results | Chart type, columns and calculated values |
| ml_results, predictions | Training configuration, evaluation results and interactive inputs and predictions |
| conversations, messages | Thread titles and ordered questions and answers |
| reports | Format, title, section settings, size and file reference |
| preferences | Local theme selection, also cached in the browser |

The database uses parameterized queries, foreign keys, indexed lookups, migrations tracked by SQLite's user version and a separate connection per transaction. Managed paths use content hashes. The app verifies file contents on restore. Cleaned snapshots use compressed JSON with typed dates. The server keeps only active session data and trained pipelines in memory.

**Privacy and deletion.** Private data is stored unencrypted. Anyone with access to the local app, files or backups may be able to read it. Use a private Windows account, one worker and the loopback address above. The database and managed files are ignored by Git. Never put private content in the tracked samples folder. To back up history, stop the server and copy the entire private directory together.

**Settings** reports database, dataset and report bytes and total rows across all application tables. One activity can have several associated rows. **Manage records** opens History. Deleting an upload removes its complete version tree, dependent activities and files. Individual cleaned versions can be removed only if they have no descendants. Deleting a chat removes its messages. Deleting a training result removes its predictions. Shared files remain until their last reference is removed. Downloads outside the app and backups remain untouched.

History does not expire automatically. SQLite may reuse freed space instead of shrinking. Deletion is not a secure disk erase. The database and filesystem cannot share a crash-atomic transaction, so an abrupt shutdown during a file change may require restoring a backup. Earlier in-memory sessions cannot be recovered retroactively.

## Report Studio and automated exports

Install the updated requirements and restart Uvicorn using the Windows commands above. ReportLab creates PDFs, OpenPyXL creates workbooks and Matplotlib renders charts without opening a desktop window. The first chart can take longer while Matplotlib indexes local fonts.

1. Upload a CSV or XLSX file. You can use `data/samples/shipments.csv` to try the workflow. Report generation is disabled in the illustrative dashboard and without an active dataset.
2. Optionally confirm a cleanup or train a model. Open **Reports** and choose the original upload or the latest cleaned table. Check the row count, missing cells, duplicates and completeness.
3. Choose PDF, Excel or CSV. For formatted reports, enter a title and optional organization and description. Use individual checkboxes or **Select all** and **Deselect all**.
4. Click **Preview** to see actual section data, any omissions and planned chart titles. The preview shows up to five rows and twelve columns per section.
5. Click **Generate report**, then **Download report** when the file is ready. Changing settings clears the pending download. Previous reports remain in History.

| Format | What it contains |
| --- | --- |
| PDF | A paginated business report with local branding, UTC generation time, numbered sections, repeated table headings, analytical observations and applicable charts |
| XLSX | Selected worksheets with filters, frozen headers, formatted numbers, native Excel bar charts and embedded chart images. Choose the optional dataset worksheet for original or cleaned rows |
| CSV | One full table in UTF-8 with a byte order mark. Choose the selected dataset, descriptive statistics, quality summary or the latest model's test predictions, cluster assignments or anomaly scores. CSV has no formatting, charts or report sections |

### Reading the results

Executive summary and overview give the main counts. Quality, column, missing and duplicate sections show how the figures were derived. The cleaning comparison uses the initial upload and the latest confirmed result, even after multiple cleanups. Both versions remain available through History.

The statistical insight engine uses Pandas and fixed calculation rules. It uses no language model and leaves the existing NLP assistant unchanged. It checks the ranges and quartiles of up to six numeric columns, leading values in up to four categorical columns, missing cells, duplicates and up to three strong correlations. Values more than 1.5 interquartile ranges beyond either quartile are possible outliers for review. A strong correlation here means an absolute Pearson coefficient of at least 0.7. The correlation table considers the first twelve varying numeric columns with at least three paired observations. Association does not prove causation. Recommendations are listed separately.

Charts depend on suitable data. A leading-category bar chart uses up to eight categories, with pie charts reserved for two to five categories. The histogram uses a varying numeric feature. Other options include missing counts, a scatter plot of a correlated pair, a heatmap of up to eight fields and daily averages only when two to 3,650 valid UTC dates are available. A scatter plot uses at most 1,000 sampled pairs. Missing inputs are excluded. No currency is inferred.

ML Results uses the last successful training evaluation for that exact dataset version. Regression includes actual versus predicted values, classification includes a confusion matrix, clustering includes group sizes and anomaly detection summarizes flagged records. The ML CSV contains row results from training and evaluation, not a log of manual predictions. Replacing the upload or confirming a cleaning invalidates training results. Re-train to include them again.

### Report limits and privacy

- Reports use the existing upload limits and one generation job at a time. A download is created in memory, with a fixed safe filename. The server validates the session again before archiving and returning a report.
- Analytical tables show up to 40 rows per section and shorten text longer than 180 characters. The Excel data sheet shows up to 5,000 rows, 50 columns and 50,000 cells. Its text cells are capped at 500 characters and headers at 200. Use the data CSV for all rows and columns. A header-only table has no completeness percentage. Inapplicable sections are omitted and listed, or an explanatory error appears if none apply.
- PDF text uses embedded DejaVu Sans. Unsupported characters can appear as Unicode codes, and characters missing from chart fonts may not display. Long labels can be abbreviated. Excel stores untrusted strings as literal text. CSV uses the existing spreadsheet formula safeguards.
- Generated files can contain private information. Check the preview and selected sections before sharing a download.

## Local NLP assistant

The assistant is a local NLP-based analytical tool. It does not use a general-purpose large language model. Upload a file, exit the illustrative sample dashboard and open **AI Assistant**. Click a suggested question to edit it, then press Enter or Send. Copy answer includes the result table. New conversation starts a separate thread.

Try these questions on the original `data/samples/shipments.csv`. The same operations work with other column names.

| Goal | Example |
| --- | --- |
| Dimensions and summary | How many rows and columns are there? / Dataset summary |
| Names, type and counts | List columns / Describe Transit hours |
| Numeric calculations | Sum of Units / Average Units / Median Units / Minimum Units / Maximum Units |
| All numeric columns | Sum of all numeric columns |
| Data quality | Missing values in Units / What percentage of Units is missing? / How many rows have no missing values? / Duplicate records / Data completeness |
| Spread | Sample standard deviation of Units / Variance of Units |
| Category counts | Unique values of Region / Frequency of Region |
| Ranked records | Highest Units / Lowest record by Transit hours / Top 3 records by Units |
| Compare groups | Average Transit hours by Region / Count rows per Region |
| Correlation | Correlation between Units and Transit hours |
| Filter a calculation | Average Units where Region = East / Count rows where Units >= 20 |
| Date comparison | Sum of Units where Dispatch date >= 2026-01-05 |

### How questions become answers

1. The browser sends a single question with the current dataset token. The backend reads the active uploaded or cleaned table in memory.
2. The parser identifies columns, preferring longer matches. Spaces and underscores are interchangeable in ordinary names. Use exact double-quoted headers such as `"Transit hours"` to resolve overlapping names or names that are also calculation words.
3. Rules identify explicit operations. For less direct wording, scikit-learn uses TF-IDF to turn short character sequences into weighted numbers. Cosine similarity compares the question with local example phrases. The fallback requires a score of at least 0.52 and a lead of at least 0.12 over the next intent. These scores measure phrase similarity, not the probability of a correct answer.
4. Pandas applies one optional filter and runs a predefined calculation. The app never executes the question as Python, SQL or a shell command. If recognition is uncertain, repeat the full question with one calculation and exact column names.
5. The browser displays the explanation and any table. Questions are independent. The last 20 exchanges appear in the active chat. History provides older messages in pages. Switching datasets resets the visible chat without erasing messages. Cleaning previews preserve the conversation.

### Scope and limits

- Ask short English questions using the supported patterns. Open-ended explanations, predictions, arbitrary formulas, multi-condition filters and conversational references like “what about that one?” are outside the assistant's scope.
- Use a single trailing `where column operator value`. Text supports case-insensitive equality and inequality. Numbers and ISO dates also support greater/less comparisons, including equality. Unknown categories prompt clarification. Missing filter values are excluded.
- Numeric calculations ignore missing measurements. Grouping and Pearson correlation use complete pairs. Correlation needs two varying numeric columns. Frequencies exclude missing values. Duplicate counts exclude the first identical copy. Column descriptions report observed types and counts, without guessing business meanings.
- The endpoint accepts 400 characters in a JSON body up to 4 KiB, one question at a time. Tables may have up to 100,000 rows, one million cells and 150-character headers. Results show up to 25 entries. Rankings display up to 12 columns with one-based dataset row numbers. Long text values in tables are shortened to 160 characters.

## Machine learning

Upload one of the following synthetic CSVs from `data/samples`, then open **ML Predictions**. The sample dashboard switch is separate from these practice datasets. Select a task, algorithm, target if needed and input features. Click **Train model**. Each sample has 90 rows. The same controls work with your own column names.

| File | Task and algorithm | Inputs | Target |
| --- | --- | --- | --- |
| regression.csv | Regression with Linear Regression or Random Forest Regression | Hours, Team | Output |
| classification.csv | Classification with Random Forest Classification | Length, Surface | Grade |
| clustering.csv | Clustering with K-Means, try 3 clusters | Width, Height | None |
| anomaly.csv | Anomaly detection with Isolation Forest | Temperature, Pressure | None |

After regression or classification, enter new values under **Predict a new value**. For example, try 12 hours and team B on the regression sample. The form uses the last successful training configuration. Changing the controls takes effect only after training again. Switch the chart view or use Previous and Next to inspect results. Row numbers start at 1 in the current table, excluding the header. Use **View** to inspect a cluster member or flagged record.

### What the algorithms measure

- **Linear Regression** fits an equation that combines the inputs to estimate a number. **Random Forest Regression** averages estimates from many decision trees. MAE is the average absolute error. RMSE penalizes large errors more. Both use the target's units. R-squared compares errors against predicting the test mean. It can be negative and is unavailable for a constant test target.
- **Random Forest Classification** combines trees to choose a class. Accuracy is the fraction correct. Precision measures how often predicted labels are right, recall measures how many real members of each class are found, and F1 balances the two. These three scores are weighted by class frequency. Undefined precision or recall counts as zero. The confusion matrix shows actual classes in rows and predictions in columns.
- **K-Means** groups records around similar centers. Cluster sizes count members. Silhouette compares separation between groups with similarity within groups, using up to 1,000 sampled rows. It ranges from -1 to 1 and needs at least two represented groups and fewer groups than sampled rows.
- **Isolation Forest** flags records that random splits isolate easily. The displayed score is the negative of scikit-learn's decision function. Positive values are flagged. Review unusual records in context. A flag is never proof of fraud.

### Training safeguards and limitations

Supervised training skips missing targets and keeps one copy of each distinct combination of selected inputs and target. This prevents identical observations crossing the split but can underweight genuinely repeated events. The saved dataset is unchanged. At least ten distinct examples must remain. Exact copies of the target are rejected. The model reserves 20% for testing using seed 42. Classification preserves class proportions. The pipeline learns input types, median fills, numeric scaling, most frequent category fills and one-hot indicators from training rows only. Unseen test categories map to zero indicators. The prediction form offers categories seen in training. Clustering and anomaly detection use the whole table without a target.

Avoid identifiers, columns derived from the target and repeated copies of the same record. For a clean evaluation, leave missing inputs for the pipeline. Manual whole-table filling before training can leak information. Random splitting assumes independent rows and is unsuitable for evaluating future time periods.

Training accepts 10 to 10,000 rows, 1 to 20 distinct input columns, up to 50 categories per feature and 200 transformed columns. Exclude dates and long text. Regression needs a varying numeric target. Classification needs 2 to 20 classes with at least 5 examples each. K-Means accepts 2 to 10 clusters with enough distinct points. Small test sets can give unstable scores. A single training job runs at a time with limited CPU threads. Forest regressors and classifiers use 60 trees of depth at most 10. Isolation Forest uses 80 trees.

One supervised pipeline is kept per dataset in server memory. A successful new training replaces it, including when switching to an unsupervised task. Upload, confirmed cleaning, session eviction and restart invalidate the old model. Previewing cleaning preserves it. Training results and predictions remain in SQLite. Model files are never persisted.

## How the measurements work

- Completeness = non-missing cells divided by total cells times 100. It measures populated cells, not accuracy. A header-only file has zero cells and displays N/A. An empty file without a header is rejected.
- Blank and whitespace-only cells are missing. Text such as NA remains a value. Blank CSV lines are skipped. Duplicate counts exclude the first occurrence of each identical row.
- Inference checks nonempty values in every column. Numeric-looking identifiers with leading zeros are treated as text. Recognizable dates are parsed for grouping in UTC. Use ISO dates to avoid month/day ambiguity. Mixed or unrecognized columns are categorical. Numeric profiles show sum, minimum, maximum, mean, median and sample standard deviation. A dash means unavailable.
- Bar charts show the highest 12 group means. Line charts show the first 100 sorted group means with equal spacing. Distributions show up to 12 most frequent values. Histograms use up to 10 equal-width bins. Missing chart inputs are excluded.
- Cleaning handles missing values first, then optionally removes duplicate rows. Fill uses the numeric median or a most frequent value for other types. Entirely missing columns remain empty. No changes are saved on preview.

## Local storage and file limits

Upload one UTF-8 comma-separated CSV or XLSX file up to 20 MB (20 x 1024 x 1024 bytes). Use unique nonblank column names and rectangular rows. This local version limits tables to 500 columns and two million data cells. CSV fields are subject to Python's CSV field size limit. Only the first worksheet is read. Workbooks with macros, over 2,000 archive entries or over 80 MiB expanded size are rejected.

The app reads cached spreadsheet values without evaluating formulas. Uncached formulas may appear blank. Downloads quote fields and prefix formula-like text with an apostrophe, except negative numbers. Uploaded text is escaped for display.

Each upload returns a random session token held in browser memory. The server keeps up to eight datasets, evicts the least recently used when full and checks for one hour of inactivity on dataset access or save. Refreshing loses the tab token. Restarting clears server memory. Only the theme preference uses localStorage. Keep the app bound to localhost. History on disk survives session expiry and restarts. This is a single-user application without authentication.

## Frontend and API

FastAPI serves the frontend at `/`. JavaScript uses same-origin fetch requests. Upload and confirmed cleaning return a new token and profile. The browser sends the token in the `X-Session` header on subsequent requests, redraws cards and requests chart values and preview rows. The old token is invalidated on replacement. API documentation is at [the local OpenAPI schema](http://127.0.0.1:8000/openapi.json). The upload endpoint expects a binary body sent by the dashboard.

| Endpoint | Purpose |
| --- | --- |
| POST /api/upload?extension=csv | Streams raw file bytes with Content-Type application/octet-stream. Use xlsx for workbooks. Returns the token and report. |
| GET /api/preview?page=1 | Returns up to ten rows in profile column order. |
| GET /api/chart?kind=bar&x=Region&y=Units | Returns label and value pairs. Kinds are bar, line, histogram and distribution. Only bar and line need y. |
| POST /api/clean | Accepts JSON with duplicates (boolean), missing (keep, drop or fill) and confirm (boolean). Only explicit true for confirm replaces the table. Returns before and after metrics. |
| GET /api/download | Returns the current dataset as UTF-8 CSV with a byte order mark for Excel. |
| POST /api/ml/train | Trains on the session table and returns evaluation metrics, chart data and row results. Supervised tasks also return the prediction form fields. |
| POST /api/ml/predict | Applies the latest supervised pipeline to one new record and returns its prediction. |
| POST /api/assistant/ask | Accepts JSON such as `{"question":"Average Units by Region"}` with the current X-Session header. Returns an answer with optional columns and rows, or a clarification. |
| POST /api/reports/preview | Validates the configuration and calculates a JSON preview from the selected session dataset |
| POST /api/reports/download | Uses the same configuration and returns the generated PDF, Excel workbook or CSV as an attachment |
| GET /api/history | Paginated activity with optional q, category, start, end and page. Categories are upload, cleaning, analytics, ml, assistant and reports. Dates use YYYY-MM-DD |
| GET /api/history/{id} | One activity with version metadata and stored results |
| POST /api/versions/{version_id}/restore | Opens a new live session for that version. Send the current X-Session header to replace the previous session |
| GET /api/conversations/{id}?page=1 | Up to 40 messages per page, starting with the most recent window. Pass conversation_id to /api/assistant/ask to continue |
| PATCH /api/conversations/{id} | Rename using JSON such as `{"title":"Quarterly review"}` |
| GET /api/reports/{id}/file | Retrieve a previously generated report by record ID |
| DELETE /api/history/{id} | Delete after explicit confirmation with `{"confirm":true}` |
| GET /api/storage | Storage sizes in bytes, activity and record totals and saved theme |
| PUT /api/preferences | Save `{"theme":"dark"}` or `{"theme":"light"}` |

Both report endpoints use the active `X-Session` header. The browser supplies the URL-encoded upload name in `X-Dataset-Name` during upload. The server uses only its final filename for display. Example report request body:

```json
{
  "format": "pdf",
  "source": "active",
  "title": "Dataset review",
  "organization": "",
  "description": "",
  "sections": ["executive", "quality", "statistics", "charts", "insights"]
}
```

Source accepts `active`, `original` or `cleaned`. PDF and XLSX accept `executive`, `overview`, `columns`, `quality`, `missing`, `duplicates`, `cleaning`, `statistics`, `categories`, `correlation`, `charts`, `insights`, `ml`, `recommendations` and `limitations`. XLSX also accepts `data`. CSV uses `table` instead of sections, for example `{"format":"csv","source":"active","table":"quality"}`. Valid tables are `data`, `statistics`, `quality` and `ml`.

Both ML calls require the current X-Session header. The browser sends JSON, for example `{"algorithm":"linear","features":["Hours","Team"],"target":"Output"}` and then `{"values":{"Hours":12,"Team":"B"}}`. Other algorithm keys are `forest_reg`, `forest_class`, `kmeans` and `isolation`. Omit target for unsupervised tasks. K-Means accepts a numeric `clusters` option, default 3.

## File guide

| File | Responsibility |
| --- | --- |
| backend/main.py | FastAPI routes, session validation, saving results and restoring selected versions |
| backend/database.py | SQLite connections, transactions, schema migrations and managed file safety |
| backend/history.py | Version snapshots, activity search, conversations, report archive, storage and deletion |
| backend/reports.py | Checks settings and builds the shared preview, KPI tables, rule-based insights, recommendations and model results |
| backend/report_charts.py | Chooses suitable charts from real columns and renders them with the non-interactive Agg backend |
| backend/report_files.py | Lays out PDF pages and writes Excel sheets, charts and literal text cells |
| backend/nlp.py | Recognizes operations, matches column names, checks question wording and interprets filters |
| backend/assistant.py | Applies validated Pandas calculations and builds explanations and bounded tables |
| backend/ml.py | Validates training requests, builds pipelines, computes metrics and predicts new values |
| backend/datasets.py | CSV and workbook checks, conversion to Pandas tables and CSV export |
| backend/analysis.py | Type inference, metrics, chart calculations and counting the rows and columns changed by cleaning |
| frontend/history.js | History dashboard, filters, restoration, details, confirmations and Settings |
| frontend/index.html | Loads dashboard scripts and the active version banner |
| frontend/style.css | Responsive navigation, theme, History, Settings and workspace layouts |
| frontend/script.js | Navigation, active version indicator, theme preferences and file selection |
| frontend/workspace.js | Activates datasets, restores chart selections and handles downloads |
| frontend/reports.js | Handles the report form, preview, generation status and browser download |
| frontend/assistant.js | Shows saved conversations, starts new threads and supports rename and delete |
| frontend/ml.js | Displays saved evaluations and enables prediction only for live models |
| data/samples/*.csv | Synthetic training examples described in the machine learning table |
| data/samples/shipments.csv | Synthetic example for manual and automated checks |
| tests/test_api.py | API tests using FastAPI's test client and generated in-memory files |
| tests/test_ml.py | Exercises all five algorithms, prediction, split isolation, validation and session changes |
| tests/test_assistant.py | Tests wording, columns, calculations, filters, ambiguity, invalid requests and changing datasets |
| tests/test_reports.py | Reopens generated PDFs and Excel files, checks CSV values, safety, version changes, charts and ML results |
| tests/conftest.py | Replaces the real history store with an isolated temporary directory for every test |
| tests/test_history.py | Verifies persistence, version isolation, concurrent uploads, search, deletion, recovery and file safety |
| requirements.txt | Runtime libraries including ReportLab and Matplotlib, plus pytest, pypdf and httpx2 for testing |

## Automated tests

**Phase 11 verification on Windows** using Python 3.15.3 and pytest 9.2.0.

| Collected | Passed | Failed | Skipped | Duration |
| ---: | ---: | ---: | ---: | ---: |
| 134 | 134 | 0 | 0 | 44.32 s |

The [earlier clean installation check](QA_REPORT.md) used a separate virtual environment with the same requirements. Timings depend on the machine.

From the repository root with dependencies installed, run the following in a second PowerShell window. Tests do not need a running server.

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Run just the history suite with `.\.venv\Scripts\python.exe -m pytest -q tests/test_history.py`. The suite uses temporary SQLite databases and files. Tests simulate a restart by clearing the live sessions and opening a new store against the same temporary files. Never point test code at a real history directory.

## Security, limitations and future work

Use one trusted local account. History is shared across browsers with access to the server and stored without application-level encryption. A session token selects data but does not establish ownership. Keep the loopback host and origin checks enabled. Use synthetic examples for public demos. Before publishing source, review all tracked and untracked files, including the sample folder. Git ignore rules do not protect files already tracked.

Before public hosting, implement authentication and check ownership of every dataset, version, report, model and chat on every request. Isolate user storage, enforce request, CPU, memory and disk quotas, and add retention rules and deletion tests. Require HTTPS, controlled origins, protected backups, upload scanning, dependency review and monitoring without raw data. See the OWASP guides to [authorization](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html) and [uploads](https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html).

Further improvements include grouped and chronological model evaluation, background jobs for large reports and automated browser checks across devices.

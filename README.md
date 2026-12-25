# DataPilot AI

DataPilot AI is a portfolio project for exploring datasets. Phase 1 includes a Python setup check and a static web page. CSV and Excel uploads, cleaning, dashboards, predictions, anomaly detection, natural language questions and downloadable reports are planned for later phases.

## Run the setup check on Windows

1. Open the project folder containing this README in File Explorer.
2. Type `powershell` in the address bar and press Enter.
3. With Python 3 available, run the following command. No packages or configuration are required.

```powershell
py backend\main.py
```

If Windows cannot find `py`, try `python backend\main.py`.

Expected output

```text
DataPilot AI setup successful!
```

This confirms Python can run the script. It does not start a server or test the planned libraries. Double-click `frontend/index.html` to preview the placeholder separately.

## File guide

| File | Purpose |
| --- | --- |
| `backend/__init__.py` | Marks the backend folder as a Python package so its modules can be imported together. |
| `backend/main.py` | Prints the setup message when run directly. |
| `frontend/index.html` | Defines the page title, heading and phase label. |
| `frontend/style.css` | Sets the page spacing, font and colors. |
| `frontend/script.js` | Reserves a place for future JavaScript interactions. |
| `data/.gitkeep` | Keeps the empty data folder in Git. Git tracks files, so empty folders need a placeholder. |
| `tests/.gitkeep` | Keeps the folder for future automated tests in Git. |
| `requirements.txt` | Lists the Python packages planned for later phases. |
| `.env.example` | Provides a shareable template for future settings. Keep actual secrets in a local `.env` file. |
| `.gitignore` | Tells Git to skip local environments, settings, caches and private datasets. |
| `README.md` | Explains the project and how to check the setup. |

## Planned tools and data storage

FastAPI will connect the Python backend to the web page. Pandas and NumPy will handle tables and calculations, Plotly will draw charts, and scikit-learn will support machine learning. Python includes SQLite support through `sqlite3`, so it needs no separate package.

Keep private uploads in `data/uploads/`. Git ignores new files under `data/` except the folder placeholder and `data/samples/`. Reserve that samples folder for synthetic data that is safe to share.

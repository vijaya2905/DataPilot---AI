# DataPilot AI

**Transform Data into Intelligent Insights**

DataPilot AI is a portfolio project for exploring datasets. Phase 2 adds an offline dashboard preview to the Phase 1 Python setup.

## Preview the dashboard on Windows

1. Open the `frontend` folder in File Explorer and double-click `index.html`. No server, packages or internet connection are needed.
2. Explore the sample metrics, charts and activity. Change the revenue period or switch off **Sample dashboard** to see the empty workspace.
3. Open **Upload Dataset** and browse for one CSV or XLSX file, or drop it into the box. Check its name, size and extension, then choose **Remove file** to clear it.
4. Use the menu button to collapse or open navigation. Use the sun or moon to change the theme.

File selection checks the extension only. The page never reads the dataset contents, sends files or changes sample metrics based on your selection. Reloading clears the selection and restores sample mode. Only the theme preference uses local storage, when the browser allows it.

Cleaning, analysis, predictions, AI answers, reports, saved history and workspace defaults require future integrations.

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

This confirms Python can run the script. It does not start a server or test the planned libraries.

## File guide

| File | Purpose |
| --- | --- |
| `backend/__init__.py` | Marks the backend folder as a Python package so its modules can be imported together. |
| `backend/main.py` | Prints the setup message when run directly. |
| `frontend/index.html` | Defines the sidebar, header, page area and file picker. |
| `frontend/style.css` | Controls the layout, responsive sizing and both color themes. |
| `frontend/script.js` | Switches sections, draws sample SVG charts and manages file selection. |
| `data/.gitkeep` | Keeps the empty data folder in Git. Git tracks files, so empty folders need a placeholder. |
| `tests/.gitkeep` | Keeps the folder for future automated tests in Git. |
| `requirements.txt` | Lists the Python packages planned for later phases. |
| `.env.example` | Provides a shareable template for future settings. Keep actual secrets in a local `.env` file. |
| `.gitignore` | Tells Git to skip local environments, settings, caches and private datasets. |
| `README.md` | Explains the project and how to check the setup. |

## Planned tools and data storage

FastAPI will connect the Python backend to the web page. Pandas and NumPy will handle tables and calculations, Plotly will draw charts, and scikit-learn will support machine learning. Python includes SQLite support through `sqlite3`, so it needs no separate package.

Keep private uploads in `data/uploads/`. Git ignores new files under `data/` except the folder placeholder and `data/samples/`. Reserve that samples folder for synthetic data that is safe to share.

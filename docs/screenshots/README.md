# Screenshot capture guide

Use a clean checkout in a separate folder with its own empty local history. Copy only the public project files. Keep your normal workspace and private history intact. Start the app using the [Windows instructions](../../README.md#start-on-windows).

Upload the bundled synthetic files with the Sample dashboard switch off. Use the same window size and theme throughout. Capture only the application viewport. Check each image for names, paths, browser tabs, private conversations and unrelated activity before adding it to Git.

| Filename | Capture from the running application |
| --- | --- |
| `overview.png` | Upload shipments.csv and show the dataset counts and chart. |
| `cleaning.png` | Preview dropping incomplete rows and removing duplicates. Show both sets of counts. |
| `analytics.png` | On the original shipments table, plot mean Units by Region and expand the values. |
| `ml.png` | Upload regression.csv, train Linear Regression on Hours and Team for Output, and show the returned evaluation. |
| `assistant.png` | Restore the original shipments version. Ask “Average Units by Region” and show the returned table. |
| `reports.png` | Preview a PDF with the overview and quality sections using the synthetic shipments file. |
| `history.png` | Show only activities from this synthetic demonstration. |

Once verified, replace the corresponding filename in the main README with a relative Markdown image link and descriptive alt text. Keep unpublished entries as plain text.

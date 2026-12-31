const reportSections = {
  executive:"Executive summary", overview:"Dataset overview", columns:"Column information",
  quality:"Data quality analysis", missing:"Missing value analysis", duplicates:"Duplicate record analysis",
  cleaning:"Data cleaning summary", statistics:"Descriptive statistics", categories:"Categorical analysis",
  correlation:"Correlation analysis", charts:"Charts and visualizations", insights:"Automated analytical insights",
  ml:"Machine learning results", recommendations:"Recommendations", limitations:"Limitations",
  data:"Include dataset worksheet"
};

function reportStudio() {
  const title = '<h1>Report Studio</h1>';
  if (!dataset || sample) return title + '<button class="primary block" disabled>Generate report</button>' +
    inactive().replace("<h1>"+pages[6]+"</h1>","");
  return title + `<p>Build a local report from your dataset or export a single table.</p>
    <form id="studio">
      <article class="block row reportSource">
        <div><h2 id="reportFile"></h2><p id="reportQuality"></p></div>
        <label>Dataset version <select id="source">
          ${comparison ? '<option value="cleaned">Cleaned dataset</option>' : ""}
          <option value="original">Original dataset</option>
        </select></label>
      </article>
      <div class="studioGrid">
        <article class="block">
          <h2>Export settings</h2>
          <label>Format <select id="format"><option value="pdf">PDF report</option>
            <option value="xlsx">Excel workbook (.xlsx)</option><option value="csv">CSV table</option></select></label>
          <div id="csvOptions" hidden>
            <p>CSV exports one table only. Formatted sections and charts require PDF or Excel.</p>
            <label>Table <select id="csvTable"><option value="data">Selected dataset</option>
              <option value="statistics">Descriptive statistics</option><option value="quality">Data quality summary</option>
              <option value="ml">ML predictions or assignments</option></select></label>
          </div>
          <div id="reportOptions">
            <label>Report title <input id="reportTitle" maxlength="120" value="Dataset report" required></label>
            <label>Organization (optional) <input id="organization" maxlength="100"></label>
            <label>Description (optional) <textarea id="description" maxlength="600" rows="3"></textarea></label>
            <h2>Sections</h2>
            <div class="actions"><button type="button" id="allSections">Select all</button>
              <button type="button" id="noSections">Deselect all</button></div>
            <div id="sectionList">${Object.entries(reportSections).map(([key,label]) =>
              `<label><input type="checkbox" value="${key}" checked>${label}</label>`).join("")}</div>
            <p>Unavailable sections are omitted. ML results require training on the selected version.</p>
          </div>
        </article>
        <div class="reportOutput">
          <article class="block">
            <div class="row"><h2>Report preview</h2><button type="button" id="previewReport">Preview</button></div>
            <div id="reportPreview"></div>
          </article>
          <article class="block">
            <div class="actions"><button class="primary" id="generateReport" type="submit">Generate report</button>
            <button type="button" id="downloadReport" disabled>Download report</button></div>
            <p id="reportStatus" role="status"></p>
          </article>
        </div>
      </div>
    </form>`;
}

function bindReports() {
  const form = $("#studio"), preview = $("#reportPreview"), status = $("#reportStatus");
  const download = $("#downloadReport"), generate = $("#generateReport");
  const checks = [...form.querySelectorAll("#sectionList input")];
  let file = null;
  $("#reportFile").textContent = dataset.name;
  function selection() {
    return checks.filter(el => el.checked && !el.disabled).map(el => el.value);
  }
  function refresh() {
    const csv = $("#format").value === "csv", cleaned = $("#source").value === "cleaned";
    const canUseML = Boolean(lastTraining && (cleaned || !comparison));
    const info = cleaned ? dataset : dataset.original;
    $("#reportQuality").textContent = `${info.rows.toLocaleString()} rows · ${info.columns} columns · ${info.missing.toLocaleString()} missing cells · ${info.duplicates.toLocaleString()} duplicate rows · Completeness ${values(info)[4]}`;
    $("#csvOptions").hidden = !csv;
    $("#reportOptions").hidden = csv;
    $("#reportTitle").disabled = csv;
    $("#csvTable option[value=ml]").disabled = !canUseML;
    if (!canUseML && $("#csvTable").value === "ml") $("#csvTable").value = "data";
    for (const check of checks) {
      check.parentElement.hidden = check.value === "data" && $("#format").value !== "xlsx";
      check.disabled = check.parentElement.hidden || (check.value === "ml" && !canUseML) ||
        (check.value === "cleaning" && !cleaned);
    }
    file = null;
    download.disabled = true;
    generate.disabled = $("#previewReport").disabled = !csv && !selection().length;
    preview.textContent = "Choose Preview to calculate a sample of the selected content.";
    status.textContent = generate.disabled ? "Select at least one available section." : "Ready to generate locally.";
    status.className = "";
  }
  function selectAll(checked) {
    checks.forEach(el => { if (!el.disabled) el.checked = checked; });
    refresh();
  }
  $("#allSections").onclick = () => selectAll(true);
  $("#noSections").onclick = () => selectAll(false);
  form.oninput = refresh;
  form.onchange = refresh;

  function renderPreview(parts, config) {
    preview.replaceChildren();
    if (config.format !== "csv") {
      for (const line of [config.organization,config.title,config.description]) {
        if (!line) continue;
        const p = document.createElement("p");
        p.textContent = line;
        preview.append(p);
      }
    }
    const hint = document.createElement("p");
    hint.textContent = "Expand sections to inspect up to 5 rows and 12 columns. Charts are listed by title.";
    preview.append(hint);
    parts.forEach((part,i) => {
      const detail = document.createElement("details");
      detail.open = i === 0;
      const heading = document.createElement("summary");
      heading.textContent = part.title;
      detail.append(heading);
      for (const message of [part.note,...(part.charts || [])]) {
        const p = document.createElement("p");
        p.textContent = message;
        detail.append(p);
      }
      if (part.columns.length) {
        const table = document.createElement("div");
        table.innerHTML = tableHTML(part.columns,part.rows);
        detail.append(table);
      }
      preview.append(detail);
    });
  }
  async function requestReport(isPreview) {
    if (!form.reportValidity() || form.inert) return;
    const config = {source:$("#source").value,format:$("#format").value};
    if (config.format === "csv") config.table = $("#csvTable").value;
    else Object.assign(config,{title:$("#reportTitle").value,organization:$("#organization").value,
      description:$("#description").value,sections:selection()});
    status.className = "";
    status.textContent = isPreview ? "Calculating preview..." : "Generating " + config.format.toUpperCase() + "...";
    form.inert = true;
    form.setAttribute("aria-busy","true");
    try {
      const result = await api("reports/"+(isPreview ? "preview" : "download"),{
        method:"POST",body:JSON.stringify(config)});
      if (!form.isConnected) return;
      if (isPreview) {
        renderPreview(result.sections,config);
        status.textContent = "Preview ready.";
      } else {
        file = result;
        download.disabled = false;
        status.textContent = "Report ready · " + file.size.toLocaleString() + " bytes. Choose Download report.";
      }
    } catch (error) {
      status.className = "reportError";
      status.textContent = error instanceof TypeError ? "Check your connection to FastAPI." : error.message;
    } finally {
      form.inert = false;
      form.removeAttribute("aria-busy");
    }
  }
  $("#previewReport").onclick = () => requestReport(true);
  form.onsubmit = event => { event.preventDefault(); requestReport(false); };
  download.onclick = () => {
    if (!file) return;
    const link = document.createElement("a");
    link.href = URL.createObjectURL(file);
    link.download = "DataPilot-report." + $("#format").value;
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href),30000);
  };
  refresh();
}

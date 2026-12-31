// This script defines functions only. script.js initializes the page after both scripts load.
let dataset = null;
let previewPage = 1;
let busy = false;
let comparison = null;

function escapeText(value) {
  return String(value).replaceAll("&", "&amp;").replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;").replaceAll('"', "&quot;").replaceAll("'", "&#39;");
}
function notice(message, error = false) {
  $("#notice").textContent = message;
  $("#notice").classList.toggle("failure", error);
}
async function api(path, options = {}) {
  const headers = dataset ? {"X-Session": dataset.token} : {};
  if (options.body instanceof File) headers["X-Dataset-Name"] = encodeURIComponent(options.body.name);
  if (options.body) headers["Content-Type"] = options.body instanceof File ?
    "application/octet-stream" : "application/json";
  const response = await fetch("/api/" + path, {...options, headers});
  if (!response.ok) {
    const detail = (await response.json().catch(() => ({}))).detail;
    throw new Error(typeof detail === "string" ? detail : detail?.[0]?.msg || "Request failed. Check the local server.");
  }
  return path === "download" || path === "reports/download" || path.endsWith("/file") ? response.blob() : response.json();
}
async function run(action) {
  if (busy) return;
  const focused = document.activeElement;
  busy = true;
  document.body.classList.add("busy");
  $(".shell").setAttribute("aria-busy", "true");
  $("main").inert = $("header").inert = $("#sidebar").inert = true;
  notice("Working on your dataset...");
  try {
    await action();
  } catch (error) {
    notice(error.message + (error instanceof TypeError ? " Open the app through FastAPI." : ""), true);
  } finally {
    busy = false;
    document.body.classList.remove("busy");
    $(".shell").setAttribute("aria-busy", "false");
    $("main").inert = $("header").inert = false;
    $("#sidebar").inert = mobile.matches && !document.body.classList.contains("expanded");
    const next = focused?.isConnected && focused !== document.body ? focused : main;
    next.focus({preventScroll:true});
  }
}
function activate(result, name, destination = 0) {
  lastTraining = result.training || null;
  resetAssistant();
  const original = result.original || (comparison ? dataset.original : result.report);
  dataset = {token:result.token, ...result.report, name:result.name || name, original,
    version:result.version,versionId:result.version_id,analysis:result.analysis};
  previewPage = 1;
  sample = false;
  $("#sample").setAttribute("aria-checked", "false");
  navigate(destination);
}
async function analyze() {
  const file = selected;
  const extension = file.name.split(".").pop().toLowerCase();
  const result = await api("upload?extension=" + extension, {method:"POST", body:file});
  selected = comparison = null;
  activate(result, file.name);
  notice("Upload complete. Showing results for " + file.name);
}
async function downloadCSV() {
  const url = URL.createObjectURL(await api("download"));
  const link = document.createElement("a");
  link.href = url;
  link.download = "datapilot.csv";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 30000);
  notice("CSV download requested.");
}

function inactive() {
  return `<h1>${pages[page]}</h1><article class="empty"><h2>${sample ? "Sample dashboard is active" : "No dataset connected"}</h2>
    <p>Use a real dataset to open this tool.</p>
    <button data-page="1">Upload Dataset</button>
    ${sample ? '<button id="live">Exit sample mode</button>' : ""}</article>`;
}
const labels = ["Rows","Columns","Missing cells","Duplicate rows","Completeness"];
function values(report) {
  const percent = report.completeness;
  return [report.rows,report.columns,report.missing,report.duplicates,
    percent == null ? "N/A" : percent.toFixed(2) + "%"];
}
function tableHTML(headings, rows) {
  const cell = value => value == null ? '<em>Missing</em>' : escapeText(value);
  return `<div class="scroll" tabindex="0"><table><thead><tr>
    ${headings.map(h => `<th scope="col">${escapeText(h)}</th>`).join("")}
    </tr></thead><tbody>${rows.map(row => "<tr>" + row.map(v => "<td>" + cell(v) + "</td>").join("") + "</tr>").join("")}</tbody></table></div>`;
}
function changes(result) {
  const before = values(result.before), after = values(result.after);
  return tableHTML(["Metric","Before","After"], labels.map((l,i) => [l,before[i],after[i]]));
}
function workspace() {
  const fields = dataset.fields;
  const stats = fields.map(f => [f.name,f.kind,f.missing,
    ...["sum","min","max","mean","median","std"].map(k => f.stats?.[k]?.toLocaleString(undefined,{maximumSignificantDigits:7}) ?? "-")]);
  return `<div class="row intro"><div><h1>${page ? "Data Analytics" : "Dataset overview"}</h1>
    <p>${escapeText(dataset.name)}</p></div><div class="actions"><button data-page="1">Replace file</button>
    <button data-page="2">Clean data</button><button class="primary" id="export">Download CSV</button></div></div>
    <div class="metrics live">${values(dataset).map((v,i) => `<article class="metric c${i%4}"><div><span class="tile">${icon([12,13,14,6,15][i])}</span>${labels[i]}</div><strong>${v.toLocaleString()}</strong></article>`).join("")}</div>
    <p>Completeness = non-missing cells / total cells &times; 100. With no cells, completeness is unavailable.</p>
    ${comparison ? '<details><summary>Last cleaning results</summary>'+changes(comparison)+'</details>' : ""}
    ${dataset.rows ? visuals() : '<article class="empty">No rows to visualize. Column headers are shown below.</article>'}
    <article class="block"><h2>Dataset preview</h2><div id="previewTable"></div>
    <div class="actions"><button id="prev">Previous</button><span id="counter"></span><button id="next">Next</button></div></article>
    <article class="block"><h2>Column profile</h2>${tableHTML(["Column","Type","Missing","Total","Minimum","Maximum","Mean","Median","Sample std. dev."],stats)}</article>`;
}
function cleaning() {
  return `<h1>Data Cleaning</h1><p>${escapeText(dataset.name)}</p>
    <article class="block"><h2>Prepare a cleaning plan</h2>
    <label>Missing cells <select id="missing"><option value="keep">Keep missing cells</option>
    <option value="drop">Drop rows with missing cells</option>
    <option value="fill">Fill with median or mode</option></select></label>
    <p>Fill uses the median for numbers and the most frequent value for other columns. Entirely empty columns stay empty.</p>
    <label><input type="checkbox" id="dedup"> Remove duplicate rows after handling missing cells, keeping the first copy</label>
    <button class="primary" id="plan">Preview changes</button>
    <div id="review"></div></article>`;
}
async function plan() {
  const options = {duplicates:$("#dedup").checked, missing:$("#missing").value};
  const post = confirm => api("clean",{method:"POST",body:JSON.stringify({...options,confirm})});
  const result = await post(false);
  $("#review").innerHTML = changes(result) + '<p>Applying creates a new version. Restore the previous version from History at any time.</p><button class="primary" id="apply">Confirm and apply changes</button>';
  notice("Preview ready. Your dataset is unchanged.");
  $("#apply").onclick = () => run(async () => {
    const updated = await post(true);
    comparison = {before:updated.before, after:updated.after};
    activate(updated,dataset.name);
    notice("Cleaning complete. Dashboard updated.");
  });
}
function visuals() {
  const numeric = dataset.fields.some(f => f.kind === "numeric");
  const single = numeric && dataset.fields.filter(f=>f.missing<dataset.rows).length === 1;
  return `<article class="block"><h2>Visual explorer</h2>
    <div class="actions"><label>Chart <select id="kind">
    ${numeric ? `<option value="bar">Bar</option><option value="line">Line</option><option value="histogram" ${single?"selected":""}>Histogram</option>` : ""}
    <option value="distribution">Distribution</option></select></label>
    <label>Column / X <select id="axis"></select></label><label id="measure">Mean of <select id="value"></select></label></div>
    <div id="drawing" role="status"></div></article>`;
}
function configure(saved = null) {
  if (saved?.kind) $("#kind").value = saved.kind;
  const kind = $("#kind").value;
  const fields = dataset.fields;
  const numeric = fields.filter(f => f.kind === "numeric");
  const paired = ["bar","line"].includes(kind);
  $("#measure").hidden = !paired;
  const axis = kind === "histogram" ? numeric : fields;
  const wanted = kind === "line" ? "date" : "categorical";
  const first = axis.find(f => f.kind === wanted && f.missing < dataset.rows) ||
    axis.find(f => f.kind === "date" && f.missing < dataset.rows) ||
    axis.find(f => f.missing < dataset.rows) || axis[0];
  $("#axis").replaceChildren(...axis.map(f => new Option(f.name,f.name,false,f === first)));
  $("#value").replaceChildren(...numeric.map(f => new Option(f.name,f.name)));
  if (first === numeric[0] && numeric.length > 1) $("#value").selectedIndex = 1;
  if (saved?.kind) {
    $("#axis").value = saved.x;
    if (saved.y) $("#value").value = saved.y;
  }
  draw();
}

let chartRequest = 0;
async function draw() {
  const id = ++chartRequest;
  const target = $("#drawing");
  const kind = $("#kind").value;
  const params = new URLSearchParams({kind,x:$("#axis").value,y:$("#value").value});
  target.textContent = "Building chart...";
  try {
    const points = await api("chart?" + params);
    if (id !== chartRequest || !target.isConnected) return;
    dataset.analysis = {config:Object.fromEntries(params),points};
    if (!points.length) {
      target.textContent = "No matching non-missing values. Choose another column.";
      return;
    }
    const notes = {bar:"Top 12 groups by mean",line:"First 100 sorted groups by mean. Positions are equally spaced, not elapsed time",
      distribution:"12 most frequent values by count",histogram:"Frequency by numeric interval"};
    target.innerHTML = "<p>" + notes[kind] + " · Missing inputs excluded</p>" +
      graph(points,kind) + "<details><summary>View chart values</summary>" +
      tableHTML(["Group",["bar","line"].includes(kind)?"Mean":"Count"],points) + "</details>";
  } catch (e) { if (id === chartRequest) target.textContent = e.message; }
}
function graph(points,kind) {
  const line = kind === "line";
  const nums = points.map(p => p[1]);
  const min = Math.min(0,...nums), max = Math.max(0,...nums) || (min === 0 ? 1 : 0);
  const scale = Math.max(-min,max) || 1;
  const y = v => 225 - 200 * ((v/scale)-(min/scale)) / ((max/scale)-(min/scale) || 1);
  const step = 760 / points.length;
  const x = i => 90 + step * (i + .5);
  const grid = Array.from({length:5},(_,i) => {
    const value = min*(1-i/4)+max*(i/4);
    return `<path d="M90 ${225-50*i}h760" stroke="var(--edge)"/><text x="4" y="${229-50*i}">${Number(value.toPrecision(4))}</text>`;
  }).join("");
  const path = line ? `<polyline points="${nums.map((v,i)=>x(i)+","+y(v)).join(" ")}" stroke="var(--accent)" stroke-width="3" fill="none"/>` : "";
  const marks = points.map(([name,v],i) => {
    const shape = line ? `<circle cx="${x(i)}" cy="${y(v)}" r="4"` :
      `<rect x="${x(i)-step*.39}" y="${Math.min(y(v),y(0))}" width="${step*.78}" height="${Math.abs(y(v)-y(0))}" rx="3"`;
    const tag = line ? "circle" : "rect";
    const short = name.length > 9 ? name.slice(0,8)+"..." : name;
    return `${shape} fill="var(--accent)"><title>${escapeText(name)}: ${v}</title></${tag}>` +
      (i % Math.ceil(points.length/10) ? "" : `<text x="${x(i)}" y="252" text-anchor="middle">${escapeText(short)}</text>`);
  }).join("");
  return `<div class="scroll" tabindex="0"><svg class="plot real" role="img" aria-label="${escapeText(kind)} chart. Values available below" viewBox="0 0 860 270">${grid+path+marks}</svg></div>`;
}
async function showPage(n) {
  const target = $("#previewTable");
  const pagesCount = Math.max(1,Math.ceil(dataset.rows/10));
  $("#prev").disabled = $("#next").disabled = true;
  target.textContent = "Loading rows...";
  try {
    const data = await api("preview?page="+n);
    if (!target.isConnected) return;
    previewPage = n;
    target.innerHTML = tableHTML(dataset.fields.map(f => f.name),data.rows);
    $("#counter").textContent = "Page " + n + " of " + pagesCount;
  } catch (e) { target.textContent = e.message; }
  if (target.isConnected) {
    $("#prev").disabled = previewPage <= 1;
    $("#next").disabled = previewPage >= pagesCount;
  }
}
function bindWorkspace() {
  if ($("#live")) $("#live").onclick = () => $("#sample").click();
  if ($("#plan")) {
    $("#plan").onclick = () => run(plan);
    $("#missing").onchange = $("#dedup").onchange = () => {
      $("#review").replaceChildren();
      notice("");
    };
  }
  if ($("#export")) {
    $("#export").onclick = () => run(downloadCSV);
    $("#prev").onclick = () => showPage(previewPage-1);
    $("#next").onclick = () => showPage(previewPage+1);
    showPage(previewPage);
  }
  if ($("#kind")) {
    $("#kind").onchange = configure;
    $("#axis").onchange = $("#value").onchange = draw;
    configure(dataset.analysis?.config);
  }
}

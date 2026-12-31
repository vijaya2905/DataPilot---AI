"use strict";
const $ = selector => document.querySelector(selector);
const pages = ["Overview", "Upload Dataset", "Data Cleaning", "Data Analytics",
  "ML Predictions", "AI Assistant", "Reports", "History", "Settings"];
const paths = [
  "M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
  "M12 16V3m-5 5 5-5 5 5M3 14v6h18v-6",
  "M14 10l6-7M10 8l7 6-5 7H2l4-9zM6 12l8 6",
  "M4 20v-7m8 7V4m8 16V9",
  "M2 17l7-7 5 5 8-10m-6 0h6v6",
  "M10 4Q10 13 2 13Q10 13 10 22Q10 13 18 13Q10 13 10 4ZM19 2v6m-3-3h6",
  "M5 2h9l5 5v15H5zM14 2v6h5M9 12h6m-6 5h6",
  "M3 11a9 9 0 1 1 2 7M3 4v7h6m3-4v6l4 2",
  "M4 6h6m4 0h6M4 18h10m4 0h2M4 12h2m4 0h10M10 4h4v4h-4zM6 10h4v4H6zM14 16h4v4h-4z",
  "M2 5h20M2 12h20M2 19h20",
  "M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0M12 1v2m0 18v2M1 12h2m18 0h2M4 4l2 2m12 12 2 2M4 20l2-2M18 6l2-2",
  "M20 16A10 10 0 0 1 8 3a10 10 0 1 0 12 13Z",
  "M3 4h18v16H3zM3 9h18M3 15h18",
  "M3 4h18v16H3zM9 4v16m6-16v16",
  "M12 3 2 21h20zM12 10v4m0 3v.2",
  "M12 2 3 6v6q1 7 9 10 8-3 9-10V6zM8 12l3 3 5-6"
];
function icon(id) {
  return `<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="${paths[id]}"/></svg>`;
}

let page = 0, sample = false, selected = null, months = 12;
const mobile = matchMedia("(max-width: 800px)");
const main = $("main");
$("nav").innerHTML = pages.map((name, i) =>
  `<button data-page="${i}" title="${name}" aria-label="${name}">${icon(i)}<span>${name}</span></button>`).join("");
$("#menu").innerHTML = icon(9);

function sidebar(open) {
  document.body.classList.toggle("expanded", open);
  $("#menu").setAttribute("aria-expanded", open);
  $("#sidebar").inert = mobile.matches && !open;
  $(".shell").inert = mobile.matches && open;
  if (mobile.matches && open) $("nav button").focus();
}
sidebar(!mobile.matches);
mobile.addEventListener("change", () => sidebar(!mobile.matches));
$("#menu").onclick = () => sidebar(!document.body.classList.contains("expanded"));
function closeMenu() {
  sidebar(false);
  $("#menu").focus();
}
$("#shade").onclick = closeMenu;
document.addEventListener("keydown", e => {
  if (mobile.matches && e.key === "Escape") closeMenu();
});

function setTheme(light) {
  document.body.classList.toggle("light", light);
  $("#theme").innerHTML = icon(light ? 11 : 10);
  $("#theme").title = light ? "Use dark mode" : "Use light mode";
  $("#theme").setAttribute("aria-label", $("#theme").title);
}
let preference;
try { preference = localStorage.getItem("datapilot-theme"); } catch { /* Restricted file access */ }
setTheme(preference === "light");
$("#theme").onclick = () => {
  const light = !document.body.classList.contains("light");
  setTheme(light);
  try { localStorage.setItem("datapilot-theme", light ? "light" : "dark"); } catch { /* Session only */ }
  api("preferences",{method:"PUT",body:JSON.stringify({theme:light?"light":"dark"})})
    .catch(() => notice("Theme applied. Could not save the database preference.",true));
};
$("#sample").onclick = () => {
  sample = !sample;
  $("#sample").setAttribute("aria-checked", sample);
  navigate(0);
};

const metrics = [
  ["Total rows", "24,860", "0,33 9,26 18,28 28,19 39,24 51,13 62,17 73,7 84,11 96,2"],
  ["Columns", "18", "0,32 12,32 12,24 30,24 30,18 50,18 50,20 65,20 65,10 80,10 80,5 96,5"],
  ["Missing values", "1,342", "0,6 11,11 20,5 33,17 44,13 55,24 65,19 76,29 87,25 96,32"],
  ["Data quality", "96.8%", "0,30 12,23 24,29 37,15 48,19 59,11 71,16 82,5 96,3"]
];
function cards() {
  return metrics.map(([label,value,line],i) => `
    <article class="metric c${i}">
      <div><span class="tile">${icon(i+12)}</span>${label}</div>
      <strong>${value}</strong>
      <svg aria-hidden="true" viewBox="0 0 98 44">
        <defs><linearGradient id="fill${i}" x2="0" y2="1"><stop stop-color="currentColor" stop-opacity=".32"/><stop offset="1" stop-color="currentColor" stop-opacity="0"/></linearGradient></defs>
        <polygon points="0,44 ${line} 96,44" fill="url(#fill${i})"/>
        <polyline points="${line}" stroke="currentColor" stroke-width="2.2" fill="none"/>
      </svg>
    </article>`).join("");
}

function revenue() {
  const values = [22,36,30,51,43,62,49,66,57,78,68,91].slice(-months);
  const labels = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(" ").slice(-months);
  const points = values.map((v,i) => [48 + i*530/(months-1), 210-v*1.9]);
  const curve = points.reduce((path,[x,y],i) => {
    if (!i) return `M${x} ${y}`;
    const [px,py] = points[i-1], mid = (px+x)/2;
    return path + ` C${mid} ${py} ${mid} ${y} ${x} ${y}`;
  }, "");
  const desc = values.map((v,i) => labels[i]+" $"+v+"k").join(", ");
  return `<svg class="plot" role="img" aria-label="Demo revenue in thousands of dollars. ${desc}" viewBox="0 0 606 244">
    <defs><linearGradient id="area" x2="0" y2="1"><stop stop-color="#12dcc7" stop-opacity=".42"/><stop offset="1" stop-color="#12dcc7" stop-opacity=".015"/></linearGradient></defs>
    ${[0,25,50,75,100].map(v=>`<g transform="translate(0 ${210-v*1.9})"><text y="4">$${v}k</text><path d="M48 0H580" stroke="var(--edge)" stroke-dasharray="5 4"/></g>`).join("")}
    <path d="${curve} V210 H48Z" fill="url(#area)"/>
    <path d="${curve}" fill="none" stroke="var(--accent)" stroke-width="3"/>
    ${points.map(([x,y],i)=>`<circle cx="${x}" cy="${y}" r="4" fill="var(--panel)" stroke="var(--accent)" stroke-width="2"><title>${labels[i]} · $${values[i]}k</title></circle><text x="${x}" y="237" text-anchor="middle">${labels[i]}</text>`).join("")}
  </svg>`;
}

function charts() {
  const channels = ["Online", "Retail", "Partners", "Other"];
  let offset = 0;
  const shares = [48,28,16,8];
  const arcs = shares.map((v,i) => {
    const arc = `<circle class="c${i}" cx="60" cy="60" r="49" stroke="var(--tone)" pathLength="100" stroke-dasharray="${v-0.8} 100" stroke-dashoffset="-${offset}"/>`;
    offset += v;
    return arc;
  }).join("");
  return `<div class="split">
    <article><div class="row"><h2>Revenue trend <small>Demo</small></h2>
      <select aria-label="Revenue period" id="period">${[12,6,3].map(n=>`<option value="${n}" ${months===n?"selected":""}>Last ${n} months</option>`).join("")}</select></div>
      <div id="trend">${revenue()}</div>
    </article>
    <article><h2>Sales by channel <small>Demo</small></h2>
      <div class="distribution"><div class="ring"><svg aria-hidden="true" viewBox="0 0 120 120" fill="none" stroke-width="15">${arcs}</svg><strong>100%<span>Total sales</span></strong></div>
      <ul>${channels.map((name,i)=>`<li class="c${i}"><i></i>${name}<strong>${shares[i]}%</strong></li>`).join("")}</ul></div>
    </article></div>`;
}

function upload() {
  return `<article class="upload"><h2>${page ? "Select a file" : "Quick upload"}</h2>
    <button id="drop">${icon(1)}<span>Drop your file here or <b>browse</b></span><span>CSV or XLSX · 20 MB maximum</span></button>
    <p id="error" role="alert"></p>
    <div id="selection" role="status"></div>
  </article>`;
}
function showSelection() {
  const box = $("#selection");
  box.replaceChildren();
  if (!selected) return;
  const type = selected.name.split(".").pop().toUpperCase();
  box.innerHTML = `<strong></strong><p>${selected.size.toLocaleString()} bytes · ${type} · Not uploaded or analyzed</p><button class="primary" id="analyze">Upload and analyze</button><button id="remove">Remove file</button>`;
  box.querySelector("strong").textContent = selected.name;
  $("#analyze").onclick = () => run(analyze);
  $("#remove").onclick = () => {
    selected = null;
    $("#error").textContent = "";
    showSelection();
    $("#drop").focus();
  };
}
function choose(files) {
  if (!files.length) return;
  selected = null;
  showSelection();
  notice("");
  if (files.length !== 1 || !/\.(csv|xlsx)$/i.test(files[0].name)) {
    $("#error").textContent = "Choose one CSV or XLSX file.";
    return;
  }
  $("#error").textContent = "";
  if (files[0].size > 20 * 1024 * 1024) {
    $("#error").textContent = "File exceeds 20 MB.";
    return;
  }
  selected = files[0];
  showSelection();
}
$("#file").onchange = e => {
  choose(e.target.files);
  e.target.value = "";
};
function enableUpload() {
  const drop = $("#drop");
  drop.onclick = () => $("#file").click();
  drop.ondragover = e => {
    e.preventDefault();
    drop.classList.add("over");
  };
  drop.ondragleave = () => drop.classList.remove("over");
  drop.ondrop = e => {
    e.preventDefault();
    drop.classList.remove("over");
    choose(e.dataTransfer.files);
  };
  showSelection();
}

function overview() {
  const activity = ["Sales dataset added", "Channel breakdown created", "Revenue chart updated"];
  return `<div class="row intro"><div><h1>Welcome to DataPilot <b>AI</b></h1><p>Transform Data into Intelligent Insights</p></div>
    <button class="primary" data-page="1">${icon(1)} Upload Dataset</button></div>
    ${sample ? `<div class="metrics">${cards()}</div>${charts()}` : ""}
    <div class="split">
      ${sample ? `<article><h2>Recent activity <small>Demo</small></h2>
      ${activity.map((a,i)=>`<div class="event c${i}"><span class="tile">${icon([1,3,6][i])}</span>${a}<span>${["5 min ago","24 min ago","1 hr ago"][i]}</span></div>`).join("")}</article>`
      : `<article class="empty">${icon(3)}<h2>No dataset connected</h2><p>Upload a file or restore a saved version.</p><button data-page="7">Open History</button><button id="preview">View sample dashboard</button></article>`}
      ${upload()}
    </div>`;
}
function render() {
  $("#activeVersion").hidden = !dataset && !sample;
  $("#activeVersion").textContent = sample ? "Sample dashboard · Synthetic data only" :
    dataset ? dataset.name+" · Version "+dataset.version+" · "+(dataset.version===1?"Original":"Cleaned") : "";
  $("#current").textContent = pages[page];
  document.title = pages[page] + " | DataPilot AI";
  document.querySelectorAll("nav button").forEach((button,i) => {
    if (i === page) button.setAttribute("aria-current","page");
    else button.removeAttribute("aria-current");
  });
  if (page === 0 && !sample && dataset) main.innerHTML = workspace();
  else if (page === 4) main.innerHTML = sample || !dataset ? inactive() : mlPage();
  else if (page === 5) main.innerHTML = sample || !dataset ? inactive() : assistantPage();
  else if (page === 6) main.innerHTML = reportStudio();
  else if (page === 7) main.innerHTML = historyPage();
  else if (page === 8) main.innerHTML = settingsPage();
  else if (page === 2 || page === 3) main.innerHTML = sample || !dataset ? inactive() : page === 2 ? cleaning() : workspace();
  else if (page === 0) main.innerHTML = overview();
  else if (page === 1) main.innerHTML = `<h1>Upload Dataset</h1>
    <p>Uploads and activity are saved on this computer. Manage saved data in History.</p>${upload()}`;
  if (page === 7) bindHistory();
  if (page === 8) bindSettings();
  bindWorkspace();
  if ($("#mlTask")) bindML();
  if ($("#askForm")) bindAssistant();
  if ($("#studio")) bindReports();
  if ($("#drop")) enableUpload();
  if ($("#preview")) $("#preview").onclick = () => $("#sample").click();
  if ($("#period")) $("#period").onchange = e => {
    months = Number(e.target.value);
    $("#trend").innerHTML = revenue();
  };
}
function navigate(index) {
  notice("");
  page = index;
  if (mobile.matches) sidebar(false);
  render();
  main.focus({preventScroll:true});
  window.scrollTo(0,0);
}
document.addEventListener("click", e => {
  const link = e.target.closest("[data-page]");
  if (link) navigate(Number(link.dataset.page));
});
render();
if (!preference) api("storage").then(info => {
  if (info.theme && !localStorage.getItem("datapilot-theme")) setTheme(info.theme==="light");
}).catch(() => {});

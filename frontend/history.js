const categories = {upload:"Dataset upload", cleaning:"Cleaning", analytics:"Analytics",
  ml:"Machine learning", assistant:"AI Assistant", reports:"Report"};
let historyFilter = "";

function historyPage() {
  return `<div class="row intro"><div><h1>History</h1><p>Saved on this computer · newest activity first</p></div>
    <button data-page="8">Storage settings</button></div>
    <div class="metrics" id="totals"></div>
    <article class="block"><h2>Recent activity</h2>
      <form id="filters" class="actions">
        <label>Search<input name="q" type="search" maxlength="120" placeholder="Filename or activity"></label>
        <label>Type<select name="category"><option value="">All activity</option>
        ${Object.entries(categories).map(([value,text])=>`<option value="${value}">${text}</option>`).join("")}</select></label>
        <label>From (UTC)<input type="date" name="start"></label>
        <label>Through (UTC)<input type="date" name="end"></label>
        <button class="primary">Search</button><button type="reset">Reset</button>
      </form>
      <div id="records" aria-live="polite"></div>
      <div class="actions"><button id="backPage">Previous</button><span id="range"></span><button id="morePage">Next</button></div>
    </article><article id="recordView" class="block" hidden></article>`;
}

function metricTiles(items) {
  return items.map(([label,value])=>`<article class="metric"><div>${label}</div><strong>${escapeText(value)}</strong></article>`).join("");
}

function action(label, callback) {
  const button = document.createElement("button");
  button.type = "button";
  button.textContent = label;
  button.onclick = () => run(callback);
  return button;
}

function bindHistory() {
  const form = $("#filters"), list = $("#records"), detail = $("#recordView");
  form.elements.category.value = historyFilter;
  historyFilter = "";
  let page = 1, request = 0;
  async function load(n) {
    const id = ++request;
    detail.hidden = true;
    detail.replaceChildren();
    list.textContent = "Loading activity...";
    const params = new URLSearchParams({page:n});
    for (const [key,value] of new FormData(form)) if (value) params.set(key,value);
    try {
      const data = await api("history?"+params);
      if (!form.isConnected || request!==id) return;
      if (n>1 && !data.items.length) return load(n-1);
      page = n;
      const c = data.counts;
      $("#totals").innerHTML = metricTiles([["Datasets",c.upload||0],["Reports",c.reports||0],
        ["ML training sessions",c.ml||0],["Conversations",c.assistant||0]]);
      list.replaceChildren();
      if (!data.items.length) list.textContent = "No saved activity matches this view.";
      for (const item of data.items) {
        const row = document.createElement("div");
        row.className = "historyRow";
        const heading = document.createElement("div");
        const title = document.createElement("strong"), meta = document.createElement("p");
        title.textContent = item.title;
        meta.textContent = [categories[item.category],item.name,"Version "+item.number,
          new Date(item.created).toLocaleString(),dataset?.versionId===item.version_id && !sample?"Active version":""].filter(Boolean).join(" · ");
        heading.append(title,meta);
        const buttons = document.createElement("div");
        buttons.className = "actions";
        buttons.append(action("Details",()=>viewRecord(item,detail)),
          action(item.category==="assistant"?"Continue":"Restore",()=>restoreSaved(item)));
        if (item.category==="reports") buttons.append(action("Download",()=>downloadSaved(item)));
        if (item.category==="assistant") buttons.append(action("Rename",async()=>{
          await renameChat(item.id,item.title);
          await load(page);
          notice("");
        }));
        buttons.append(action("Delete",async()=>{
          if (await deleteSaved(item)) await load(page);
        }));
        row.append(heading,buttons);
        list.append(row);
      }
      $("#backPage").disabled = page===1;
      $("#morePage").disabled = page*12>=data.total;
      $("#range").textContent = "Page "+page+" of "+Math.max(1,Math.ceil(data.total/12))+" · "+data.total+" results";
    } catch (error) {
      if (request===id) list.textContent = error.message;
    }
  }
  form.onsubmit = e => { e.preventDefault(); load(1); };
  form.onreset = () => queueMicrotask(()=>load(1));
  $("#backPage").onclick = () => load(page-1);
  $("#morePage").onclick = () => load(page+1);
  load(1);
}

async function viewRecord(item,box,page=1) {
  const chat = item.category==="assistant";
  const info = await api(chat ? "conversations/"+item.id+"?page="+page : "history/"+item.id);
  box.hidden = false;
  box.replaceChildren();
  const heading = document.createElement("h2");
  heading.textContent = info.title;
  box.append(heading);
  function table(headers,rows) {
    const div = document.createElement("div");
    div.innerHTML = tableHTML(headers,rows);
    box.append(div);
  }
  function describe(obj) {
    table(["Property","Value"],Object.entries(obj).map(([key,v])=>[key,typeof v==="object"?JSON.stringify(v):v]));
  }
  describe({Dataset:info.name,Version:info.number,Time:new Date(info.created).toLocaleString()});
  if (chat) {
    for (const message of info.messages) {
      const p = document.createElement("p");
      p.textContent = (message.role==="user"?"You · ":"DataPilot · ")+message.answer;
      box.append(p);
      if (message.columns?.length) table(message.columns,message.rows);
    }
    if (info.older) box.append(action("Older messages",()=>viewRecord(item,box,page+1)));
    if (page>1) box.append(action("Newer messages",()=>viewRecord(item,box,page-1)));
  } else {
    describe({...info.stats,"Uploaded":new Date(info.uploaded).toLocaleString(),"Original file (bytes)":info.upload_bytes});
    if (info.changes) {
      describe(info.changes);
      const comparisonBox = document.createElement("div");
      comparisonBox.innerHTML = changes(info.changes);
      box.append(comparisonBox);
    }
    if (info.config) describe(info.config);
    if (info.bytes != null) describe({"Report (bytes)":info.bytes});
    if (info.points) {
      if (info.points.length) {
        const chart = document.createElement("div");
        chart.innerHTML = graph(info.points,info.config.kind);
        box.append(chart);
      }
      table(["Group","Result"],info.points);
    }
    if (info.report) {
      const r = info.report;
      box.append("Saved evaluation only. Restore the version and retrain for new predictions.");
      describe({...r.metrics,training:r.training??"-",testing:r.testing??"-",sizes:r.sizes||"-"});
      if (r.matrix) table(["Actual / predicted",...r.labels],r.matrix.map((row,i)=>[r.labels[i],...row]));
      box.append("First 20 evaluation rows");
      table(r.columns,r.rows.slice(0,20));
      if (info.predictions.length) table(["Recent inputs","Prediction"],info.predictions.map(p=>[JSON.stringify(p.inputs),p.prediction]));
    }
  }
  notice("");
  box.scrollIntoView({block:"start"});
}

async function restoreSaved(item) {
  const chat = item.category==="assistant" ? await api("conversations/"+item.id) : null;
  const chart = item.category==="analytics" ? await api("history/"+item.id) : null;
  const result = await api("versions/"+item.version_id+"/restore",{method:"POST"});
  selected = null;
  comparison = result.comparison;
  if (chart) result.analysis = chart;
  activate(result,result.name,chat?5:chart?3:item.category==="ml"?4:0);
  if (chat) {
    conversationId = item.id;
    conversationName = chat.title;
    conversation = chat.messages;
    refreshChat();
  }
  notice("Restored "+result.name+" · Version "+result.version+". Saved evaluations require retraining for new predictions.");
}

async function renameChat(id,current) {
  const title = window.prompt("Conversation name",current);
  if (title===null) return;
  const saved = await api("conversations/"+id,{method:"PATCH",body:JSON.stringify({title})});
  if (conversationId===id) conversationName = saved.title;
  return saved.title;
}

async function downloadSaved(item) {
  const info = await api("history/"+item.id);
  const file = await api("reports/"+item.id+"/file");
  const link = document.createElement("a");
  link.href = URL.createObjectURL(file);
  link.download = "DataPilot-report."+info.config.format;
  link.click();
  setTimeout(()=>URL.revokeObjectURL(link.href),30000);
  notice("Saved report download requested.");
}

async function deleteSaved(item) {
  const consequences = {
    upload:"All versions of this dataset, their files, cleaning records, charts, ML results, predictions, conversations, messages and reports will be removed.",
    cleaning:"This cleaned version and its charts, ML results, predictions, conversations and reports will be removed. The original stays. Versions with descendants cannot be removed individually.",
    analytics:"This saved chart and its values will be removed.",
    ml:"This evaluation, associated predictions and active model will be removed. Previously exported reports remain.",
    assistant:"All messages in this conversation will be removed.",
    reports:"This saved report and its managed file will be removed. Downloaded copies remain."
  };
  if (!window.confirm("Delete “"+item.title+"”?\n\n"+consequences[item.category]+"\n\nShared files still in use are kept. This cannot be undone.")) {
    notice("");
    return false;
  }
  const result = await api("history/"+item.id,{method:"DELETE",body:JSON.stringify({confirm:true})});
  if (result.removed_versions.includes(dataset?.versionId)) {
    dataset = selected = comparison = lastTraining = null;
    resetAssistant();
    $("#activeVersion").hidden = true;
    $("#activeVersion").textContent = "";
  }
  if (lastTraining?.id===item.id) lastTraining = null;
  if (conversationId===item.id) resetAssistant();
  if (dataset && item.category==="analytics" && dataset.versionId===item.version_id) dataset.analysis = null;
  notice("Removed saved record.");
  return true;
}

function settingsPage() {
  return `<h1>Settings</h1><p>Local storage and appearance</p>
    <div class="metrics" id="usage" role="status">Checking storage...</div>
    <article class="block"><h2>Manage local data</h2>
    <p>DataPilot saves files and activity on this computer. Records are unencrypted and remain until you delete them. Database space may be reused after deletion.</p>
    <div class="actions"><button data-page="7">Manage records</button>
      <button id="appearance">Switch theme</button></div></article>`;
}

async function bindSettings() {
  $("#appearance").onclick = () => $("#theme").click();
  const target = $("#usage");
  const size = bytes => bytes.toLocaleString()+" B";
  try {
    const info = await api("storage");
    target.innerHTML = metricTiles([["Database",size(info.database)],["Datasets",size(info.datasets)],
      ["Reports",size(info.reports)],["Total saved records",info.records]]);
  } catch (error) { target.textContent = error.message; }
}

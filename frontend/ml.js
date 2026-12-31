// Restored evaluations display metrics only. Prediction needs a live trained pipeline.
let lastTraining = null;
const tasks = {
  Regression: ["linear", "forest_reg"],
  Classification: ["forest_class"],
  Clustering: ["kmeans"],
  "Anomaly detection": ["isolation"]
};
const algorithms = {
  linear: ["Linear Regression", "Fits a straight-line relationship to predict a number. Start here for a simple baseline."],
  forest_reg: ["Random Forest Regression", "Averages predictions from many decision trees to learn more complex patterns."],
  forest_class: ["Random Forest Classification", "Combines tree votes to predict a class. Choose a label with at least five rows per class."],
  kmeans: ["K-Means", "Groups similar records around centers. Cluster numbers are labels, not rankings."],
  isolation: ["Isolation Forest", "Looks for records that random splits separate easily. Flags are prompts for review, never proof of fraud."]
};

function mlPage() {
  return `<h1>ML Predictions</h1><p class="mlFile">${escapeText(dataset.name)} &middot; ${dataset.rows} rows &middot; ${dataset.columns} columns</p>
    <article class="block"><h2>Configure training <small>Local</small></h2>
    <div class="actions"><label>Task <select id="mlTask"></select></label>
    <label>Algorithm <select id="algorithm"></select></label></div>
    <p id="explain"></p>
    <label id="targetLabel">Target column <select id="target"></select></label>
    <label id="clusterLabel">Clusters <input id="clusters" type="number" min="2" max="10" value="3"></label>
    <fieldset><legend>Input features</legend><p>Select 1 to 20. Avoid IDs and fields that reveal the answer. Date columns are excluded.</p>
    <div class="features"></div></fieldset>
    <button id="train" class="primary">Train model</button></article>
    <div id="evaluation"></div>`;
}

function bindML() {
  const previous = lastTraining?.config;
  const task = $("#mlTask"), algorithm = $("#algorithm"), target = $("#target");
  const fields = dataset.fields.filter(f => f.kind !== "date" && f.missing < dataset.rows);
  for (const [name, choices] of Object.entries(tasks)) {
    task.add(new Option(name, name, false, choices.includes(previous?.algorithm)));
  }
  function featureList(restore = false) {
    const available = fields.filter(f => f.name !== target.value);
    $(".features").innerHTML = available.map(f => `<label><input type="checkbox" value="${escapeText(f.name)}"
      ${restore && previous?.features.includes(f.name) ? "checked" : ""}>${escapeText(f.name)} <small>${f.kind}</small></label>`).join("")
      || "<p>No eligible features. Choose another target or upload more columns.</p>";
  }
  function configureTask(restore = false) {
    const choices = tasks[task.value];
    algorithm.replaceChildren(...choices.map(key => new Option(algorithms[key][0],key,false,restore && key === previous?.algorithm)));
    $("#explain").textContent = algorithms[algorithm.value][1];
    const supervised = ["Regression","Classification"].includes(task.value);
    $("#targetLabel").hidden = !supervised;
    $("#clusterLabel").hidden = task.value !== "Clustering";
    const eligible = fields.filter(f => task.value === "Classification" || f.kind === "numeric");
    target.replaceChildren(new Option("Choose target",""));
    if (supervised) {
      eligible.forEach(f => target.add(new Option(f.name,f.name,false,restore && previous?.target === f.name)));
      if (!eligible.length) $("#explain").textContent += " No eligible target found in this dataset.";
    }
    featureList(restore);
  }
  task.onchange = () => configureTask();
  target.onchange = () => featureList();
  algorithm.onchange = () => { $("#explain").textContent = algorithms[algorithm.value][1]; };
  configureTask(true);
  $("#clusters").value = previous?.clusters || 3;
  $("#train").onclick = () => {
    const config = {algorithm:algorithm.value, target:target.value || null,
      features:Array.from(document.querySelectorAll(".features input:checked"), el => el.value),
      clusters:algorithm.value === "kmeans" ? Number($("#clusters").value) : 3};
    if (!$("#targetLabel").hidden && !config.target) return notice("Choose a target column.",true);
    if (!config.features.length || config.features.length > 20) return notice("Select 1 to 20 input features.",true);
    if (!Number.isInteger(config.clusters) || config.clusters < 2 || config.clusters > 10)
      return notice("Choose a whole number of clusters from 2 to 10.",true);
    run(async () => {
      notice("Training " + algorithms[config.algorithm][0] + " locally...");
      const button = $("#train");
      button.textContent = "Training...";
      let report;
      try {
        report = await api("ml/train",{method:"POST",body:JSON.stringify(config)});
      } finally {
        button.textContent = "Train model";
      }
      lastTraining = {config,report,id:report.training_id};
      renderTraining();
      notice("Training complete. Results are ready below.");
      $("#evaluation").scrollIntoView({block:"start"});
    });
  };
  if (lastTraining) renderTraining();
}

function renderTraining() {
  const {config,report:r} = lastTraining;
  let description = r.matrix ? "Metrics use a 0 to 1 scale. Precision, recall and F1 are weighted by class size." :
    r.sizes ? "Silhouette ranges from -1 to 1. Higher means better separation. Up to 1,000 records sampled." :
    r.schema ? "Lower MAE and RMSE mean smaller errors. R-squared compares the model with the test-set mean. It can be negative." :
    "Positive anomaly scores are flagged for review. Higher scores mean more unusual records. These scores cannot establish fraud.";
  if (r.matrix) {
    const baseline = Math.max(...r.matrix.map(row=>row.reduce((a,b)=>a+b,0)))/r.testing;
    if (r.metrics.Accuracy <= baseline) description += " Accuracy does not beat the majority-class baseline.";
  } else if (r.schema && r.metrics["R-squared"] == null) {
    description += " R-squared is unavailable because the test target is constant.";
  } else if (r.schema && r.metrics["R-squared"] <= 0) {
    description += " This model did not improve on predicting the test mean.";
  }
  if (r.duplicates_excluded) description += " Excluded "+r.duplicates_excluded+" duplicate training examples before splitting.";
  if (r.testing < 10) description += " Very small test set. Treat these scores as preliminary.";
  const metrics = Object.entries(r.metrics).map(([name,value]) =>
    `<article class="metric"><div>${escapeText(name)}</div><strong>${value == null ? "N/A" : Number(value.toPrecision(5))}</strong></article>`).join("");
  $("#evaluation").innerHTML = `<article class="block"><h2>Last trained model &middot; ${algorithms[config.algorithm][0]}</h2>
    <p class="mlFile">Inputs: ${escapeText(config.features.join(", "))}</p>
    ${r.schema ? `<p>Target: ${escapeText(config.target)} &middot; ${r.training} training rows &middot; ${r.testing} test rows &middot; ${r.excluded} missing targets excluded</p>` : ""}
    <p>${description}</p></article><div class="metrics mlMetrics">${metrics}</div>
    ${r.matrix ? '<article class="block"><h2>Confusion matrix</h2>'+tableHTML(["Actual / Predicted",...r.labels],r.matrix.map((row,i)=>[r.labels[i],...row]))+'</article>' : ""}
    ${lastTraining.saved ? '<article class="block">Saved evaluation only. Train again to create a reusable model for this session.</article>' :
      r.schema ? '<article class="block"><h2>Predict a new value</h2><form id="prediction"><div class="features"></div><button class="primary">Predict</button><output aria-live="polite"></output></form></article>' : ""}
    <article class="block"><h2>${r.schema ? "Test results" : r.sizes ? "Cluster assignments" : "Record review"}</h2>
    <label id="seriesLabel">View <select id="series"></select></label><div id="mlGraph"></div>
    <div id="mlRows"></div><div class="actions"><button id="earlier">Previous</button><span id="position"></span><button id="later">Next</button></div>
    <div id="inspect"></div></article>`;
  if (r.schema && !lastTraining.saved) predictionForm(r.schema);
  resultPages(r);
}

function predictionForm(schema) {
  const form = $("#prediction");
  const inputs = schema.map(field => {
    const label = document.createElement("label");
    label.textContent = field.name;
    const input = document.createElement(field.choices ? "select" : "input");
    if (field.choices) field.choices.forEach(c => input.add(new Option(c,c)));
    else { input.type = "number"; input.step = "any"; }
    input.required = true;
    label.append(input);
    form.querySelector(".features").append(label);
    return input;
  });
  form.onsubmit = event => {
    event.preventDefault();
    const values = Object.fromEntries(schema.map((f,i) => [f.name,inputs[i].value]));
    run(async () => {
      form.querySelector("output").textContent = "";
      const result = await api("ml/predict",{method:"POST",body:JSON.stringify({values})});
      form.querySelector("output").textContent = "Prediction: " + result.prediction;
      notice("Prediction ready.");
    });
  };
}

function resultPages(r) {
  const series = $("#series");
  const views = r.sizes ? ["Cluster sizes","Assignments"] : r.matrix ? ["Correct by class","Errors by class"] :
    r.schema ? ["Actual","Predicted","Absolute error"] : ["Flagged records","All records"];
  views.forEach(name => series.add(new Option(name)));
  let start = 0;
  function show() {
    const mode = series.selectedIndex;
    const all = !r.sizes && !r.schema && !mode ? r.rows.filter(row => row[2] === "Flagged") : r.rows;
    const rows = all.slice(start,start+10);
    let points = rows.map(([id,a,b]) => [String(id), !r.schema || mode === 0 ? a : mode === 1 ? b : Math.abs(a-b)]);
    if (r.sizes && !mode) points = r.sizes.map((count,i) => ["Group "+(i+1),count]);
    if (r.matrix) points = r.matrix.map((row,i) => [r.labels[i],mode ? row.reduce((a,b)=>a+b,0)-row[i] : row[i]]);
    $("#mlGraph").innerHTML = points.length ? graph(points,"bar") : "<p>No records flagged.</p>";
    $("#mlRows").innerHTML = tableHTML(r.columns,rows);
    $("#position").textContent = all.length ? (start+1)+" to "+(start+rows.length)+" of "+all.length : "0 records";
    $("#earlier").disabled = start === 0;
    $("#later").disabled = start + 10 >= all.length;
    $("#inspect").replaceChildren();
    if (!r.schema) rows.forEach(([id],i) => {
      const cell = document.querySelectorAll("#mlRows tbody tr")[i].cells[0];
      const button = document.createElement("button");
      button.textContent = "View " + id;
      button.onclick = () => run(async () => {
        const data = await api("preview?page="+Math.ceil(id/10));
        $("#inspect").innerHTML = "<h2>Record "+id+"</h2>"+tableHTML(dataset.fields.map(f=>f.name),[data.rows[(id-1)%10]]);
        notice("");
      });
      cell.replaceChildren(button);
    });
  }
  series.onchange = () => { start = 0; show(); };
  $("#earlier").onclick = () => { start -= 10; show(); };
  $("#later").onclick = () => { start += 10; show(); };
  show();
}

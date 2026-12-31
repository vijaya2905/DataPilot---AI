// Only the visible window is kept here. SQLite holds the conversation.
let conversation = [];
let conversationId = null;
let conversationName = "";
let pendingQuestion = null;

function resetAssistant() {
  pendingQuestion?.abort();
  pendingQuestion = null;
  conversation = [];
  conversationId = null;
  conversationName = "";
}

function assistantPage() {
  return `<div class="row intro"><div><h1>AI Assistant</h1>
    <p>Local NLP for dataset questions. Each question is calculated independently.</p></div>
    <div class="actions"><button data-page="7" id="allChats">Saved chats</button>
      <button id="clearChat">New conversation</button></div></div>
    <div class="actions"><strong id="chatName"></strong><button id="renameChat">Rename</button>
      <button id="deleteChat">Delete conversation</button></div>
    <article class="block chat">
      <div class="connection"><span class="tile">${icon(5)}</span>
        <div><strong id="connectedFile"></strong><p>${dataset.rows.toLocaleString()} rows &middot; ${dataset.columns} columns &middot; Local session</p></div>
      </div>
      <div role="log" aria-label="Dataset conversation" tabindex="0" id="messages"></div>
      <div id="suggestions" aria-label="Suggested questions"></div>
      <form id="askForm">
        <input id="question" aria-label="Question about the current dataset" maxlength="400" required
          autocomplete="off" spellcheck="false" placeholder="Ask about your data...">
        <button class="primary">Send</button>
      </form>
      <p class="chatHint" role="status" id="chatStatus"></p>
    </article>`;
}

function suggestions() {
  const questions = ["Dataset summary", "List columns", "How many duplicate rows?"];
  const usable = dataset.fields.filter(f => !f.name.includes('"') && f.name.length <= 100);
  const numbers = usable.filter(f => f.kind === "numeric");
  const group = usable.find(f => f.kind === "categorical");
  const quote = field => '"' + field.name + '"';
  if (numbers.length) questions.push("Average of " + quote(numbers[0]));
  if (group) questions.push("Frequency of " + quote(group));
  if (group && numbers.length) questions.push("Sum of " + quote(numbers[0]) + " by " + quote(group));
  if (numbers.length > 1) questions.push("Correlation between " + quote(numbers[0]) + " and " + quote(numbers[1]));
  if (!numbers.length && usable.length) questions.push("Missing values in " + quote(usable[0]));
  return questions;
}

function addBubble(message) {
  const bubble = document.createElement("div");
  bubble.className = "bubble " + message.role;
  const heading = document.createElement("strong");
  heading.textContent = message.role === "user" ? "You" : "DataPilot";
  const paragraph = document.createElement("p");
  paragraph.textContent = message.answer;
  bubble.append(heading, paragraph);
  if (message.columns?.length) {
    const table = document.createElement("div");
    // The shared table helper escapes every header and cell.
    table.innerHTML = tableHTML(message.columns, message.rows);
    bubble.append(table);
  }
  if (message.role === "assistant") {
    const copy = document.createElement("button");
    copy.textContent = "Copy answer";
    copy.onclick = async () => {
      const lines = [message.answer];
      if (message.columns?.length) {
        for (const row of [message.columns, ...message.rows]) {
          lines.push(row.map(v => v == null ? "Missing" : String(v)).join(" | "));
        }
      }
      try {
        await navigator.clipboard.writeText(lines.join("\n"));
        copy.textContent = "Copied";
      } catch {
        copy.textContent = "Clipboard unavailable. Select the text to copy.";
      }
    };
    bubble.append(copy);
  }
  $("#messages").append(bubble);
}

function refreshChat() {
  const log = $("#messages");
  if (!log) return;
  $("#chatName").textContent = conversationName || "New conversation";
  $("#renameChat").disabled = $("#deleteChat").disabled = !conversationId || Boolean(pendingQuestion);
  log.replaceChildren();
  if (!conversation.length) {
    addBubble({role:"intro",answer:"What would you like to calculate? Pick a question below or name a column. Use double quotes around complex names and add a filter with “where”."});
  }
  conversation.forEach(addBubble);
  if (pendingQuestion) addBubble({role:"waiting",answer:"Checking your dataset..."});
  $("#askForm button").disabled = Boolean(pendingQuestion);
  $("#chatStatus").textContent = pendingQuestion ? "Processing locally..." :
    "Enter to send · Saved locally · Last 20 exchanges shown here. Earlier messages are in History.";
  log.scrollTop = log.scrollHeight;
}

function bindAssistant() {
  $("#allChats").onclick = () => { historyFilter = "assistant"; };
  $("#renameChat").onclick = () => run(async () => {
    const title = await renameChat(conversationId,conversationName);
    if (title) conversationName = title;
    refreshChat();
    notice("");
  });
  $("#deleteChat").onclick = () => run(async () => {
    await deleteSaved({id:conversationId,category:"assistant",title:conversationName});
    refreshChat();
  });
  $("#connectedFile").textContent = dataset.name;
  const field = $("#question");
  for (const suggestion of suggestions()) {
    const button = document.createElement("button");
    button.textContent = suggestion;
    button.onclick = () => {
      field.value = suggestion;
      field.focus();
    };
    $("#suggestions").append(button);
  }
  $("#clearChat").onclick = () => {
    resetAssistant();
    field.value = "";
    refreshChat();
    field.focus();
  };
  $("#askForm").onsubmit = async event => {
    event.preventDefault();
    const question = field.value.trim();
    if (pendingQuestion) return;
    if (!question) {
      $("#chatStatus").textContent = "Enter a question before sending.";
      return;
    }
    const controller = new AbortController();
    pendingQuestion = controller;
    conversation = conversation.slice(-38);
    conversation.push({role:"user",answer:question});
    field.value = "";
    field.focus();
    refreshChat();
    try {
      const result = await api("assistant/ask", {method:"POST", signal:controller.signal,
        body:JSON.stringify({question,conversation_id:conversationId})});
      if (pendingQuestion === controller) {
        conversationId = result.conversation_id;
        conversationName ||= question.slice(0,90);
        conversation.push({...result,role:"assistant"});
      }
    } catch (error) {
      if (pendingQuestion === controller) conversation.push({role:"error",
        answer:error instanceof TypeError ? "Cannot reach the local app. Check that FastAPI is running." : error.message});
    } finally {
      if (pendingQuestion === controller) {
        pendingQuestion = null;
        refreshChat();
      }
    }
  };
  refreshChat();
}

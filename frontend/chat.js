// chat.js = behaviour of the DATA ASSISTANT page.
// Uses API_BASE (config.js) and showMessage / errorText (common.js).

// ------------------------------------------------------------ LOGIN CHECK
// Same simple check as the welcome page: nothing saved -> back to login.
// (Not real security yet; the backend will check a token in Phase 2.4.)
const email = sessionStorage.getItem("email");
if (email === null) {
  window.location.href = "login.html";
}
document.getElementById("user-email").textContent = email || "";

// ------------------------------------------------------------ GRAB PAGE ELEMENTS
const form = document.getElementById("chat-form");
const questionInput = document.getElementById("question");
const messagesBox = document.getElementById("messages");
const sendButton = form.querySelector("button[type='submit']");

// Earlier turns, sent with each question so follow-ups ("and in South?") make sense.
// The backend accepts at most 10, so we keep only the latest 10.
// (Named chatHistory, not "history", to avoid confusion with the browser's own window.history.)
let chatHistory = [];
const MAX_HISTORY = 10;
const MAX_TABLE_ROWS = 20;   // rows shown per query in the fold-out (the backend sends up to 100)

// ------------------------------------------------------------ DRAWING MESSAGES
// Add one message bubble and return it (so we can change it later).
function addBubble(role, text) {
  const bubble = document.createElement("div");
  bubble.className = "bubble " + role;      // e.g. "bubble user" -> styled in chat.css
  bubble.textContent = text;                // textContent: shown as plain text, never run as HTML
  messagesBox.appendChild(bubble);
  messagesBox.scrollTop = messagesBox.scrollHeight;   // scroll to the newest message
  return bubble;
}

// Build a small HTML table from columns + rows.
function buildTable(columns, rows) {
  const table = document.createElement("table");

  const headerRow = table.insertRow();
  for (const column of columns) {
    const th = document.createElement("th");
    th.textContent = column;
    headerRow.appendChild(th);
  }

  for (const row of rows.slice(0, MAX_TABLE_ROWS)) {
    const tr = table.insertRow();
    for (const value of row) {
      tr.insertCell().textContent = value === null ? "NULL" : String(value);
    }
  }
  return table;
}

// Under an answer, add a fold-out "Show SQL (n)" with every query the agent tried.
function addSteps(bubble, steps) {
  if (steps.length === 0) return;

  const details = document.createElement("details");   // <details> = click to open/close
  const summary = document.createElement("summary");
  summary.textContent = "Show SQL (" + steps.length + " " + (steps.length === 1 ? "query" : "queries") + ")";
  details.appendChild(summary);

  for (const step of steps) {
    const pre = document.createElement("pre");
    pre.textContent = step.sql || "(unreadable tool call)";
    details.appendChild(pre);

    if (step.ok) {
      details.appendChild(buildTable(step.columns, step.rows));
      if (step.rows.length > MAX_TABLE_ROWS || step.truncated) {
        const note = document.createElement("p");
        note.textContent = "(more rows not shown)";
        details.appendChild(note);
      }
    } else {
      // A failed or blocked query. The agent usually fixes it in the next step.
      const error = document.createElement("p");
      error.className = "error";
      error.textContent = step.error;
      details.appendChild(error);
    }
  }
  bubble.appendChild(details);
}

// ------------------------------------------------------------ SENDING A QUESTION
form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const question = questionInput.value.trim();
  if (!question) return;

  showMessage("", "");
  addBubble("user", question);
  questionInput.value = "";
  sendButton.disabled = true;
  const thinking = addBubble("assistant thinking", "Thinking... (querying the database)");

  try {
    const response = await fetch(API_BASE + "/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question: question, history: chatHistory }),
    });
    const result = await response.json();
    thinking.remove();                              // replace "Thinking..." with the real answer

    if (response.ok) {
      const bubble = addBubble("assistant", result.answer);
      addSteps(bubble, result.steps);

      // Remember this turn, then keep only the latest MAX_HISTORY entries.
      chatHistory.push({ role: "user", content: question });
      chatHistory.push({ role: "assistant", content: result.answer.slice(0, 4000) });
      chatHistory = chatHistory.slice(-MAX_HISTORY);
    } else {
      addBubble("assistant", "Sorry: " + errorText(result));
    }
  } catch (error) {
    thinking.remove();
    showMessage("Could not reach the backend.", "error");
  } finally {
    sendButton.disabled = false;
    questionInput.focus();
  }
});

// Enter sends, Shift+Enter makes a new line.
questionInput.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    form.requestSubmit();          // same as clicking Send (runs the submit handler above)
  }
});

// Example buttons: copy their text into the box.
for (const button of document.querySelectorAll(".example")) {
  button.addEventListener("click", () => {
    questionInput.value = button.textContent;
    questionInput.focus();
  });
}

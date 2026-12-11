// common.js = small helpers shared by several pages (loaded BEFORE the page's own script).
// One copy here instead of the same code pasted into every page script.

// Show a message in <p id="message"> with the "success" or "error" colour (see style.css).
function showMessage(text, kind) {
  const message = document.getElementById("message");
  message.textContent = text;   // textContent = plain text only (safe: can't run as HTML)
  message.className = kind;
}

// Turn a backend error reply into readable text.
// FastAPI sends {"detail": "text"} for our own errors, or a LIST for validation errors (422).
function errorText(result) {
  return typeof result.detail === "string" ? result.detail : "Please check your input.";
}

// Wire up a Show/Hide button for a password input. Returns a function that hides it again.
function setupPasswordToggle(inputId, buttonId) {
  const input = document.getElementById(inputId);
  const button = document.getElementById(buttonId);

  button.addEventListener("click", () => {
    const isHidden = input.type === "password";
    input.type = isHidden ? "text" : "password";        // flip dots <-> readable text
    button.textContent = isHidden ? "Hide" : "Show";    // flip the label
  });

  // The page calls this after a form reset, so the password is hidden again.
  return function hidePassword() {
    input.type = "password";
    button.textContent = "Show";
  };
}

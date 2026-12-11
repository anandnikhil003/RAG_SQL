// script.js = behaviour of the SIGN-UP page. Talks to the backend using "fetch".
// Uses API_BASE (config.js) and showMessage / errorText / setupPasswordToggle (common.js).

// ------------------------------------------------------------ GRAB PAGE ELEMENTS
// document.getElementById("x") finds the HTML element whose id="x".
const form = document.getElementById("signup-form");
const emailInput = document.getElementById("email");
const passwordInput = document.getElementById("password");
const divisionSelect = document.getElementById("division");
const submitButton = form.querySelector("button[type='submit']");

// Show/Hide password button; keep the returned function to re-hide after a reset.
const hidePassword = setupPasswordToggle("password", "toggle-password");

// ------------------------------------------------------------ STEP 1: FILL THE DROPDOWN
// "async" lets us use "await" = wait for the backend without freezing the page.
async function loadDivisions() {
  try {
    const response = await fetch(API_BASE + "/api/divisions");
    if (!response.ok) throw new Error("Server returned " + response.status);

    // JSON text -> JavaScript array: [{id: 1, name: "..."}, ...]
    const divisions = await response.json();

    // Replace "Loading..." with a placeholder option
    divisionSelect.innerHTML = "";
    const placeholder = document.createElement("option");
    placeholder.value = "";
    placeholder.textContent = "-- choose a division --";
    divisionSelect.appendChild(placeholder);

    // One <option> per division: value = id (sent to backend), text = name (seen by user)
    for (const division of divisions) {
      const option = document.createElement("option");
      option.value = division.id;
      option.textContent = division.name;
      divisionSelect.appendChild(option);
    }
  } catch (error) {
    showMessage("Could not load divisions. Is the backend running?", "error");
  }
}

// ------------------------------------------------------------ STEP 2: SEND THE FORM
form.addEventListener("submit", async (event) => {
  event.preventDefault();           // stop the browser's default page reload
  submitButton.disabled = true;     // prevent double-clicks while waiting
  showMessage("", "");

  try {
    // POST = "send data". Body matches SignupRequest in backend/schemas.py.
    const response = await fetch(API_BASE + "/api/signup", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        email: emailInput.value,
        password: passwordInput.value,
        node_id: Number(divisionSelect.value),   // dropdown value is text -> number
      }),
    });

    const result = await response.json();

    if (response.ok) {
      showMessage(
        "Created user #" + result.user_id + " (" + result.email + ") in " + result.division,
        "success"
      );
      form.reset();
      hidePassword();
    } else {
      showMessage(errorText(result), "error");
    }
  } catch (error) {
    showMessage("Could not reach the backend.", "error");
  } finally {
    submitButton.disabled = false;
  }
});

// ------------------------------------------------------------ RUN ON PAGE LOAD
loadDivisions();

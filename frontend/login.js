// login.js = behaviour of the LOGIN page.
// Uses API_BASE (config.js) and showMessage / errorText / setupPasswordToggle (common.js).

// ------------------------------------------------------------ GRAB PAGE ELEMENTS
const form = document.getElementById("login-form");
const emailInput = document.getElementById("email");
const passwordInput = document.getElementById("password");
const submitButton = form.querySelector("button[type='submit']");

setupPasswordToggle("password", "toggle-password");

// ------------------------------------------------------------ SEND THE LOGIN
form.addEventListener("submit", async (event) => {
  event.preventDefault();           // don't let the browser reload the page
  submitButton.disabled = true;
  showMessage("", "");

  try {
    const response = await fetch(API_BASE + "/api/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        email: emailInput.value,
        password: passwordInput.value,
      }),
    });

    const result = await response.json();

    if (response.ok) {
      // Remember who logged in (this tab only) so the welcome page can show it.
      // Only email + division, never the password. NOT secure proof of login: it can be
      // edited in the browser. Signed tokens come in Phase 2b.
      sessionStorage.setItem("email", result.email);
      sessionStorage.setItem("division", result.division);
      window.location.href = "welcome.html";   // redirect
    } else {
      showMessage(errorText(result), "error");
    }
  } catch (error) {
    showMessage("Could not reach the backend.", "error");
  } finally {
    submitButton.disabled = false;
  }
});

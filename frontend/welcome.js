// welcome.js = behaviour of the welcome page.

// Read what login.js saved in this tab's sessionStorage (null if nothing was saved).
const email = sessionStorage.getItem("email");
const division = sessionStorage.getItem("division");

if (email === null || division === null) {
  // Nobody logged in (e.g. someone typed welcome.html in the address bar) -> back to login.
  window.location.href = "login.html";
} else {
  // textContent puts plain text on the page (safe: it can't run as HTML/JavaScript).
  document.getElementById("user-email").textContent = email;
  document.getElementById("user-division").textContent = division;
}

// Log out: empty the notebook and return to the login page.
document.getElementById("logout").addEventListener("click", () => {
  sessionStorage.clear();
  window.location.href = "login.html";
});

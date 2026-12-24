(() => {
  const el = (id) => document.getElementById(id);
  const notices = {
    domain: "Choose a verified @rvce.edu.in Google account.",
    register: "No account yet. Register with your RVCE email first.",
    retry: "Authorization was cancelled or expired. Please try again.",
    starred: "★ Thanks for starring FindBack!",
  };
  const status = new URLSearchParams(location.search).get("status");
  if (Object.hasOwn(notices, status)) {
    el("notice").textContent = notices[status];
    history.replaceState(null, "", "/");
  }
  async function go(path, button) {
    button.disabled = true;
    try {
      const r = await fetch("/auth/" + path, {
        method: "POST",
        headers: { "X-Findback": "1" },
      });
      const data = await r.json();
      if (!r.ok) throw Error(data.detail || "Please try again.");
      if (path === "logout") localStorage.removeItem("fb-seen");
      location.assign(data.url || "/");
    } catch (e) {
      el("notice").textContent = e.message;
      button.disabled = false;
    }
  }
  if (el("login")) {
    let mode;
    function choose(register) {
      mode = register ? "register" : "login";
      el("login").setAttribute("aria-pressed", String(!register));
      el("register").setAttribute("aria-pressed", String(register));
      el("heading").textContent = register ? "Join FindBack" : "Welcome back";
      el("hint").textContent = register
        ? "Create your campus profile with your RVCE Google account. Your email stays private."
        : "Use your college Google account to open your reports and inbox.";
      el("action").textContent = register
        ? "Register with Google"
        : "Sign in with Google";
    }
    choose(status === "register");
    el("login").onclick = () => choose(false);
    el("register").onclick = () => choose(true);
    el("continue").onclick = () => go("start/" + mode, el("continue"));
  } else {
    el("logout").onclick = () => go("logout", el("logout"));
    el("star").onclick = () => go("start/star", el("star"));
    if (status === "starred") el("star").textContent = "★ Starred";
  }
  window.addEventListener("pageshow", (e) => {
    if (e.persisted) location.reload();
  });
})();

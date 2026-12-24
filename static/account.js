(() => {
  const el = (id) => document.getElementById(id);
  const notices = {
    mismatch: "Choose the Google account matching the email you entered.",
    domain: "Choose a verified @rvce.edu.in Google account.",
    register: "No account yet. Register with your RVCE email first.",
    retry: "Authorization was cancelled or expired. Please try again.",
    star_failed: "GitHub did not confirm a star. Please try again.",
    starred: "★ Thanks for starring FindBack!",
  };
  const status = new URLSearchParams(location.search).get("status");
  if (Object.hasOwn(notices, status)) {
    el("notice").textContent = notices[status];
    history.replaceState(null, "", "/");
  }
  async function go(path, button) {
    const old = button.innerHTML;
    button.disabled = true;
    button.textContent = "Connecting…";
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 10000);
    try {
      const r = await fetch("/auth/" + path, {
        method: "POST",
        signal: controller.signal,
        headers: {
          "X-Findback": "1",
          ...(path === "start/register"
            ? { "X-Campus-Email": el("email").value.trim() }
            : {}),
        },
      });
      const data = await r.json();
      if (!r.ok) throw Error(data.detail || "Please try again.");
      if (path === "logout") localStorage.removeItem("fb-seen");
      if (data.manual) {
        location.assign(data.url);
        return;
      }
      location.assign(data.url || "/");
    } catch (e) {
      el("notice").textContent =
        e.name === "AbortError"
          ? "Connection timed out. Please try again."
          : e.message;
    } finally {
      clearTimeout(timer);
      button.innerHTML = old;
      button.disabled = false;
    }
  }
  if (el("login")) {
    let mode;
    function choose(register) {
      el("emailLabel").hidden = !register;
      el("email").disabled = !register;
      el("email").required = register;
      mode = register ? "register" : "login";
      el("login").setAttribute("aria-current", register ? "false" : "page");
      el("register").setAttribute("aria-current", register ? "page" : "false");
      el("heading").textContent = register ? "Join FindBack" : "Welcome back";
      el("hint").textContent = register
        ? "Enter your college email, then verify it with the same Google account."
        : "Use your college Google account to open your reports and inbox.";
      el("action").textContent = register
        ? "Verify email with Google"
        : "Sign in with Google";
    }
    choose(
      status === "register" ||
        status === "mismatch" ||
        new URLSearchParams(location.search).get("mode") === "register",
    );

    el("accessForm").onsubmit = (e) => {
      e.preventDefault();
      if (
        mode === "register" &&
        !/^[a-z0-9._%+-]+@rvce\.edu\.in$/i.test(el("email").value.trim())
      ) {
        el("notice").textContent = "Enter your @rvce.edu.in email.";
        return;
      }
      go("start/" + mode, el("continue"));
    };
  } else {
    el("logout").onclick = () => go("logout", el("logout"));
  }
  el("star").onclick = () => go("start/star", el("star"));
  if (status === "starred") el("star").textContent = "★ Starred";
  window.addEventListener("pageshow", (e) => {
    if (e.persisted) location.reload();
  });
})();

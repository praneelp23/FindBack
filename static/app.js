"use strict";
const $ = (s) => document.querySelector(s);
const ic = (name) =>
  `<svg aria-hidden="true"><use href="/static/icons.svg#${name}"></use></svg>`;
const esc = (text) =>
  String(text ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
for (const el of document.querySelectorAll("[data-i]")) {
  el.insertAdjacentHTML("afterbegin", ic(el.dataset.i));
  if (!el.ariaLabel) el.ariaLabel = el.textContent.trim();
}
const flow = $("#flow"),
  entry = $("#entry"),
  tip = $("#tip"),
  panel = $("#panel"),
  modal = $("dialog");
let board,
  draft = {},
  photo = "",
  busy = false,
  activeThread = null,
  page = "",
  refreshSerial = 0;
const item = (id) => board.items.find((r) => r.id === id);
const stamp = (d) =>
  new Date(d + "T12:00:00").toLocaleDateString("en-IN", {
    day: "numeric",
    month: "short",
  });
const labels = { lost: "Lost", found: "Found" };
const words = {
  Electronics:
    "earbud earphone earphones headphone headphones airpod airpods earbuds headset buds charger laptop phone iphone mobile cable tablet camera powerbank macbook mouse watch pendrive",
  Bags: "bag backpack rucksack suitcase purse tote schoolbag sling",
  Bottles: "bottles bottle flask tumbler sipper thermos",
  Wallets: "wallet cardholder",
  Keys: "keys key keychain",
  Books: "notebook book diary textbook notes journal",
  Accessories:
    "glasses eyewear spectacles specs sunglasses watch ring chain bracelet umbrella",
  Clothing:
    "shoes shoe trainers sneakers hoodie sweatshirt jacket cap sweater shirt clothes",
};
const places = {
  library: "Central Library",
  canteen: "Food Court",
  cafeteria: "Food Court",
  cafe: "Food Court",
  gate: "Main Gate",
  admin: "Admin Block",
  ground: "Sports Ground",
  field: "Sports Ground",
  cs: "CSE Block",
  cse: "CSE Block",
  bus: "Bus Stop",
  mech: "Mechanical Block",
  hostel: "Hostels",
};
const tokens = (str) => str.toLowerCase().match(/[\p{L}\p{N}]+/gu) || [];
const getPlace = (t) =>
  board.places.find((p) => t.includes(p.toLowerCase())) ||
  tokens(t)
    .map((w) => places[w])
    .find((x) => typeof x === "string");
function parse(t) {
  t = t
    .replace(
      /^(?:has |did )?(?:anyone|somebody|someone|you) (?:see|find|seen|found) /,
      "i lost ",
    )
    .replace(/^i(?:'ve| have) /, "i ")
    .replace(/^i (?:can't|cannot) find /, "i lost ")
    .replace(/^(?:the colou?r is|it(?:'s| is| was)) /, "");
  const parts = tokens(t);
  const cat = Object.keys(words).find((k) =>
    parts.some((w) => words[k].split(" ").includes(w)),
  );
  const kind = /\b(found|picked up|i have someone's)\b/.test(t)
    ? "found"
    : /\b(lost|left|missing|misplaced|forgot|dropped|looking for|can't find)\b/.test(
          t,
        )
      ? "lost"
      : null;
  const title = t
    .replace(
      /^.*?\b(lost|found|left|misplaced|forgot|dropped|looking for|picked up|can't find)\s+/,
      "",
    )
    .replace(/^(my|an?|the|some)\s+/, "")
    .split(
      /\s+(?:near|at|by|in|around|outside|inside|from|on|behind|today|yesterday|this morning|last night)\b/,
    )[0]
    .replace(/[?.!]$/, "")
    .trim();
  return { cat, kind, place: getPlace(t), title };
}
async function api(op, payload) {
  const r = await fetch(
    "/api/" + op,
    payload
      ? {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-Findback": "1" },
          body: JSON.stringify(payload),
        }
      : {},
  );
  if (r.status === 401) {
    location.replace("/");
    throw Error("Please sign in again.");
  }
  const data = await r.json().catch(() => null);
  if (!r.ok || !data)
    throw Error(data?.detail || "Connection failed. Please retry.");
  return data;
}
function seen(key, value) {
  try {
    if (value !== undefined) localStorage.setItem("fb-" + key, value);
    return localStorage.getItem("fb-" + key);
  } catch {
    return null;
  }
}
function dots() {
  $("#inbox .dot").hidden = !board.threads.some(
    (t) =>
      !t.messages.at(-1).mine && seen(t.id) !== String(t.messages.at(-1).id),
  );
  $("#mine .dot").hidden = !board.items.some(
    (r) =>
      r.mine &&
      r.matches?.length &&
      seen(r.id) !== r.matches.map((x) => x.id).join(),
  );
}

function paintMode() {
  const mode = $("#aiMode");
  mode.hidden = false;
  mode.textContent = board.cloud ? "Gemini on" : "Local search";
  if (!board.cloud) $(".privacy").textContent = "Photo matching runs on this server. Keep personal details out of searches.";
  mode.dataset.on = String(board.cloud);
  $("#student").textContent = board.email;
}
async function refresh() {
  const serial = ++refreshSerial;
  const data = await api("board");
  if (tip.textContent.startsWith("Offline.")) tip.textContent = "";
  if (serial !== refreshSerial && board) return;
  board = data;
  paintMode();
  dots();
  if (modal.open) {
    if (
      page === "inbox" &&
      panel.dataset.snapshot !== JSON.stringify(board.threads)
    )
      inbox();
    if (page === "thread") {
      const t = board.threads.find((t) => t.id === activeThread);
      if (!t || t.state !== panel.dataset.state) thread(activeThread);
      else if (String(t.messages.at(-1).id) !== panel.dataset.last)
        paintMessages(t);
    }
    if (
      page === "mine" &&
      panel.dataset.snapshot !== JSON.stringify(board.items)
    )
      mine();
  }
}
async function run(fn) {
  if (busy) return;
  busy = true;
  $("#send").disabled = true;
  $("#error").textContent = "";
  tip.textContent = "";
  try {
    if (!board) await refresh();
    await fn();
  } catch (e) {
    (modal.open ? $("#error") : tip).textContent =
      e.message === "Failed to fetch"
        ? "Cannot reach the board. Check your connection and retry."
        : e.message;
  } finally {
    busy = false;
    input();
  }
}
function input() {
  entry.style.height = "auto";
  entry.style.height = entry.scrollHeight + "px";
  $("#send").disabled = busy || (!entry.value.trim() && !photo);
}
function chat() {
  document.body.classList.add("chat");
  $("#new").hidden = false;
  entry.placeholder = "Message Scout…";
}
function bottom() {
  requestAnimationFrame(() =>
    window.scrollTo({ top: document.body.scrollHeight, behavior: "instant" }),
  );
}
function add(cls, html, parent = flow) {
  const b = document.createElement("div");
  b.className = cls;
  b.innerHTML = html;
  parent.append(b);
  return b;
}
function say(s) {
  chat();
  add("who", '<img alt="" src="/static/mark.svg">Scout');
  add("reply", esc(s));
  bottom();
}
function user(s, img) {
  chat();
  add(
    "bubble",
    (img ? '<img alt="Your photo" src="' + img + '">' : "") + esc(s),
  );
  bottom();
}
function actions(options, where = flow) {
  const b = add("actions", "", where);
  for (const [name, act, style] of options) {
    let btn = document.createElement("button");
    btn.textContent = name;
    btn.type = "button";
    btn.className = style || "";
    btn.onclick = () => run(act);
    b.append(btn);
  }
}
function badge(r) {
  return `<span class="badge ${r.kind}">${r.returned ? "Returned" : labels[r.kind]}</span><small style="display:inline">${r.sample ? "Practice example" : stamp(r.day)}</small>`;
}
function card(r, where = flow, reasons = []) {
  const btn = document.createElement("button");
  btn.className = "card";
  btn.innerHTML =
    (r.photo
      ? `<img loading="lazy" class="thumb" alt="" src="/api/image/${r.id}">`
      : `<span class="thumb">${ic("tags")}</span>`) +
    `<span class="info">${badge(r)}<strong>${esc(r.title)}</strong><small>${esc(r.place)}${reasons.length ? " · " + esc(reasons.join(" · ")) : ""}</small></span>${ic("chevron-right")}`;
  btn.onclick = () =>
    run(async () => {
      await refresh();
      detail(r.id, where === panel ? mine : null);
    });
  where.append(btn);
}
function reset() {
  if (busy) return;
  draft = {};
  flow.replaceChildren();
  entry.value = "";
  entry.placeholder = "I lost my black headphones near the library…";
  photo = "";
  attachment();
  document.body.classList.remove("chat");
  $("#new").hidden = true;
  tip.textContent = "";
  window.scrollTo(0, 0);
}
$("#home").onclick = $("#new").onclick = reset;
entry.oninput = input;
entry.onkeydown = (e) => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
    e.preventDefault();
    $("#compose").requestSubmit();
  }
};
$("#attach").onclick = () => {
  if (!busy) $("#file").click();
};
function attachment() {
  const box = $("#attachment");
  box.hidden = !photo;
  box.innerHTML = photo
    ? `<img alt="Selected item" src="${photo}"><button type="button" aria-label="Remove photo">${ic("x")}</button>`
    : "";
  if (photo)
    box.querySelector("button").onclick = () => {
      photo = "";
      attachment();
    };
  input();
}
async function resize(file) {
  if (!file || file.size > 15000000) throw Error("Choose a photo below 15 MB.");
  const img = await createImageBitmap(file).catch(() => null);
  if (!img) throw Error("Try a JPEG, PNG or WebP photo.");
  const c = document.createElement("canvas"),
    scale = Math.min(1, 1080 / Math.max(img.width, img.height));
  c.width = img.width * scale;
  c.height = img.height * scale;
  if (Math.min(c.width, c.height) < 50) {
    img.close();
    throw Error("Use a larger photo.");
  }
  const ctx = c.getContext("2d");
  ctx.drawImage(img, 0, 0, c.width, c.height);
  img.close();
  return c.toDataURL("image/jpeg", 0.86);
}
$("#file").onchange = (e) => {
  const file = e.target.files[0];
  e.target.value = "";
  if (file)
    run(async () => {
      photo = await resize(file);
      attachment();
      entry.focus();
    });
};
const payloadImage = (s) => s?.split(",")[1] || "";
function start(kind) {
  draft = { kind };
  user(kind === "lost" ? "I lost something" : "I found something");
  say(
    "What’s the item? Tell me its colour and where you " +
      (kind === "lost" ? "last saw" : "found") +
      " it, or add a photo. Keep one identifying detail private.",
  );
  entry.focus();
}
async function demo() {
  draft = {};
  user("Try a different angle of this shoe", "/example.jpg");
  const results = await api("search", { demo: true });
  const hits = results.filter((x) => item(x.id)?.sample);
  say(
    "I compared this photo with 12 practice items. Here’s the closest view. Look at the orange trim and the pattern on the sole.",
  );
  if (hits.length) card(item(hits[0].id), flow, hits[0].reasons);
  add("sub", "Practice search only. A similar photo doesn’t prove ownership.");
  actions([
    ["Search my photo", () => $("#file").click()],
    ["Start a report", () => report({})],
  ]);
  bottom();
}
for (const btn of document.querySelectorAll("[data-start]"))
  btn.onclick = () =>
    run(() =>
      btn.dataset.start === "demo" ? demo() : start(btn.dataset.start),
    );
function guidance() {
  say(
    "I can search reports by description or photo, post a lost or found notice, and help you reach the other person privately. What happened?",
  );
  actions([
    ["I lost something", () => start("lost")],
    ["I found something", () => start("found")],
    ["Try photo search", demo],
  ]);
}
function results(rows, offset = 0) {
  for (const [r, reasons] of rows.slice(offset, offset + 4))
    card(r, flow, reasons);
  if (rows.length > offset + 4) {
    const btn = add("actions", "<button>More results</button>");
    btn.firstChild.onclick = () => {
      btn.remove();
      results(rows, offset + 4);
      bottom();
    };
  }
}
async function ask(s, img) {
  const t = s.toLowerCase().trim();
  if (
    !img &&
    /^(?:i |we )?(?:got it back|found (?:my |the )?(?:item|it)|recovered it|mark returned)[.! ]*$/.test(
      t,
    )
  ) {
    say("Open your report and select “Mark returned” after the handoff.");
    actions([["My reports", mine, "primary"]]);
    return;
  }
  if (
    !img &&
    /^(?:how (?:do|can) i (?:post|report)|report (?:a )?(?:lost|found) item|new report|post a report)/.test(
      t,
    )
  ) {
    report({ kind: t.includes("found") ? "found" : "lost" });
    return;
  }
  if (
    !board.cloud &&
    !img &&
    /^(?:thanks|thank you|ok|okay|cool|great)[! .]*$/.test(t)
  ) {
    say("You’re welcome. Remember to mark the item returned after pickup.");
    return;
  }
  if (
    !board.cloud &&
    !img &&
    /^(hi|hey|hello|help|what can you do|start|hi scout|how does this work)[?!. ]*$/.test(
      t,
    )
  ) {
    guidance();
    return;
  }
  if (!img && /^(my reports|inbox|messages|my items)$/.test(t)) {
    t.startsWith("my") ? mine() : inbox();
    return;
  }
  if (
    !img &&
    /^(yes|post|report|create report|post it|submit|publish)[!. ]*$/.test(t)
  ) {
    report({ ...draft });
    return;
  }
  if (!img && /^(no|cancel|reset|start over)$/.test(t)) {
    draft = {};
    say("Okay, I cleared the draft. What are you looking for?");
    return;
  }
  if (
    !board.cloud &&
    !img &&
    /^(?:how|where|when|can|who|what|do|is|are|will|does)\b/.test(t) &&
    !/(?:lost|found|find|see|seen|left|forgot|misplaced|missing)/.test(t) &&
    !parse(t).cat
  ) {
    guidance();
    return;
  }
  if (
    !img &&
    /^(show |see |list |browse )?(all |recent )?(lost |found )?(items|reports|everything)$/.test(
      t,
    )
  ) {
    const rows = board.items.filter(
      (r) =>
        !r.sample &&
        !r.returned &&
        (!/\b(lost|found)\b/.test(t) || t.includes(r.kind)),
    );
    say(
      rows.length
        ? "Here are the active reports."
        : "No active reports for that search yet. You can post the first one.",
    );
    results(rows.map((r) => [r, []]));
    actions([["New report", () => report({})]]);
    return;
  }
  let ai, analysis;
  if (board.cloud) {
    tip.textContent = "Asking Gemini…";
    const { title, kind, cat, place, day } = draft;
    analysis = await api("understand", {
      message: s,
      image: payloadImage(img),
      previous: { title, kind, cat, place, day },
      cloud: true,
    });
    tip.textContent = "";
    if (analysis.via === "gemini") {
      ai = analysis.draft;
      say(ai.reply || "What else can you tell me about the item?");
      add(
        "sub",
        esc(["Gemini", ai.title, ai.place, ai.day].filter(Boolean).join(" · ")),
      );
      if (["help", "unrelated"].includes(ai.kind)) return;
      if (ai.kind === "resolved") {
        actions([["My reports", mine, "primary"]]);
        return;
      }
      draft = {
        title: ai.title,
        kind: ai.kind,
        cat: ai.cat,
        place: ai.place,
        day: ai.day,
        img: img || (!ai.new_item ? draft.img : ""),
      };
      if (!draft.title && !draft.img) return;
    } else
      say(
        (analysis.issue || "Gemini unavailable.") +
          " Using local search for this message.",
      );
  }
  if (!ai) {
    const q = parse(t);
    const generic =
      /^(i )?(have )?(lost|found|misplaced|missing)( an? item| something| it)?[!. ]*$/.test(
        t,
      );
    if (q.kind && (!generic || !draft.title)) draft = {};
    if (q.cat && draft.cat && q.cat !== draft.cat && !q.kind)
      draft = { kind: draft.kind };
    if (q.kind) draft.kind = q.kind;
    if (q.place) draft.place = q.place;
    if (q.cat) draft.cat = q.cat;
    if (img) draft.img = img;
    if (t.includes("yesterday"))
      draft.day = new Date(Date.parse(board.today) - 86400000)
        .toISOString()
        .slice(0, 10);
    if (t.includes("today")) draft.day = board.today;
    const onlyWhere =
      q.place &&
      !q.cat &&
      (!q.title ||
        q.title.includes(q.place.toLowerCase()) ||
        tokens(q.title).some((w) => Object.hasOwn(places, w)));
    if (
      !generic &&
      !onlyWhere &&
      q.title &&
      !/^(near |at |in |yesterday|today|something|it was|i lost something)/.test(
        q.title,
      )
    ) {
      if (!draft.title || q.cat || q.kind) draft.title = q.title.slice(0, 64);
      else draft.title = (q.title + " " + draft.title).slice(0, 64);
    }
    if (!draft.title && !draft.img) {
      say(
        "What item " +
          (draft.kind === "found" ? "did you find" : "are you looking for") +
          "? A few words or a photo will do.",
      );
      return;
    }
  }
  const d = { ...draft };
  let photos = [];
  if (d.img) {
    tip.textContent = "Comparing photos…";
    photos =
      img && analysis
        ? analysis.photos
        : await api("search", { image: payloadImage(d.img) });
    tip.textContent = "";
  }
  const terms = tokens(d.title || "").filter(
    (w) =>
      w.length >= 2 &&
      ![
        "the",
        "it",
        "was",
        "my",
        "and",
        "with",
        "of",
        "have",
        "is",
        "its",
      ].includes(w),
  );
  const hits = [];
  for (const r of board.items) {
    if (r.returned || r.sample || r.mine || r.kind === d.kind) continue;
    if (d.day && d.kind && (d.kind === "lost" ? r.day < d.day : r.day > d.day))
      continue;
    const why = [],
      idx = photos.findIndex((x) => x.id === r.id);
    let score = 0;
    if (idx >= 0) {
      score += 6 + 4 / (idx + 1);
      why.push("Similar photo");
    }
    const rw = tokens(r.title + " " + r.note);
    const overlap = terms.filter((w) => rw.includes(w));
    if (overlap.length) {
      score += overlap.length * 2;
      why.push("Similar description");
    }
    if (r.category === d.cat) {
      score += 3;
      why.push("Same category");
    }
    if (idx < 0 && !overlap.length) continue;
    if (r.place === d.place) {
      score += 3;
      why.push("Same area");
    }
    hits.push([r, why, score]);
  }
  hits.sort((a, b) => b[2] - a[2]);
  const area = d.place ? " near " + d.place : "";
  if (d.title) d.title = d.title[0].toUpperCase() + d.title.slice(1);
  const summary = hits.length
    ? `I found ${hits.length} possible ${hits.length === 1 ? "lead" : "leads"}${area ? " for your search" + area : ""}. Check the details before contacting anyone.`
    : `I couldn’t find a likely match${area}. ${d.kind ? "Post a report so you can check for future matches in My reports." : "Did you lose this item or find it?"}`;
  if (ai) add("reply", esc(summary));
  else say(summary);
  results(hits);
  actions(
    d.kind
      ? [
          [
            d.kind === "lost" ? "Report lost item" : "Report found item",
            () => report(d),
            "primary",
          ],
          ["Add a photo", () => $("#file").click()],
        ]
      : [
          ["I lost it", () => report({ ...d, kind: "lost" })],
          ["I found it", () => report({ ...d, kind: "found" })],
        ],
  );
  if (!ai && !hits.length && !d.place)
    add(
      "sub",
      "Add a location in chat, for example “near the library”, to help narrow down your report.",
    );
  if (
    !hits.length &&
    board.items.some((r) => !r.sample && !r.returned && !r.mine)
  )
    actions([["See all active reports", () => ask("show all reports", "")]]);
  bottom();
}
$("#compose").onsubmit = (e) => {
  e.preventDefault();
  const s = entry.value.trim(),
    img = photo;
  if ((!s && !img) || busy) return;
  run(async () => {
    await refresh();
    user(s, img);
    entry.value = "";
    photo = "";
    attachment();
    try {
      await ask(s, img);
    } catch (err) {
      entry.value = s;
      photo = img;
      attachment();
      throw err;
    }
  });
};
// All report and contact writes require a review step.
function show(title, html, view = "", previous = null) {
  page = view;
  panel.innerHTML = html;
  $("#error").textContent = "";
  $("dialog h2").textContent = title;
  $("#back").hidden = !previous;
  $("#back").onclick = previous;
  if (!modal.open) modal.showModal();
  modal.scrollTop = 0;
}
$("#close").onclick = () => modal.close();
modal.onclose = () => {
  page = "";
  activeThread = null;
};
function options(list, selected) {
  return list
    .map(
      (value) =>
        `<option ${value === selected ? "selected" : ""}>${esc(value)}</option>`,
    )
    .join("");
}
function bindForm(fn) {
  const form = panel.querySelector("form");
  form.onsubmit = (e) => {
    e.preventDefault();
    const data = Object.fromEntries(new FormData(form));
    run(async () => {
      const btn = form.querySelector("[type=submit]");
      btn.disabled = true;
      try {
        await fn(data);
      } finally {
        btn.disabled = false;
      }
    });
  };
}
function report(d) {
  const min = new Date(Date.parse(board.today) - 30 * 86400000)
    .toISOString()
    .slice(0, 10);
  show(
    "Review your report",
    `<form>
 <p class="notice">Public for up to 30 days. Keep names, IDs, phone numbers and unique marks out of your listing.</p>
 <label>What happened?<select name="kind"><option value="lost">I lost an item</option><option value="found" ${d.kind === "found" ? "selected" : ""}>I found an item</option></select></label>
 <label>Item<input required name="title" maxlength="64" value="${esc(d.title)}" placeholder="e.g. Blue steel bottle"></label>
 <label>Category<select required name="category"><option value="">Select category</option>${options(board.categories, d.cat)}</select></label>
 <label>Campus area<select name="place" required><option value="">Select nearest area</option>${options(board.places, d.place)}</select></label>
 <label>When? (India time)<input type="date" name="day" required min="${min}" max="${board.today}" value="${d.day || board.today}"></label>
 <label>Public description (optional)<textarea name="note" maxlength="320" placeholder="Colour, brand or general area"></textarea></label>
 <label id="verify">Ask the owner a question<input name="question" maxlength="160" value="What hidden detail can you describe?"></label>
 <div id="reportPhoto"></div><label>Photo (optional)<input type="file" accept="image/jpeg,image/png,image/webp" id="upload"></label>
 <small>Your reports are linked to your RVCE account.</small>
 <button class="full primary" type="submit">Publish report</button></form>`,
  );
  const kind = panel.querySelector("[name=kind]"),
    sync = () => {
      $("#verify").hidden = kind.value === "lost";
      $("#verify input").disabled = kind.value === "lost";
      $("#verify input").required = kind.value === "found";
    };
  kind.onchange = sync;
  sync();
  const preview = () => {
    $("#reportPhoto").innerHTML = d.img
      ? `<div class="row"><img class="thumb" alt="Your upload" src="${d.img}"><button type="button">Remove photo</button></div>`
      : "";
    if (d.img)
      $("#reportPhoto button").onclick = () => {
        d.img = "";
        $("#upload").value = "";
        preview();
      };
  };
  preview();
  $("#upload").onchange = (e) => {
    const file = e.target.files[0];
    if (file)
      run(async () => {
        d.img = "";
        preview();
        d.img = await resize(file);
        preview();
      });
  };
  bindForm(async (data) => {
    const saved = await api("report", { ...data, image: payloadImage(d.img) });
    modal.close();
    draft = {};
    say(
      "Your report is on the campus board. Check My reports for matches and Inbox for replies.",
    );
    await refresh();
    const r = item(saved.id);
    if (r) {
      card(r);
      if (r.matches.length) {
        say("These reports may be related.");
        results(r.matches.map((m) => [item(m.id), m.reasons]));
      }
    }
    bottom();
  });
}
function mine() {
  show(
    "My reports",
    '<p class="sub">Only reports posted by your account appear here. Matches update while you’re online.</p>',
    "mine",
  );
  panel.dataset.snapshot = JSON.stringify(board.items);
  const list = board.items.filter((r) => r.mine);
  if (!list.length) add("reply", "You haven’t posted anything yet.", panel);
  for (const r of list) {
    card(
      r,
      panel,
      [r.matches?.length ? `${r.matches.length} possible matches` : ""].filter(
        Boolean,
      ),
    );
    if (r.matches) seen(r.id, r.matches.map((m) => m.id).join());
  }
  dots();
  actions([["New report", () => report({}), "primary"]], panel);
}
function detail(id, prev) {
  const r = item(id);
  if (!r) {
    show("Report unavailable", "It may have expired or been removed.");
    return;
  }
  show(
    "Item details",
    `${r.photo ? `<img class="photo" alt="Item" src="/api/image/${id}">` : ""}<p>${badge(r)}</p><h2>${esc(r.title)}</h2><p class="sub">${esc(r.place)} · ${esc(r.category)}</p><p>${esc(r.note)}</p>`,
    "detail",
    prev,
  );
  if (r.sample) return;
  if (r.mine) {
    if (r.matches?.length) {
      add("who", "Possible matches", panel);
      for (const m of r.matches) {
        card(item(m.id), panel, m.reasons);
        panel.lastChild.onclick = () => detail(m.id, () => detail(id, prev));
      }
    }
    const opts = [];
    if (!r.returned)
      opts.push(["Mark returned", () => confirmOp("return", r), "primary"]);
    opts.push(["Delete", () => confirmOp("delete", r), "danger"]);
    actions(opts, panel);
    return;
  }
  if (r.returned) return;
  const existing = board.threads.find((t) => t.report === id);
  if (existing) {
    actions(
      [["View conversation", () => thread(existing.id), "primary"]],
      panel,
    );
    return;
  }
  add(
    "notice",
    "Only the poster will see your reply in the app. Avoid personal contact information, passwords, payments or identity documents.",
    panel,
  );
  const question =
    r.kind === "found"
      ? r.question
      : "Where did you find it? Ask the owner for one distinguishing detail before meeting.";
  add(
    "",
    `<form><label>${esc(question)}<textarea name="body" required maxlength="500" placeholder="Write a private reply…"></textarea></label><button class="full primary" type="submit">${r.kind === "found" ? "Send ownership claim" : "I found this item"}</button></form>`,
    panel,
  );
  bindForm(async (data) => {
    const a = await api("contact", { report: id, ...data });
    await refresh();
    thread(a.id);
  });
}
function confirmOp(op, r) {
  const remove = op === "delete";
  show(
    remove ? "Delete report?" : "Confirm handoff",
    remove
      ? "This permanently removes the listing and its conversations from the board."
      : "Only confirm if the owner has collected the item. This will close all conversations and remove the listing from search.",
    "confirm",
    () => detail(r.id, mine),
  );
  actions(
    [
      [
        remove ? "Delete permanently" : "Item returned",
        async () => {
          await api(op, { report: r.id });
          await refresh();
          mine();
        },
        "primary",
      ],
      ["Cancel", () => detail(r.id, mine)],
    ],
    panel,
  );
}
function inbox() {
  show(
    "Inbox",
    '<p class="sub">Private conversations for your RVCE account. Replies refresh automatically.</p>',
    "inbox",
  );
  panel.dataset.snapshot = JSON.stringify(board.threads);
  if (!board.threads.length)
    add(
      "reply",
      "No messages yet. Contact a report or wait for someone to reply to yours.",
      panel,
    );
  for (const t of board.threads) {
    const m = t.messages.at(-1),
      r = item(t.report),
      unread = !m.mine && seen(t.id) !== String(m.id);
    const btn = document.createElement("button");
    btn.className = "card";
    btn.innerHTML = `<span class="info"><small>${unread ? "● New · " : ""}${esc(t.state)} · ${t.author ? "Your report" : "Your enquiry"}</small><strong>${esc(r.title)}</strong>${esc(m.body.slice(0, 70))}</span>${ic("chevron-right")}`;
    btn.onclick = () => thread(t.id);
    panel.append(btn);
  }
}
function paintMessages(t) {
  const msgs = panel.querySelector(".msgs");
  msgs.innerHTML = t.messages
    .map(
      (m) =>
        `<p class="${m.mine ? "own" : ""}"><small>${m.mine ? "You" : t.author ? "Respondent" : "Poster"} · ${new Date(m.created * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}</small><br>${esc(m.body)}</p>`,
    )
    .join("");
  msgs.scrollTop = msgs.scrollHeight;
  panel.dataset.last = t.messages.at(-1).id;
  seen(t.id, panel.dataset.last);
  dots();
}
function thread(id) {
  const t = board.threads.find((t) => t.id === id);
  if (!t) return inbox();
  const r = item(t.report);
  activeThread = id;
  show(
    "Private conversation",
    `<h3>${esc(r.title)}</h3><p class="sub">${esc(r.place)} · ${r.returned ? "Returned" : t.state}</p>${r.question ? "<p>" + esc(r.question) + "</p>" : ""}<div class="msgs" role="log"></div>`,
    "thread",
    inbox,
  );
  panel.dataset.state = t.state;
  paintMessages(t);
  const command = async (op) => {
    await api(op, { report: r.id, thread: id });
    await refresh();
    thread(id);
  };
  if (t.state === "closed") {
    add("sub", "This conversation is closed.", panel);
    return;
  }
  if (t.state === "pending") {
    add(
      "notice",
      t.author
        ? "Review the reply. Opening chat lets you ask for more proof."
        : "Sent. Wait for the poster to open the chat before sending another message.",
      panel,
    );
    actions(
      [
        ...(t.author
          ? [["Open chat", () => command("accept"), "primary"]]
          : []),
        ["Close request", () => command("close"), "danger"],
      ],
      panel,
    );
  } else {
    add(
      "notice",
      "Confirm a detail only the owner knows. Meet at a staffed campus desk. Never send money or codes.",
      panel,
    );
    add(
      "",
      `<form><label>Message<textarea required name="body" maxlength="500"></textarea></label><button class="full primary" type="submit">Send message</button></form>`,
      panel,
    );
    bindForm(async (d) => {
      await api("message", { report: r.id, thread: id, ...d });
      await refresh();
      thread(id);
    });
    actions(
      [
        ...(t.author ? [["Mark returned", () => confirmOp("return", r)]] : []),
        ["End chat", () => command("close"), "danger"],
      ],
      panel,
    );
  }
}
function help() {
  show(
    "How FindBack works",
    `<h3>1. Describe an item</h3><p>Try “I lost a green bottle by the library” or attach a photo. Gemini processes searches automatically when configured. Local search takes over if unavailable. Check the draft before publishing. Type “show all reports” to browse.</p>
 <h3>2. Compare possible matches</h3><p>A DINOv2 model compares photos on this server. Search photos are processed in memory. Similarity is a clue, never proof of ownership.</p>
 <h3>3. Decide what to share</h3><p>Only a confirmed report makes your listing public. Photos are re-encoded without metadata. Keep faces, IDs and identifying marks out of images.</p>
 <h3>4. Return safely</h3><p>Ask for a private detail, then meet at a staffed desk. The poster marks the item returned. Log out when using a shared device.</p>
 <p class="sub">Independent RVCE campus prototype by Praneel P. Reports and messages are stored on the server for up to 30 days, with periodic cleanup. Messages aren’t end-to-end encrypted. Practice examples use Unsplash photos.</p>`,
  );
}
$("#mine").onclick = () =>
  run(async () => {
    await refresh();
    mine();
  });
$("#inbox").onclick = () =>
  run(async () => {
    await refresh();
    inbox();
  });
$("#help").onclick = $("#explain").onclick = help;
run(async () => {});
setInterval(() => {
  if (!document.hidden && !busy)
    refresh().catch(() => {
      tip.textContent = "Offline. Check your connection.";
    });
}, 7000);

/* The window's behaviour. All keyboard access goes through window.pywebview.api
   (see bridge.py). There is deliberately no stand-in for it: if it is missing,
   the page stays disabled and can never report a send that did not happen. */
"use strict";

const SWATCHES = [
  "ff0000", "ff8000", "ffff00", "00ff00", "00ffa0", "00ffff",
  "0080ff", "0000ff", "8000ff", "ff00ff", "ff4080", "ffffff",
];
const OFF = "000000";
/* Starting colors of the rainbow effect, one per block of 22 key positions
   (see gradient_payload in lighting.py). */
const RAINBOW_STARTS = ["ff0000", "0000ff", "00ff09", "b700ff", "f7ff00", "00ffea"];
const EFFECT_NOTES = {
  breathing: "One color fades in and out on every key. The preview is approximate.",
  rainbow: "Colors cycle on the keyboard by themselves. The preview is approximate.",
};
const $ = (id) => document.getElementById(id);

const state = {
  api: null,
  mode: "static",      // "static", "breathing" or "rainbow"
  keys: [],            // {id, label, x, row, width, el}
  colors: {},          // id -> "rrggbb"
  selected: new Set(),
  hsv: [240 / 360, 1, 1],
  brush: "0000ff",
  hexDirty: false,
  busy: false,
  dirty: false,        // design differs from what was last applied
};

/* ---- colour maths ---- */
const clamp = (v) => Math.min(Math.max(v, 0), 1);
const toRgb = (hex) => [0, 2, 4].map((i) => parseInt(hex.slice(i, i + 2), 16));
const toHex = (rgb) => rgb.map((v) => v.toString(16).padStart(2, "0")).join("");

function hsvToHex(h, s, v) {
  const channel = (n) => {
    const k = (n + h * 6) % 6;
    return Math.round(255 * (v - v * s * Math.max(0, Math.min(k, 4 - k, 1))));
  };
  return toHex([channel(5), channel(3), channel(1)]);
}

function hexToHsv(hex) {
  const [r, g, b] = toRgb(hex).map((v) => v / 255);
  const max = Math.max(r, g, b);
  const span = max - Math.min(r, g, b);
  let h = 0;
  if (span) {
    if (max === r) h = ((g - b) / span + 6) % 6;
    else if (max === g) h = (b - r) / span + 2;
    else h = (r - g) / span + 4;
  }
  return [h / 6, max ? span / max : 0, max];
}

/* On-screen legend: lightened until readable. Never changes the value sent. */
function legendColor(hex) {
  let rgb = toRgb(hex);
  const light = ([r, g, b]) => 0.299 * r + 0.587 * g + 0.114 * b;
  while (light(rgb) < 150) rgb = rgb.map((v) => Math.min(255, Math.round(v + (255 - v) * 0.08) + 1));
  return "#" + toHex(rgb);
}

/* ---- drawing ---- */
function drawKey(id) {
  const key = state.keys[id];
  const still = state.mode === "static";
  const hex = still ? state.colors[id]
    : state.mode === "breathing" ? state.brush : RAINBOW_STARTS[Math.floor(id / 22)];
  key.el.classList.toggle("unlit", hex === OFF);
  key.el.style.setProperty("--c", "#" + hex);
  key.el.style.setProperty("--legend", hex === OFF ? "#74777f" : legendColor(hex));
  key.el.setAttribute("aria-pressed", still && state.selected.has(id));
  key.el.setAttribute("aria-label", `${key.label} key, ${hex === OFF ? "off" : "#" + hex}`);
}

function drawBrush() {
  const [h, s, v] = state.hsv;
  const root = document.documentElement.style;
  root.setProperty("--live", "#" + state.brush);
  $("shade").style.setProperty("--pure", "#" + hsvToHex(h, 1, 1));
  $("shade-handle").style.left = s * 100 + "%";
  $("shade-handle").style.top = (1 - v) * 100 + "%";
  $("hue-handle").style.left = h * 100 + "%";
  $("hue").setAttribute("aria-valuenow", Math.round(h * 360));
  $("shade").setAttribute("aria-valuetext", `saturation ${Math.round(s * 100)}%, brightness ${Math.round(v * 100)}%`);
  $("hex").value = state.brush;
  $("hex").parentElement.classList.remove("invalid");
  state.hexDirty = false;
}

function drawCount() {
  const n = state.selected.size;
  $("count").textContent = n === 0 ? "No keys selected" : n === 1 ? "1 key selected" : `${n} keys selected`;
}

function say(message, tone = "") {
  $("status").textContent = message;
  $("status").dataset.tone = tone;
}

function sayApplied() {
  const key = (text) => Object.assign(document.createElement("kbd"), { textContent: text });
  $("status").replaceChildren("Sent. Now press ", key("Fn"), " + ", key("]"), " once to show it.");
  $("status").dataset.tone = "good";
}

function markDirty(dirty) {
  state.dirty = dirty;
  $("pending").hidden = !dirty;
}

/* ---- selection and colour ---- */
function select(ids) {
  const next = new Set(ids);
  const changed = state.keys.filter((k) => state.selected.has(k.id) !== next.has(k.id));
  state.selected = next;
  changed.forEach((k) => drawKey(k.id));
  drawCount();
}

function paint(ids, hex) {
  let changed = false;
  for (const id of ids) {
    if (state.colors[id] !== hex) {
      state.colors[id] = hex;
      drawKey(id);
      changed = true;
    }
  }
  if (changed) markDirty(true);
}

function colourSelection() {
  if (!state.selected.size) {
    say("No keys selected. Click a key or choose a group first.");
    return;
  }
  paint(state.selected, state.brush);
}

/* In static mode a new color paints the selected keys. In breathing mode it is
   the effect color, and the static design is left alone. */
function useBrush() {
  if (state.mode === "static") {
    colourSelection();
  } else if (state.mode === "breathing") {
    state.keys.forEach((k) => drawKey(k.id));
    markDirty(true);
  }
}

function setBrush(hex, apply = true) {
  state.hsv = hexToHsv(hex);
  state.brush = hex;
  drawBrush();
  if (apply) useBrush();
}

function setMode(mode) {
  if (mode === state.mode) return;
  commitHex();
  state.mode = mode;
  document.body.dataset.mode = mode;
  for (const button of $("modes").children) {
    button.setAttribute("aria-pressed", button.dataset.mode === mode);
  }
  $("effect-note").hidden = mode === "static";
  $("effect-note").textContent = EFFECT_NOTES[mode] || "";
  $("keys").inert = mode !== "static";
  document.querySelector(".fills").inert = mode !== "static";
  for (const part of document.querySelectorAll(".picker, .values")) part.inert = mode === "rainbow";
  state.keys.forEach((k) => drawKey(k.id));
  setBusy(state.busy);
  markDirty(true);
  say(mode === "static" ? "Select keys, then pick a color." : "Apply sends this effect to the keyboard.");
}

function setHsv(h, s, v) {
  state.hsv = [h, s, v];
  state.brush = hsvToHex(h, s, v);
  drawBrush();
  useBrush();
}

/* Enter always applies the typed colour; leaving the box applies it only if it
   was edited. Call before changing the selection, so typed text goes to the keys
   that were selected while typing. */
function commitHex(force = false) {
  if (!force && !state.hexDirty) return;
  const text = $("hex").value.trim().replace(/^#/, "").toLowerCase();
  if (/^[0-9a-f]{6}$/.test(text)) {
    setBrush(text);
  } else {
    drawBrush();
    $("hex").parentElement.classList.add("invalid");
    say("Type a color as six characters, for example ff8000.", "bad");
  }
}

function rainbow() {
  select([]);          // so the next colour pick cannot overwrite it by accident
  for (const key of state.keys) {
    paint([key.id], hsvToHex(((key.x + key.width / 2) / 15) * 0.85, 1, 1));
  }
}

/* ---- keyboard view ---- */
function buildKeyboard(layout) {
  const area = document.createElement("div");
  area.className = "keyarea";
  for (const info of layout.keys) {
    const el = document.createElement("button");
    el.type = "button";
    el.className = "key" + (info.label.length === 1 ? " single" : "");
    el.dataset.id = info.id;
    el.style.left = (info.x / 15) * 100 + "%";
    el.style.top = info.row * 20 + "%";
    el.style.width = (info.width / 15) * 100 + "%";
    const cap = Object.assign(document.createElement("span"), { className: "cap", textContent: info.label });
    el.append(cap);
    area.append(el);
    state.keys[info.id] = { ...info, el };
    state.colors[info.id] = state.brush;
  }
  $("keys").replaceChildren(area);
  for (const name of Object.keys(layout.groups)) {
    const button = Object.assign(document.createElement("button"), { type: "button", textContent: name });
    button.addEventListener("click", () => { commitHex(); select(layout.groups[name]); });
    $("groups").append(button);
  }
  state.keys.forEach((k) => drawKey(k.id));
  // All keys start selected, so the first colour picked changes the whole board.
  select(state.keys.map((k) => k.id));
}

let dragMode = null;    // "add" or "remove" while dragging across keys
const keyIdAt = (target) => {
  const el = target && target.closest(".key");
  return el ? Number(el.dataset.id) : null;
};

function pressKey(id, toggle) {
  commitHex();
  if (toggle) {
    const next = new Set(state.selected);
    const adding = !next.delete(id);
    if (adding) next.add(id);
    select(next);
    return adding ? "add" : "remove";
  }
  select([id]);
  return "add";
}

function wireKeyboard() {
  const keys = $("keys");
  keys.addEventListener("pointerdown", (event) => {
    const id = keyIdAt(event.target);
    if (id === null || event.button !== 0) return;
    event.preventDefault();
    $("hex").blur();
    dragMode = pressKey(id, event.ctrlKey || event.metaKey);
  });
  window.addEventListener("pointermove", (event) => {
    if (!dragMode) return;
    if (!(event.buttons & 1)) { dragMode = null; return; }
    const id = keyIdAt(document.elementFromPoint(event.clientX, event.clientY));
    if (id === null) return;
    const next = new Set(state.selected);
    if (dragMode === "add") next.add(id); else next.delete(id);
    select(next);
  });
  window.addEventListener("pointerup", () => { dragMode = null; });
  // Space or Enter on a focused key (these clicks have no pointer: detail is 0).
  keys.addEventListener("click", (event) => {
    const id = keyIdAt(event.target);
    if (id !== null && event.detail === 0) pressKey(id, event.ctrlKey || event.metaKey);
  });
  keys.addEventListener("contextmenu", (event) => {
    const id = keyIdAt(event.target);
    if (id !== null) {
      commitHex();
      setBrush(state.colors[id], false);    // copy the colour without painting
      say("Color copied from " + state.keys[id].label + ".");
    }
  });
}

/* ---- colour picker ---- */
function wireSlider(element, move, nudge) {
  const at = (event) => {
    const box = element.getBoundingClientRect();
    move(clamp((event.clientX - box.left) / box.width), clamp((event.clientY - box.top) / box.height));
  };
  element.addEventListener("pointerdown", (event) => {
    if (event.button !== 0) return;
    element.setPointerCapture(event.pointerId);
    element.focus();
    at(event);
  });
  element.addEventListener("pointermove", (event) => {
    if (element.hasPointerCapture(event.pointerId)) at(event);
  });
  element.addEventListener("keydown", (event) => {
    const step = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, 1], ArrowDown: [0, -1] }[event.key];
    if (step) { event.preventDefault(); nudge(step[0] * 0.02, step[1] * 0.02); }
  });
}

function wirePicker() {
  // Picking from white or off should still give a visible colour.
  const hueTo = (h) => {
    const [, s, v] = state.hsv;
    setHsv(Math.min(h, 0.999), s > 0.05 ? s : 1, v > 0 ? v : 1);
  };
  wireSlider($("hue"), (x) => hueTo(x), (dx, dy) => hueTo(clamp(state.hsv[0] + dx + dy)));
  wireSlider($("shade"),
    (x, y) => setHsv(state.hsv[0], x, 1 - y),
    (dx, dy) => setHsv(state.hsv[0], clamp(state.hsv[1] + dx), clamp(state.hsv[2] + dy)));

  for (const hex of SWATCHES) {
    const swatch = Object.assign(document.createElement("button"), { type: "button", className: "swatch", title: "#" + hex });
    swatch.dataset.color = hex;
    swatch.setAttribute("aria-label", "Color #" + hex);
    swatch.style.backgroundColor = "#" + hex;
    swatch.addEventListener("click", () => setBrush(hex));
    $("swatches").append(swatch);
  }

  $("hex").addEventListener("input", () => { state.hexDirty = true; });
  $("hex").addEventListener("keydown", (event) => { if (event.key === "Enter") commitHex(true); });
  $("hex").addEventListener("blur", () => commitHex());
}

/* ---- key guide (reference only) ---- */
function buildGuide(guide) {
  const make = (tag, className, text) =>
    Object.assign(document.createElement(tag), { className, textContent: text || "" });
  $("guide-note").textContent = guide.note;
  for (const section of guide.sections) {
    const block = make("section", "guide-section");
    block.append(make("h3", "", section.title));
    for (const row of section.rows) {
      const line = make("div", "guide-row");
      line.dataset.source = row.source;
      const keys = make("span", "guide-keys");
      row.keys.forEach((name, i) => {
        if (i) keys.append("+");
        keys.append(make("kbd", "", name));
      });
      line.append(keys, make("span", "", row.action), make("span", "guide-source", guide.sources[row.source]));
      line.dataset.text = `${section.title} ${row.keys.join("+")} ${row.action}`.toLowerCase();
      block.append(line);
    }
    $("guide-sections").append(block);
  }
}

function filterGuide() {
  const words = $("guide-search").value.toLowerCase().split(/\s+/).filter(Boolean);
  let any = false;
  for (const block of $("guide-sections").children) {
    let shownRows = 0;
    for (const line of block.querySelectorAll(".guide-row")) {
      line.hidden = !words.every((w) => line.dataset.text.includes(w));
      if (!line.hidden) shownRows++;
    }
    block.hidden = !shownRows;
    any = any || shownRows > 0;
  }
  $("guide-empty").hidden = any;
}

function wireGuide() {
  $("guide-open").addEventListener("click", () => { commitHex(); $("guide").showModal(); });
  $("guide-close").addEventListener("click", () => $("guide").close());
  $("guide-search").addEventListener("input", filterGuide);
}

/* ---- keyboard device and files ---- */
const design = () => ({ ...state.colors });

/* Everything that would reach the keyboard, for spotting unapplied changes. */
const shown = () => JSON.stringify([state.mode,
  state.mode === "static" ? design() : state.mode === "breathing" ? state.brush : null]);

function setBusy(busy) {
  state.busy = busy;
  for (const id of ["apply", "device"]) $(id).disabled = busy;
  // Design files hold static colors only.
  for (const id of ["open", "save"]) $(id).disabled = busy || state.mode !== "static";
}

function showDevice(result) {
  const good = result.ok && result.supported;
  $("device").dataset.state = good ? "good" : "bad";
  $("device-text").textContent = good
    ? `Dierya DK61 connected, firmware ${result.version}`
    : result.ok ? "This keyboard model isn't supported" : "Keyboard not found";
}

/* Run one request to Python with the buttons disabled. */
async function request(task) {
  if (state.busy || !state.api) return;
  setBusy(true);
  try {
    await task(state.api);
  } catch (error) {
    say(`Something went wrong: ${error.message || error}`, "bad");
  } finally {
    setBusy(false);
    $("apply").textContent = "Apply to keyboard";
  }
}

const checkDevice = () => request(async (api) => {
  const result = await api.check();
  showDevice(result);
  if (!result.ok) say(`Connect the keyboard with its USB cable. (${result.message})`, "bad");
  else if (!$("status").textContent || $("status").dataset.tone === "bad") say("Select keys, then pick a color.");
});

const applyDesign = () => {
  commitHex();
  return request(async (api) => {
    $("apply").textContent = "Applying…";
    say("Sending to the keyboard.");
    const sent = shown();
    const result = state.mode === "static"
      ? await api.apply(design())
      : await api.apply_effect(state.mode, state.brush);
    if (result.ok) {
      // The window may have changed while the send was running.
      markDirty(shown() !== sent);
      sayApplied();
    } else {
      say(`Not applied: ${result.message}`, "bad");
    }
  });
};

const saveDesign = () => {
  commitHex();
  return request(async (api) => {
    const result = await api.save_design(design());
    if (result.ok) say("Design saved.", "good");
    else if (!result.cancelled) say(`Couldn't save the design: ${result.message}`, "bad");
  });
};

const openDesign = () => request(async (api) => {
  const result = await api.open_design();
  if (result.ok) {
    select([]);
    for (const [id, hex] of Object.entries(result.colors)) paint([Number(id)], hex);
    say("Design opened. Apply sends it to the keyboard.", "good");
  } else if (!result.cancelled) {
    say(`Couldn't open that file: ${result.message}`, "bad");
  }
});

/* ---- start ---- */
function wireGlobal() {
  $("apply").addEventListener("click", applyDesign);
  for (const button of $("modes").children) {
    button.addEventListener("click", () => setMode(button.dataset.mode));
  }
  $("device").addEventListener("click", checkDevice);
  $("save").addEventListener("click", saveDesign);
  $("open").addEventListener("click", openDesign);
  $("rainbow").addEventListener("click", () => { commitHex(); rainbow(); });
  $("off").addEventListener("click", () => {
    commitHex();
    if (state.selected.size) paint(state.selected, OFF);
    else say("No keys selected. Click a key or choose a group first.");
  });
  document.querySelector('[data-select="all"]').addEventListener("click", () => { commitHex(); select(state.keys.map((k) => k.id)); });
  document.querySelector('[data-select="none"]').addEventListener("click", () => { commitHex(); select([]); });

  window.addEventListener("keydown", (event) => {
    if ($("guide").open || event.target === $("hex") || state.mode !== "static") return;
    if (event.key === "Escape") select([]);
    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "a") {
      event.preventDefault();
      select(state.keys.map((k) => k.id));
    }
  });
  window.addEventListener("contextmenu", (event) => event.preventDefault());
  // A file dropped on the window must never replace this page.
  for (const type of ["dragover", "drop", "dragstart"]) {
    window.addEventListener(type, (event) => event.preventDefault());
  }
}

async function start() {
  state.api = window.pywebview.api;
  const layout = await state.api.get_layout();
  buildKeyboard(layout);
  buildGuide(layout.guide);
  wireGuide();
  wireKeyboard();
  wirePicker();
  wireGlobal();
  drawBrush();
  markDirty(true);    // the keyboard cannot be read, so nothing shown is known to be on it
  setBusy(false);
  document.body.dataset.ready = "true";
  await checkDevice();
}

setBusy(true);
if (window.pywebview && window.pywebview.api && window.pywebview.api.get_layout) start();
else window.addEventListener("pywebviewready", start, { once: true });

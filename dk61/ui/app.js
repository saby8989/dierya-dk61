/* The window's behaviour. All keyboard access goes through window.pywebview.api
   (see bridge.py). There is deliberately no stand-in for it: if it is missing,
   the page stays disabled and can never report a send that did not happen. */
"use strict";

const SWATCHES = [
  "ff0000", "ff8000", "ffff00", "00ff00", "00ffa0", "00ffff",
  "0080ff", "0000ff", "8000ff", "ff00ff", "ff4080", "ffffff",
];
const OFF = "000000";
/* How long one of the keyboard's animation ticks is drawn on screen. The real
   length isn't known, so preview speeds are approximate. */
const TICK_MS = 30;
const stillPreview = window.matchMedia("(prefers-reduced-motion: reduce)");
const $ = (id) => document.getElementById(id);

const state = {
  api: null,
  mode: "static",      // "static" or an effect id
  effects: {},         // id -> {title, about, settings, defaults}
  fx: {},              // id -> the settings chosen for that effect
  slot: 1,             // which color the picker is editing: 1 or 2
  first: "0000ff",
  second: "ff00ff",
  preview: null,       // from preview_effect, for the current effect
  keys: [],            // {id, label, x, row, width, el}
  colors: {},          // id -> "rrggbb"
  selected: new Set(),
  hsv: [240 / 360, 1, 1],
  brush: "0000ff",
  hexDirty: false,
  busy: false,
  dirty: false,        // design differs from what was last applied
  view: "lighting",    // or "keys"
  layer: 1,            // layer being edited in the keys view
  remaps: { 1: {}, 2: {}, 3: {} },            // layer -> key id -> {action, mods}
  sentKeys: { 1: null, 2: null, 3: null },    // what was last sent, as JSON
  keyPick: null,       // id of the key being changed
  fn: null,
  actions: {},         // action id -> {label, combines}
};
const MODS = [["ctrl", "Ctrl"], ["shift", "Shift"], ["alt", "Alt"], ["win", "Win"]];
/* Shorter names for the keycaps, where the full one doesn't fit a small key.
   The list and tooltips show the full names. */
const SHORT_MODS = { ctrl: "Ctl", shift: "Sh", alt: "Alt", win: "Win" };
const SHORT = {
  "key.caps": "Caps", "key.backspace": "Bksp", "key.up": "Up", "key.down": "Down",
  "key.left": "Left", "key.right": "Right", "key.pageup": "PgUp", "key.pagedown": "PgDn",
  "key.insert": "Ins", "key.delete": "Del", "key.printscreen": "PrtSc",
  "key.scrolllock": "ScrLk", "mod.lctrl": "L Ctl", "mod.lshift": "L Sh",
  "mod.lalt": "L Alt", "mod.lwin": "L Win", "mod.rctrl": "R Ctl", "mod.rshift": "R Sh",
  "mod.ralt": "R Alt", "mod.rwin": "R Win", "media.play": "Play", "media.previous": "Prev",
  "media.next": "Next", "media.volumeup": "Vol +", "media.volumedown": "Vol -",
  "media.player": "Media", "media.calculator": "Calc", "media.computer": "My PC",
  "media.email": "Email", "media.browserback": "Web back",
  "media.browserforward": "Web fwd", "media.browserrefresh": "Reload",
  "media.browserhome": "Web home", "mouse.left": "L click", "mouse.right": "R click",
  "mouse.middle": "M click", "mouse.back": "M back", "mouse.forward": "M fwd",
  none: "Off",
};
/* The keys that switch to each layer, going by the keycaps and GK6X's model
   file. Not yet confirmed on the keyboard. */
const LAYER_KEYS = { 1: "Fn+W", 2: "Fn+E", 3: "Fn+R" };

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
  if (state.view === "keys") { drawRemapKey(key); return; }
  if (key.el.classList.contains("changed")) {
    key.el.classList.remove("changed");
    key.el.firstChild.textContent = key.label;
  }
  key.el.removeAttribute("title");
  const still = state.mode === "static";
  const hex = still ? state.colors[id] : previewColor(id, previewTime());
  lightKey(key, hex);
  key.el.setAttribute("aria-pressed", still && state.selected.has(id));
  key.el.setAttribute("aria-label", still
    ? `${key.label} key, ${hex === OFF ? "off" : "#" + hex}` : `${key.label} key`);
}

function lightKey(key, hex) {
  key.el.classList.toggle("unlit", hex === OFF);
  key.el.style.setProperty("--c", "#" + hex);
  key.el.style.setProperty("--legend", hex === OFF ? "#74777f" : legendColor(hex));
  key.lit = hex;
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
  drawPending();
}

/* The keyboard can't be read, so an untouched layer isn't reported as pending. */
const layerJson = (n) => JSON.stringify(state.remaps[n]);
function drawPending() {
  $("pending").hidden = state.view === "lighting"
    ? !state.dirty
    : layerJson(state.layer) === (state.sentKeys[state.layer] ?? "{}");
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

/* In static mode a new color paints the selected keys. In an effect mode it is
   the effect's color, and the static design is left alone. */
function useBrush() {
  if (state.mode !== "static") effectChanged();
  else if (state.slot === 1) colourSelection();    // color 2 never paints by itself
}

function rememberBrush() {
  if (state.slot === 1) state.first = state.brush;
  else state.second = state.brush;
}

function setBrush(hex, apply = true) {
  state.hsv = hexToHsv(hex);
  state.brush = hex;
  rememberBrush();
  drawBrush();
  if (apply) useBrush();
}

/* Which parts of the color tools the current mode uses. */
function usesColor() {
  if (state.mode === "static") return true;
  const meta = state.effects[state.mode];
  if (meta.settings.includes("color")) return true;
  return meta.settings.includes("paint") && state.fx[state.mode].paint !== "design";
}

function usesSecond() {
  if (state.mode === "static") return true;
  return state.effects[state.mode].settings.includes("paint")
    && state.fx[state.mode].paint === "gradient";
}

function setSlot(slot) {
  state.slot = slot;
  for (const button of $("slots").children) {
    button.setAttribute("aria-pressed", Number(button.dataset.slot) === slot);
  }
  setBrush(slot === 1 ? state.first : state.second, false);
}

function drawColorTools() {
  $("slots").hidden = !usesSecond();
  if (!usesSecond() && state.slot !== 1) setSlot(1);
  document.querySelector(".studio").dataset.color = usesColor() ? "yes" : "no";
  for (const part of document.querySelectorAll(".picker, .values")) part.inert = !usesColor();
}

/* The direction menu names where the motion goes, so Reverse renames it. */
const DIRECTIONS = {
  horizontal: ["Left to right", "Right to left"],
  vertical: ["Top to bottom", "Bottom to top"],
  radial: ["Center outward", "Edges inward"],
};
function nameDirections(reverse) {
  for (const option of $("fx-direction").options) {
    option.textContent = DIRECTIONS[option.value][reverse ? 1 : 0];
  }
}

function drawSettings() {
  const effect = state.mode !== "static";
  document.querySelector(".fills").hidden = effect;
  $("fx").hidden = !effect;
  if (!effect) return;
  const used = state.effects[state.mode].settings;
  const chosen = state.fx[state.mode];
  nameDirections(Boolean(chosen.reverse));
  for (const part of $("fx").querySelectorAll("[data-setting]")) {
    const name = part.dataset.setting;
    part.hidden = !used.includes(name);
    if (part.hidden) continue;
    if (name === "reverse") $("fx-reverse").checked = chosen.reverse;
    else $("fx-" + name).value = chosen[name];
  }
}

function drawNote(problem = "") {
  const effect = state.mode !== "static";
  $("effect-note").hidden = !effect;
  if (!effect) return;
  $("effect-note").textContent = problem
    || `${state.effects[state.mode].about} The preview's speed is approximate.`;
  $("effect-note").dataset.tone = problem ? "bad" : "";
}

/* The settings that describe the current effect, as effects.py expects them. */
function effectSpec() {
  const chosen = state.fx[state.mode];
  const spec = { name: state.mode };
  const colorsFor = { one: ["color"], gradient: ["color", "color2"], design: ["design"] };
  const add = (name) => {
    if (name === "color") spec.color = state.first;
    else if (name === "color2") spec.color2 = state.second;
    else if (name === "design") spec.design = design();
    else spec[name] = chosen[name];
  };
  for (const name of state.effects[state.mode].settings) {
    add(name);
    if (name === "paint") colorsFor[chosen.paint].forEach(add);
  }
  return spec;
}

/* ---- effect preview ---- */
let previewRequest = 0;
let previewStart = 0;
let previewTimer = null;

async function refreshPreview() {
  const request = ++previewRequest;
  if (state.mode === "static" || !state.api) return;
  const result = await state.api.preview_effect(effectSpec());
  if (request !== previewRequest || state.mode === "static") return;    // out of date
  state.preview = result.ok ? result : null;
  drawNote(result.ok ? "" : `Can't show this effect: ${result.message}`);
  if (state.view === "lighting") state.keys.forEach((k) => drawKey(k.id));
}

/* Where in the animation to draw. With reduced motion it is one still moment. */
function previewTime() {
  const preview = state.preview;
  if (!stillPreview.matches) return performance.now() - previewStart;
  if (!preview) return 0;
  if (preview.kind === "breathe") return breathPeriod(preview) / 2;
  if (preview.kind !== "frames") return 0;
  return preview.frames.reduce((sum, frame) => sum + frame.ticks, 0) * TICK_MS / 3;
}

const breathPeriod = (preview) => 20000 / Math.max(preview.step, 1);

function previewColor(id, time) {
  const preview = state.preview;
  const hex = preview && preview.colors[id];
  if (!hex) return OFF;
  if (preview.kind === "cycle") {
    const [h, s, v] = hexToHsv(hex);
    return hsvToHex((h + (time / TICK_MS) * preview.step / 360) % 1, s, v);
  }
  if (preview.kind === "breathe") {
    const level = 0.575 - 0.425 * Math.cos(2 * Math.PI * time / breathPeriod(preview));
    return toHex(toRgb(hex).map((c) => Math.round(c * level)));
  }
  let tick = (time / TICK_MS) % preview.frames.reduce((sum, frame) => sum + frame.ticks, 0);
  for (const frame of preview.frames) {
    if (tick < frame.ticks) return frame.keys.includes(id) ? hex : OFF;
    tick -= frame.ticks;
  }
  return OFF;
}

/* The timer runs only while an effect is on screen. */
function animate() {
  clearInterval(previewTimer);
  previewTimer = null;
  if (state.mode === "static" || state.view !== "lighting" || stillPreview.matches) return;
  previewTimer = setInterval(() => {
    const time = previewTime();
    for (const key of state.keys) {
      const hex = previewColor(key.id, time);
      if (hex !== key.lit) lightKey(key, hex);
    }
  }, 40);
}

function effectChanged() {
  markDirty(true);
  refreshPreview();
}

const fileKind = () => (state.view === "keys" ? "keys"
  : state.mode === "static" ? "design" : "effect");
function labelFiles() {
  $("open").textContent = `Open ${fileKind()}`;
  $("save").textContent = `Save ${fileKind()}`;
}

function setMode(mode) {
  if (mode === state.mode) return;
  commitHex();
  state.mode = mode;
  state.preview = null;
  previewStart = performance.now();
  document.body.dataset.mode = mode;
  for (const button of $("modes").children) {
    button.setAttribute("aria-pressed", button.dataset.mode === mode);
  }
  $("keys").inert = mode !== "static";
  drawSettings();
  drawColorTools();
  drawNote();
  labelFiles();
  state.keys.forEach((k) => drawKey(k.id));
  markDirty(true);
  say(mode === "static" ? "Select keys, then pick a color." : "Apply sends this effect to the keyboard.");
  refreshPreview();
  animate();
}

function buildEffects(effects) {
  for (const meta of effects) {
    state.effects[meta.id] = meta;
    state.fx[meta.id] = { ...meta.defaults };
    const button = Object.assign(document.createElement("button"), {
      type: "button", textContent: meta.title });
    button.dataset.mode = meta.id;
    button.setAttribute("aria-pressed", "false");
    $("modes").append(button);
  }
  for (const part of $("fx").querySelectorAll("input, select")) {
    part.addEventListener("input", () => {
      const name = part.id.slice(3);    // "fx-speed" -> "speed"
      state.fx[state.mode][name] = part.type === "checkbox" ? part.checked
        : part.type === "range" ? Number(part.value) : part.value;
      if (name === "paint") drawColorTools();
      if (name === "reverse") nameDirections(part.checked);
      effectChanged();
    });
  }
  for (const button of $("slots").children) {
    button.addEventListener("click", () => { commitHex(); setSlot(Number(button.dataset.slot)); });
  }
  stillPreview.addEventListener("change", () => { animate(); refreshPreview(); });
}

function setHsv(h, s, v) {
  state.hsv = [h, s, v];
  state.brush = hsvToHex(h, s, v);
  rememberBrush();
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

/* ---- key remapping ---- */
function describe(change) {
  const held = MODS.filter(([id]) => change.mods.includes(id)).map(([, name]) => name);
  return [...held, state.actions[change.action].label].join("+");
}

/* The zero-width space lets a combination wrap after a "+", not inside a word. */
function capText(change) {
  const held = MODS.filter(([id]) => change.mods.includes(id)).map(([id]) => SHORT_MODS[id]);
  return [...held, SHORT[change.action] || state.actions[change.action].label].join("+​");
}

function drawRemapKey(key) {
  const change = state.remaps[state.layer][key.id];
  const cap = key.el.firstChild;
  key.el.classList.remove("unlit");
  key.el.classList.toggle("changed", Boolean(change));
  if (change) {
    cap.replaceChildren(
      Object.assign(document.createElement("small"), { textContent: key.label }),
      Object.assign(document.createElement("b"), { textContent: capText(change) }));
    key.el.title = `${key.label}: ${describe(change)}`;
  } else {
    cap.textContent = key.label;
    key.el.removeAttribute("title");
  }
  key.el.style.setProperty("--legend", "#eceae6");
  key.el.setAttribute("aria-pressed", state.keyPick === key.id);
  key.el.setAttribute("aria-label", `${key.label} key, ${change ? "does " + describe(change) : "built in"}`);
}

function drawEditor() {
  const id = state.keyPick;
  const locked = id === null || id === state.fn;
  const change = locked ? undefined : state.remaps[state.layer][id];
  $("remap-title").textContent = id === null ? "Pick a key"
    : id === state.fn ? "The Fn key can't be changed" : `Key: ${state.keys[id].label}`;
  $("action").disabled = locked;
  $("action").value = change ? change.action : "";
  $("mods").disabled = !change || !state.actions[change.action].combines;
  for (const box of $("mods").querySelectorAll("input")) {
    box.checked = Boolean(change) && change.mods.includes(box.value);
  }
}

function drawChanges() {
  const entries = Object.entries(state.remaps[state.layer]);
  $("changes-title").textContent = `Changes on Layer ${state.layer}`;
  $("no-changes").hidden = entries.length > 0;
  $("changes").replaceChildren(...entries.map(([id, change]) => {
    const row = document.createElement("li");
    const pick = Object.assign(document.createElement("button"), {
      type: "button", className: "change",
      textContent: `${state.keys[id].label} → ${describe(change)}` });
    pick.addEventListener("click", () => pickKey(Number(id)));
    const remove = Object.assign(document.createElement("button"), {
      type: "button", className: "button", textContent: "Remove" });
    remove.setAttribute("aria-label", `Remove the change to ${state.keys[id].label}`);
    remove.addEventListener("click", () => setChange(Number(id), null));
    row.append(pick, remove);
    return row;
  }));
}

function drawRemap() {
  $("layer-note").textContent = `These keys work while the keyboard is on Layer ${state.layer}. `
    + `${LAYER_KEYS[state.layer]} should switch to it and back (not yet confirmed).`;
  for (const button of $("layers").children) {
    button.setAttribute("aria-pressed", Number(button.dataset.layer) === state.layer);
  }
  state.keys.forEach((k) => drawKey(k.id));
  drawEditor();
  drawChanges();
  drawPending();
}

function pickKey(id) {
  state.keyPick = id;
  drawRemap();
}

function setChange(id, change) {
  disarmReset();
  if (change) state.remaps[state.layer][id] = change;
  else delete state.remaps[state.layer][id];
  drawRemap();
}

function editChange() {
  const id = state.keyPick;
  if (id === null || id === state.fn) return;
  const action = $("action").value;
  if (!action) { setChange(id, null); return; }
  const mods = state.actions[action].combines
    ? [...$("mods").querySelectorAll("input:checked")].map((box) => box.value) : [];
  setChange(id, { action, mods });
}

function setView(view) {
  if (view === state.view) return;
  commitHex();
  disarmReset();
  state.view = view;
  document.body.dataset.view = view;
  for (const button of $("views").children) {
    button.setAttribute("aria-pressed", button.dataset.view === view);
  }
  const keys = view === "keys";
  $("keys").inert = !keys && state.mode !== "static";
  labelFiles();
  if (keys) {
    drawRemap();
    say("Click a key, then choose what it does.");
  } else {
    state.keys.forEach((k) => drawKey(k.id));
    drawPending();
    say(state.mode === "static" ? "Select keys, then pick a color."
      : "Apply sends this effect to the keyboard.");
  }
  animate();
  setBusy(state.busy);
}

function setLayer(layer) {
  disarmReset();
  state.layer = layer;
  drawRemap();
}

/* Reset takes two clicks, because it erases the layer's keys on the keyboard. */
let resetTimer = null;
function disarmReset() {
  clearTimeout(resetTimer);
  $("reset").dataset.armed = "false";
  $("reset").textContent = "Reset layer";
}

/* The send leaves the keyboard on that layer, which can change its lights. */
const nowOn = (n) => `The keyboard is now on Layer ${n}, so its lights may look different. `
  + `${LAYER_KEYS[n]} should switch back (not yet confirmed).`;

/* Send one layer's changes. An empty set puts the built-in keys back. */
function sendLayer(layer, json, success, failure) {
  return request(async (api) => {
    say("Sending to the keyboard.");
    const result = await api.apply_keys(layer, JSON.parse(json));
    if (result.ok) {
      state.sentKeys[layer] = json;
      drawPending();
      say(success, "good");
    } else {
      say(`${failure}: ${result.message}`, "bad");
    }
  });
}

function pressReset() {
  const layer = state.layer;
  if ($("reset").dataset.armed !== "true") {
    $("reset").dataset.armed = "true";
    $("reset").textContent = `Click again to reset Layer ${layer}`;
    resetTimer = setTimeout(disarmReset, 5000);
    return;
  }
  disarmReset();
  sendLayer(layer, "{}",
    `Reset sent. ${nowOn(layer)}`, "Not reset");
}

function applyKeys() {
  disarmReset();
  const layer = state.layer;
  return sendLayer(layer, layerJson(layer),
    `Sent. ${nowOn(layer)}`, "Not applied");
}

const saveKeys = () => request(async (api) => {
  const result = await api.save_keys(state.remaps);
  if (result.ok) say("Keys saved (all three layers).", "good");
  else if (!result.cancelled) say(`Couldn't save the keys: ${result.message}`, "bad");
});

const openKeys = () => request(async (api) => {
  const result = await api.open_keys();
  if (result.ok) {
    for (const [layer, changes] of Object.entries(result.layers)) {
      for (const change of Object.values(changes)) {
        change.mods = MODS.map(([id]) => id).filter((id) => change.mods.includes(id));
      }
      state.remaps[layer] = changes;
    }
    drawRemap();
    say("Keys opened. Apply sends one layer at a time.", "good");
  } else if (!result.cancelled) {
    say(`Couldn't open that file: ${result.message}`, "bad");
  }
});

function buildRemap(layout) {
  state.fn = layout.fn;
  $("action").append(new Option("Built-in key (no change)", ""));
  for (const group of layout.actions) {
    const set = Object.assign(document.createElement("optgroup"), { label: group.title });
    for (const item of group.items) {
      state.actions[item.id] = { label: item.label, combines: group.combines };
      set.append(new Option(item.label, item.id));
    }
    $("action").append(set);
  }
  $("action").addEventListener("change", editChange);
  $("mods").addEventListener("change", editChange);
  for (const button of $("views").children) {
    button.addEventListener("click", () => setView(button.dataset.view));
  }
  for (const button of $("layers").children) {
    button.addEventListener("click", () => setLayer(Number(button.dataset.layer)));
  }
  $("reset").addEventListener("click", pressReset);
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
    if (state.view === "keys") { pickKey(id); return; }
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
    if (id === null || event.detail !== 0) return;
    if (state.view === "keys") pickKey(id);
    else pressKey(id, event.ctrlKey || event.metaKey);
  });
  keys.addEventListener("contextmenu", (event) => {
    const id = keyIdAt(event.target);
    if (id !== null && state.view === "lighting") {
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
const shown = () => JSON.stringify(state.mode === "static" ? ["static", design()] : effectSpec());

function setBusy(busy) {
  state.busy = busy;
  for (const id of ["apply", "device", "reset", "open", "save", "gradient"]) $(id).disabled = busy;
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
      : await api.apply_effect(effectSpec());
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

/* Effect files hold one effect's settings. */
const saveEffect = () => {
  commitHex();
  return request(async (api) => {
    const result = await api.save_effect(effectSpec());
    if (result.ok) say("Effect saved.", "good");
    else if (!result.cancelled) say(`Couldn't save the effect: ${result.message}`, "bad");
  });
};

const openEffect = () => request(async (api) => {
  const result = await api.open_effect();
  if (!result.ok) {
    if (!result.cancelled) say(`Couldn't open that file: ${result.message}`, "bad");
    return;
  }
  const spec = result.effect;
  for (const name of Object.keys(state.fx[spec.name])) {
    if (name in spec) state.fx[spec.name][name] = spec[name];
  }
  if (spec.color) state.first = spec.color.replace("#", "").toLowerCase();
  if (spec.color2) state.second = spec.color2.replace("#", "").toLowerCase();
  if (spec.design) {
    for (const [id, hex] of Object.entries(spec.design)) {
      state.colors[id] = hex.replace("#", "").toLowerCase();
    }
  }
  setSlot(1);
  if (state.mode !== spec.name) {
    setMode(spec.name);
  } else {
    drawSettings();
    drawColorTools();
    effectChanged();
  }
  say(spec.design ? "Effect opened. Its design replaced your Static design."
    : "Effect opened. Apply sends it to the keyboard.", "good");
});

function gradientFill() {
  commitHex();
  return request(async (api) => {
    const result = await api.gradient(state.first, state.second, $("gradient-direction").value);
    if (!result.ok) { say(`Couldn't make the gradient: ${result.message}`, "bad"); return; }
    const ids = state.selected.size ? [...state.selected] : state.keys.map((k) => k.id);
    select([]);          // so the next color pick cannot overwrite it by accident
    for (const id of ids) paint([id], result.colors[id]);
    say("Gradient painted. Apply sends it to the keyboard.", "good");
  });
}

/* ---- start ---- */
function wireGlobal() {
  const byView = (lighting, keys) => () => (state.view === "keys" ? keys() : lighting());
  $("apply").addEventListener("click", byView(applyDesign, applyKeys));
  $("gradient").addEventListener("click", gradientFill);
  for (const button of $("modes").children) {
    button.addEventListener("click", () => setMode(button.dataset.mode));
  }
  $("device").addEventListener("click", checkDevice);
  const files = { design: [openDesign, saveDesign], effect: [openEffect, saveEffect],
    keys: [openKeys, saveKeys] };
  $("open").addEventListener("click", () => files[fileKind()][0]());
  $("save").addEventListener("click", () => files[fileKind()][1]());
  $("rainbow").addEventListener("click", () => { commitHex(); rainbow(); });
  $("off").addEventListener("click", () => {
    commitHex();
    if (state.selected.size) paint(state.selected, OFF);
    else say("No keys selected. Click a key or choose a group first.");
  });
  document.querySelector('[data-select="all"]').addEventListener("click", () => { commitHex(); select(state.keys.map((k) => k.id)); });
  document.querySelector('[data-select="none"]').addEventListener("click", () => { commitHex(); select([]); });

  window.addEventListener("keydown", (event) => {
    if ($("guide").open || event.target === $("hex") || state.mode !== "static"
      || state.view !== "lighting") return;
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
  buildRemap(layout);
  buildEffects(layout.effects);    // before wireGlobal, which wires the mode buttons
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

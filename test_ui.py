"""Drives the real page in a real window, with a fake keyboard. Needs the project
environment:  .venv\\Scripts\\python -m unittest -v
Skipped when pywebview is not installed. A window appears briefly."""
import json
import threading
import time
import unittest

try:
    import webview
except ImportError:
    webview = None

from dk61 import guide
from dk61.bridge import Bridge

SCENARIO = r"""
(() => {
  const q = (s) => document.querySelector(s);
  const key = (id) => q(`.key[data-id="${id}"]`);
  const press = (id, ctrl = false) => key(id).dispatchEvent(new PointerEvent(
    "pointerdown", {bubbles: true, button: 0, buttons: 1, ctrlKey: ctrl}));
  const release = () => window.dispatchEvent(new PointerEvent("pointerup"));
  const swatch = (c) => q(`.swatch[data-color="${c}"]`).click();
  const group = (name) => [...document.querySelectorAll("#groups button")]
    .find((b) => b.textContent === name).click();
  const colours = () => new Set(Object.values(state.colors));
  const out = {};

  out.start = [state.selected.size, q("#count").textContent];
  out.styled = getComputedStyle(q(".key")).position;
  swatch("ff0000"); swatch("00ff00");
  out.instant = [...colours()];

  swatch("0000ff");
  group("WASD"); swatch("ffffff");
  out.wasd = Object.keys(state.colors).filter((i) => state.colors[i] === "ffffff").map(Number);

  press(0); release(); press(1, true); release();
  out.ctrlAdd = [...state.selected];
  press(0, true); release();
  out.ctrlRemove = [...state.selected];
  window.dispatchEvent(new KeyboardEvent("keydown", {key: "Escape"}));
  out.escape = state.selected.size;

  state.colors[5] = "123456";
  key(5).dispatchEvent(new MouseEvent("contextmenu", {bubbles: true, button: 2}));
  out.copied = [state.brush, state.colors[0]];

  press(2); release();
  q("#hex").value = "ff00ff";
  q("#hex").dispatchEvent(new Event("input"));
  press(3); release();                       // click away without pressing Enter
  out.hex = [state.colors[2], state.colors[3]];

  q("#rainbow").click();
  out.rainbow = [state.selected.size, colours().size > 10];
  const before = JSON.stringify(state.colors);
  swatch("00ff00");
  out.protected = JSON.stringify(state.colors) === before;

  const before2 = JSON.stringify(state.colors);
  q('[data-mode="breathing"]').click(); swatch("ff8000");
  out.breathing = [document.body.dataset.mode, state.brush,
    JSON.stringify(state.colors) === before2, q("#save").textContent, q("#keys").inert];
  q('[data-mode="rainbow"]').click();
  out.rainbowMode = [q(".values").inert, q("#effect-note").hidden];
  q('[data-mode="static"]').click();
  out.back = [JSON.stringify(state.colors) === before2, q("#save").textContent, q("#keys").inert];

  q("#guide-open").click();
  const rows = () => [...document.querySelectorAll(".guide-row")].filter((r) => !r.hidden && !r.parentElement.hidden);
  out.guide = [q("#guide").open, rows().length];
  q("#guide-search").value = "brightness"; q("#guide-search").dispatchEvent(new Event("input"));
  out.search = rows().length;
  q("#guide-search").value = "zzzz"; q("#guide-search").dispatchEvent(new Event("input"));
  out.nothing = [rows().length, q("#guide-empty").hidden];
  q("#guide-close").click();
  out.guideClosed = q("#guide").open;

  q('[data-select="all"]').click(); swatch("0000ff");
  group("WASD"); swatch("ffffff");
  q("#apply").click();
  return out;
})()
"""
# Visits every effect mode, waits for its preview, then tries the settings.
EFFECTS_SCENARIO = r"""
(async () => {
  const q = (s) => document.querySelector(s);
  const wait = (ms) => new Promise((done) => setTimeout(done, ms));
  const settled = async () => { for (let i = 0; i < 100 && !state.preview; i++) await wait(30); };
  const visible = () => [...document.querySelectorAll("#fx [data-setting]")]
    .filter((el) => !el.hidden).map((el) => el.dataset.setting);
  const set = (id, value) => {
    const el = q(id);
    if (el.type === "checkbox") el.checked = value; else el.value = value;
    el.dispatchEvent(new Event("input"));
  };
  const out = { modes: [], problems: [] };

  for (const id of Object.keys(state.effects)) {
    setMode("static"); setMode(id); await settled();
    const first = state.keys.map((k) => k.lit).join();
    await wait(450);
    out.modes.push([id, state.preview && state.preview.kind, visible(),
      first !== state.keys.map((k) => k.lit).join()]);
  }

  setMode("sweep"); await settled();
  state.dirty = false; drawPending();
  out.before = [q("#slots").hidden, q(".studio").dataset.color, q("#pending").hidden];
  set("#fx-speed", 9);
  out.slider = [effectSpec().speed, q("#pending").hidden];
  set("#fx-paint", "gradient");
  const painted = JSON.stringify(state.colors);
  q('[data-slot="2"]').click();
  q('.swatch[data-color="00ff00"]').click();
  out.gradient = [q("#slots").hidden, effectSpec().color2, effectSpec().color !== "00ff00",
    JSON.stringify(state.colors) === painted];
  set("#fx-paint", "design");
  out.design = [state.slot, q("#slots").hidden, q(".studio").dataset.color,
    Object.keys(effectSpec().design).length, "color" in effectSpec()];
  set("#fx-reverse", true); set("#fx-direction", "radial");
  out.motion = [effectSpec().reverse, effectSpec().direction,
    q("#fx-direction").selectedOptions[0].textContent];

  // Too many colors in the design: the screen has to say so.
  const keep = { ...state.colors };
  for (let i = 0; i < 61; i++) state.colors[i] = (i + 1).toString(16).padStart(2, "0") + "0000";
  setMode("static"); setMode("glow"); await wait(500);
  out.tooMany = [q("#effect-note").textContent, q("#effect-note").dataset.tone];
  state.colors = keep;

  setMode("static");
  out.staticTools = [q("#slots").hidden, q(".fills").hidden, q("#fx").hidden];
  state.first = "ff0000"; state.second = "0000ff"; select([]);
  return out;
})()
"""

KEYS_SCENARIO = r"""
(() => {
  const q = (s) => document.querySelector(s);
  const key = (id) => q(`.key[data-id="${id}"]`);
  const press = (id) => key(id).dispatchEvent(new PointerEvent(
    "pointerdown", {bubbles: true, button: 0, buttons: 1}));
  const shown = (s) => getComputedStyle(q(s)).display !== "none";
  const choose = (action) => { q("#action").value = action; q("#action").dispatchEvent(new Event("change", {bubbles: true})); };
  const tick = (mod) => q(`#mods input[value="${mod}"]`).click();
  const colors = JSON.stringify(state.colors);
  const out = {};

  q('[data-view="keys"]').click();
  out.view = [shown(".remap"), shown(".studio"), shown("#modes"), shown("#reset"),
    q("#open").textContent, q("#action").disabled, q("#pending").hidden];
  press(60);
  out.fn = [q("#action").disabled, q("#remap-title").textContent];

  q('[data-layer="2"]').click();
  press(29); choose("key.c"); tick("shift"); tick("ctrl");
  out.combo = [state.remaps[2][29], key(29).querySelector("b").textContent,
    q("#pending").hidden, q("#changes").children.length];
  press(13); choose("media.play");
  out.media = [q("#mods").disabled, state.remaps[2][13].mods.length];
  press(16); choose("key.a"); choose("");
  out.cleared = [16 in state.remaps[2], key(16).textContent];

  q('[data-layer="1"]').click();
  out.otherLayer = [q("#changes").children.length, document.querySelectorAll(".key.changed").length];
  q('[data-view="lighting"]').click();
  out.lighting = [shown(".remap"), shown("#reset"), shown(".studio"), key(29).textContent,
    document.querySelectorAll(".key.changed").length, JSON.stringify(state.colors) === colors];
  q('[data-view="keys"]').click();
  q('[data-layer="2"]').click();
  return out;
})()
"""


@unittest.skipIf(webview is None, "pywebview is not installed")
class PageTests(unittest.TestCase):
    def test_page_behaviour_end_to_end(self):
        from dk61 import app

        sent, sent_effects, remaps, report = [], [], [], {}

        def fake_apply(design):
            time.sleep(0.2)
            sent.append(design)

        bridge = Bridge(apply=fake_apply,
                        effect=sent_effects.append,
                        remap=lambda *a: remaps.append(a),
                        check=lambda: {"supported": True, "version": "1.14"})
        window = app.create_window(bridge)

        def wait_for(expression, seconds=15):
            end = time.time() + seconds
            while time.time() < end:
                if window.evaluate_js(expression):
                    return True
                time.sleep(0.1)
            raise AssertionError("timed out waiting for " + expression)

        def drive():
            try:
                wait_for("document.body.dataset.ready === 'true' && !state.busy")
                report["pending_at_start"] = window.evaluate_js(
                    "!document.getElementById('pending').hidden")
                report["hint"] = window.evaluate_js(
                    "document.getElementById('status').textContent")
                report["device"] = window.evaluate_js(
                    "document.getElementById('device-text').textContent")
                report["out"] = json.loads(window.evaluate_js(
                    "JSON.stringify(" + SCENARIO.strip() + ")"))
                wait_for("!state.busy")
                report["status"] = window.evaluate_js(
                    "document.getElementById('status').textContent")
                window.evaluate_js(
                    "setMode('breathing'); setBrush('0080ff'); applyDesign(); true")
                wait_for("!state.busy && document.getElementById('pending').hidden")
                window.evaluate_js("setMode('rainbow'); applyDesign(); true")
                wait_for("!state.busy && document.getElementById('pending').hidden")
                window.evaluate_js(
                    "window.__fx = null; " + EFFECTS_SCENARIO.strip()
                    + ".then((r) => window.__fx = JSON.stringify(r), "
                      "(e) => window.__fx = JSON.stringify({error: String(e.stack || e)})); true")
                wait_for("window.__fx !== null", seconds=30)
                report["fx"] = json.loads(window.evaluate_js("window.__fx"))
                window.evaluate_js("gradientFill(); true")
                wait_for("!state.busy && state.colors[13] === '0000ff'")
                report["gradient_fill"] = window.evaluate_js(
                    "[state.colors[0], state.colors[13]].join()")
                wait_for("setMode('static'); !state.busy")
                report["keys"] = json.loads(window.evaluate_js(
                    "JSON.stringify(" + KEYS_SCENARIO.strip() + ")"))
                window.evaluate_js("document.getElementById('apply').click(); true")
                wait_for("!state.busy && document.getElementById('pending').hidden")
                window.evaluate_js("document.getElementById('reset').click(); true")
                report["sends_after_one_click"] = len(remaps)
                window.evaluate_js("document.getElementById('reset').click(); true")
                wait_for("!state.busy && state.sentKeys[2] === '{}'")
                report["server"] = webview.http.global_server
            except BaseException as error:
                report["error"] = error
            finally:
                window.destroy()

        watchdog = threading.Timer(90, window.destroy)
        watchdog.start()
        webview.start(drive)
        watchdog.cancel()

        if "error" in report:
            raise report["error"]
        out = report["out"]
        self.assertEqual(report["device"], "Dierya DK61 connected, firmware 1.14")
        self.assertIsNone(report["server"], "no local web server should start")
        self.assertTrue(report["pending_at_start"])
        self.assertEqual(report["hint"], "Select keys, then pick a color.")
        self.assertEqual(out["start"], [61, "61 keys selected"])
        self.assertEqual(out["styled"], "absolute")
        self.assertEqual(out["instant"], ["00ff00"])
        self.assertEqual(out["wasd"], [16, 29, 30, 31])
        self.assertEqual(sorted(out["ctrlAdd"]), [0, 1])
        self.assertEqual(out["ctrlRemove"], [1])
        self.assertEqual(out["escape"], 0)
        self.assertEqual(out["copied"][0], "123456")
        self.assertNotEqual(out["copied"][1], "123456")
        self.assertEqual(out["hex"][0], "ff00ff")
        self.assertNotEqual(out["hex"][1], "ff00ff")
        self.assertEqual(out["rainbow"], [0, True])
        self.assertTrue(out["protected"])
        self.assertEqual(out["breathing"],
                         ["breathing", "ff8000", True, "Save effect", True])
        self.assertEqual(out["rainbowMode"], [True, False])
        self.assertEqual(out["back"], [True, "Save design", False])
        total = sum(len(s["rows"]) for s in guide.SECTIONS)
        self.assertEqual(out["guide"], [True, total])
        self.assertEqual(out["search"], 2)
        self.assertEqual(out["nothing"], [0, False])
        self.assertFalse(out["guideClosed"])
        self.assertEqual(sent_effects, [
            {"name": "breathing", "speed": 5, "color": "0080ff"},
            {"name": "rainbow", "speed": 10}])

        fx = report["fx"]
        self.assertNotIn("error", fx, fx.get("error"))
        motion = ["speed", "direction", "reverse"]
        self.assertEqual([(m[0], m[1], m[2]) for m in fx["modes"]], [
            ("breathing", "breathe", ["speed"]),
            ("rainbow", "cycle", ["speed"]),
            ("wave", "cycle", ["speed", "direction", "reverse", "size"]),
            ("shift", "cycle", ["speed"]),
            ("sweep", "frames", ["speed", "paint", "direction", "reverse", "width"]),
            ("scanner", "frames", ["speed", "paint", "direction", "reverse", "width"]),
            ("fill", "frames", ["speed", "paint", "direction", "reverse"]),
            ("twinkle", "frames", ["speed", "paint", "density"]),
            ("glow", "breathe", ["speed"])])
        for mode in fx["modes"]:
            self.assertTrue(mode[3], f"{mode[0]} preview should move")
        self.assertEqual(fx["before"], [True, "yes", True])
        self.assertEqual(fx["slider"], [9, False])
        self.assertEqual(fx["gradient"], [False, "00ff00", True, True])
        self.assertEqual(fx["design"], [1, True, "no", 61, False])
        self.assertEqual(fx["motion"], [True, "radial", "Edges inward"])
        self.assertIn("22 colors or fewer", fx["tooMany"][0])
        self.assertEqual(fx["tooMany"][1], "bad")
        self.assertEqual(fx["staticTools"], [False, False, True])
        self.assertEqual(report["gradient_fill"], "ff0000,0000ff")
        self.assertEqual(len(sent), 1)
        self.assertEqual({i for i, c in sent[0].items() if c == (255, 255, 255)},
                         {16, 29, 30, 31})
        self.assertEqual(sent[0][0], (0, 0, 255))
        self.assertIn("press Fn + ] once", report["status"])

        keys = report["keys"]
        self.assertEqual(keys["view"],
                         [True, False, False, True, "Open keys", True, True])
        self.assertEqual(keys["fn"], [True, "The Fn key can't be changed"])
        self.assertEqual(keys["combo"], [{"action": "key.c", "mods": ["ctrl", "shift"]},
                                         "Ctl+​Sh+​C", False, 1])
        self.assertEqual(keys["media"], [True, 0])
        self.assertEqual(keys["cleared"], [False, "W"])
        self.assertEqual(keys["otherLayer"], [0, 0])
        self.assertEqual(keys["lighting"], [False, False, True, "A", 0, True])
        self.assertEqual(report["sends_after_one_click"], 1, "reset needs two clicks")
        self.assertEqual(remaps, [
            (2, {29: ("key.c", ("ctrl", "shift")), 13: ("media.play", ())}),
            (2, {})])


if __name__ == "__main__":
    unittest.main()

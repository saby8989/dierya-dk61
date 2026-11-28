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
    JSON.stringify(state.colors) === before2, q("#save").disabled, q("#keys").inert];
  q('[data-mode="rainbow"]').click();
  out.rainbowMode = [q(".values").inert, q("#effect-note").hidden];
  q('[data-mode="static"]').click();
  out.back = [JSON.stringify(state.colors) === before2, q("#save").disabled, q("#keys").inert];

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


@unittest.skipIf(webview is None, "pywebview is not installed")
class PageTests(unittest.TestCase):
    def test_page_behaviour_end_to_end(self):
        from dk61 import app

        sent, effects, report = [], [], {}

        def fake_apply(design):
            time.sleep(0.2)
            sent.append(design)

        bridge = Bridge(apply=fake_apply,
                        effect=lambda *a: effects.append(a),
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
                report["server"] = webview.http.global_server
            except BaseException as error:
                report["error"] = error
            finally:
                window.destroy()

        watchdog = threading.Timer(60, window.destroy)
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
        self.assertEqual(out["breathing"], ["breathing", "ff8000", True, True, True])
        self.assertEqual(out["rainbowMode"], [True, False])
        self.assertEqual(out["back"], [True, False, False])
        total = sum(len(s["rows"]) for s in guide.SECTIONS)
        self.assertEqual(out["guide"], [True, total])
        self.assertEqual(out["search"], 2)
        self.assertEqual(out["nothing"], [0, False])
        self.assertFalse(out["guideClosed"])
        self.assertEqual(effects, [("breathing", (0, 128, 255)), ("rainbow", None)])
        self.assertEqual(len(sent), 1)
        self.assertEqual({i for i, c in sent[0].items() if c == (255, 255, 255)},
                         {16, 29, 30, 31})
        self.assertEqual(sent[0][0], (0, 0, 255))
        self.assertIn("press Fn + ] once", report["status"])


if __name__ == "__main__":
    unittest.main()

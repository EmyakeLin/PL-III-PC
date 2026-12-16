// Optional integration test. Run against the single-file artifact, not a mock of the app.
import { createRequire } from "node:module";
import { fileURLToPath, pathToFileURL } from "node:url";
import assert from "node:assert/strict";
const { chromium } = createRequire(import.meta.url)(process.env.PLAYWRIGHT_PATH || "playwright");
const file = pathToFileURL(
  process.argv[2] || fileURLToPath(new URL("../../PLScript-Studio-Prototype.html", import.meta.url)),
);
const browser = await chromium.launch({
  channel: process.env.BROWSER_CHANNEL || "msedge",
  headless: true,
});
const failures = [];
async function start(variant, width, height) {
  const p = await browser.newPage({ viewport: { width, height } });
  p.on("pageerror", (e) => failures.push(e.message));
  await p.goto(file.href + "?variant=" + variant);
  await p.waitForFunction(() => document.querySelector(".desk,.matrix"));
  await p.evaluate(() => document.fonts.ready);
  await p.waitForTimeout(300);
  return p;
}
const coords = (p, css) =>
  p.evaluate((css) => {
    const el = document.querySelector(css),
      r = el.getBoundingClientRect(),
      sc = el.closest(".desk,.matrix"),
      s = sc.getBoundingClientRect();
    const x = (Math.max(r.left, s.left) + Math.min(r.right, s.right)) / 2,
      y = (r.top + r.bottom) / 2;
    return { x, y, top: r.top, scroll: sc.scrollTop, hit: el.contains(document.elementFromPoint(x, y)) };
  }, css);
async function press(p, css) {
  const before = await coords(p, css);
  assert.ok(before.hit, css + " must be under the pointer before clicking, " + JSON.stringify(before));
  // Locator.click() auto-scrolls nodes into view and can mask viewport mistakes.
  await p.mouse.click(before.x, before.y);
  await p.waitForTimeout(90);
  const first = await coords(p, css);
  await p.waitForTimeout(270);
  const last = await coords(p, css);
  for (const at of [first, last]) {
    assert.ok(Math.abs(at.top - before.top) <= 1, css + " moved " + (at.top - before.top) + "px");
  }
  return Math.round(last.top);
}
try {
  for (const [width, height] of [
    [1260, 715],
    [1440, 900],
    [910, 640],
    [640, 730],
  ]) {
    const p = await start("C", width, height);
    await p.evaluate(() => {
      const sc = q(".desk");
      sc.scrollTop = actBtn("entry:0").getBoundingClientRect().top - sc.getBoundingClientRect().top - 35;
    });
    const readings = [];
    for (const act of [
      "quick:after_skill_use",
      "quick:on_skill_use",
      "entry:1",
      "entry:0",
      "die:0",
      "die:-1",
      "entry:1",
    ]) {
      const css = '[data-do="' + act + '"]';
      if (act === "die:0") {
        await p.evaluate(() => {
          const sc = q(".desk");
          sc.scrollTop +=
            actBtn("die:0").getBoundingClientRect().top - sc.getBoundingClientRect().top - 24;
        });
        await p.waitForTimeout(70);
      }
      readings.push([act, await press(p, css)]);
      const [key, val] = act.split(":");
      assert.equal(
        await p.evaluate(
          (k) => (k === "entry" ? String(sel.e) : k === "die" ? String(sel.d) : current().trigger),
          key,
        ),
        val,
      );
    }
    await p.evaluate(() => {
      q(".desk").scrollTop = 0;
    });
    await p.waitForTimeout(90);
    assert.equal(await p.evaluate(() => q("[data-reserve]")?.offsetHeight || 0), 0);
    console.log(width, height, JSON.stringify(readings));
    await p.close();
  }
  for (const mode of ["A", "B"]) {
    const p = await start(mode, 1280, 740);
    const prefix = mode === "B" ? '[data-project="2:3"] ' : "";
    const focus = prefix + '[data-block="0"] [data-do="focusDie:0"]';
    const pipes = prefix + '[data-do^="showPipes:"]';
    for (const css of [focus, pipes]) {
      await p.evaluate((css) => {
        const el = q(css),
          sc = el.closest(".desk,.matrix");
        sc.scrollTop += el.getBoundingClientRect().top - sc.getBoundingClientRect().top - 62;
      }, css);
      await p.waitForTimeout(90);
      const y = await press(p, css);
      if (css === pipes) assert.ok(await p.evaluate(() => !!q("#inlineArea")));
      else assert.ok(await p.evaluate(() => !!q("#batchDice,#dock:not([hidden])")));
      console.log(mode, css, y, await press(p, css));
    }
    await p.close();
  }
  assert.deepEqual(failures, []);
} finally {
  await browser.close();
}

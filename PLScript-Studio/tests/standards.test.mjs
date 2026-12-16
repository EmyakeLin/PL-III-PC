import assert from "node:assert/strict";
import { test } from "node:test";
import {
  Views,
  ProfilePolicy,
  checkScope,
  entryAddress,
  lookupEntry,
  parseAddress,
  readingPosition,
  reserveHeight,
  ScriptLimits,
} from "../src/standards.mjs";
import { createHistory } from "../src/model/history.mjs";
import { assemble } from "../build.mjs";

test("reading position is stable across content changes, toolbar wraps and missing controls", () => {
  const saved = { top: 120, clientY: 93 };
  assert.equal(readingPosition(saved, 0, 213), 120);
  assert.equal(readingPosition(saved, 45, 168), 120);
  assert.equal(readingPosition(saved, 0, null), 120);
  assert.equal(readingPosition(saved, 0, 262), 169);
  assert.equal(readingPosition(saved, 0, 32), 0);
  assert.equal(reserveHeight(120, -30), 150);
  assert.equal(reserveHeight(40, -30), 70);
  assert.equal(reserveHeight(0, -30), 0);
  assert.equal(reserveHeight(120, 339), 0);
});
test("profile write capability requires the active pack, open dialog and inert workspace", () => {
  const pack = {},
    scope = { pack };
  for (const p of [pack, {}])
    for (const open of [true, false])
      for (const inert of [true, false]) {
        const allowed = checkScope(scope, p, open, inert);
        assert.equal(allowed, p === pack && open && inert);
        for (const action of [
          "roleArt",
          "newActor",
          "createRank",
          "roleRank",
          "removeActor",
          "profileUndo",
        ]) {
          assert.equal(ProfilePolicy.command(action, "", allowed), allowed ? "profile" : "blocked");
        }
        for (const key of ["hp", "title", "rank", "name", "sprite"]) {
          for (const command of ["edit", "step"])
            assert.equal(ProfilePolicy.command(command, key, allowed), "blocked");
        }
        assert.equal(ProfilePolicy.command("step", "cost", allowed), "studio");
      }
  assert.equal(checkScope(null, pack, true, true), false);
  assert.deepEqual(
    Object.values(Views).map((x) => x.scope),
    ["skill", "selection", "entry"],
  );
});
test("faction, skill and dice use distinct addresses even at the same row number", () => {
  const pack = {
    team: { entries: ["faction"] },
    actors: [{ pages: [{ entries: ["skill"], dice: [{ entries: ["dice"] }] }] }],
  };
  for (const [addr, expected] of [
    [[-1, 0, -1, 0], "faction"],
    [[0, 0, -1, 0], "skill"],
    [[0, 0, 0, 0], "dice"],
  ]) {
    const key = entryAddress(...addr);
    assert.deepEqual(parseAddress(key), addr);
    assert.equal(lookupEntry(pack, key), expected);
  }
});
test("history cannot cross a role edit or merge across a selection change", () => {
  const history = createHistory({ depth: 5, mergeMs: 80 });
  history.remember(() => 0, false, "n", 1);
  history.remember(() => 1, false, "n", 9);
  history.breakGroup();
  history.remember(() => 2, false, "n", 15);
  history.remember(() => 3, true, "n", 16);
  assert.equal(
    history.move(true, false, () => 4),
    undefined,
  );
  assert.equal(
    history.move(true, true, () => 4),
    3,
  );
  assert.equal(
    history.move(true, false, () => 3),
    2,
  );
  assert.equal(
    history.move(true, false, () => 2),
    0,
  );
  assert.equal(
    history.move(false, false, () => 0),
    2,
  );
  assert.equal(
    history.move(false, false, () => 2),
    3,
  );
  assert.equal(history.canMove(false, false), false);
  history.remember(() => 3, false);
  assert.equal(history.canMove(false, true), false);
});
test("build is reproducible, has no unresolved placeholders and no remote scripts", () => {
  const file = assemble();
  assert.equal(file, assemble());
  assert.doesNotMatch(file, /@@[A-Z_]+@@|<script\b[^>]*\bsrc=/i);
  assert.ok(file.includes('maxlength="' + ScriptLimits.length + '"'));
  assert.ok(file.includes('id="scriptContent"'));
});

import { readFileSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { resolve, dirname, join } from "node:path";
import { Script } from "node:vm";
import { ScriptLimits } from "./src/standards.mjs";

const root = dirname(fileURLToPath(import.meta.url));
const read = (name) => readFileSync(join(root, name), "utf8").trimEnd();
const source = (name) => read("src/" + name);
const styles = [
  "styles/studio.css",
  "styles/documents.css",
  "styles/theme.css",
  "styles/controls.css",
  "styles/workbench.css",
  "styles/bulk.css",
  "styles/shared.css",
  "styles/author.css",
];
// One lexical scope, to allow offline use from file:// without JS module requests.
const scripts = [
  "ui/dom.js",
  "model/vocabulary.js",
  "model/pack.js",
  "io/cloud.js",
  "model/session.js",
  "ui/fields.js",
  "language/format.js",
  "language/trial.js",
  "language/effects.js",
  "language/highlight.js",
  "ui/navigation.js",
  "ui/dice.js",
  "ui/entries.js",
  "views/batch.js",
  "editor/compact.js",
  "ui/render.js",
  "views/manual.js",
  "ui/overlays.js",
  "editor/edits.js",
  "model/commands.js",
  "views/preview.js",
  "views/library.js",
  "views/shared.js",
  "io/uploads.js",
  "io/export.js",
  "io/drafts.js",
  "views/documents.js",
  "views/skill.js",
  "language/diagnostics.js",
  "views/tools.js",
  "ui/dice-edit.js",
  "editor/selection.js",
  "editor/source.js",
  "editor/completion.js",
  "views/pipeline.js",
  "editor/adapter.js",
  "editor/binding.js",
  "editor/pipeline.js",
  "actions/entries.js",
  "views/profile.js",
  "actions/scripts.js",
  "editor/native.js",
  "editor/helper.js",
  "actions/dispatch.js",
  "actions/events.js",
  "ui/viewport.js",
  "ui/tabs.js",
  "ui/scroll.js",
  "bootstrap.js",
];
export function vendor() {
  return (
    "<script>/* pinyin-pro 3.29.5\n" +
    read("vendor/pinyin-pro/LICENSE") +
    "*/\n" +
    read("vendor/pinyin-pro/index.js") +
    "\n</script>"
  );
}
export function assemble({ hosted = false, guide = [] } = {}) {
  const modules = ["standards.mjs", "model/history.mjs"].map((name) =>
    source(name).replace(/^export /gm, ""),
  );
  const data = ["language", "sample"].map((name, i) => {
    const json = source("data/" + name + ".json");
    JSON.parse(json);
    return "const " + (i ? "localPack" : "lib") + "=" + json.replaceAll("<", "\\u003c") + ";";
  });
  const eventLessons = JSON.parse(source("data/event-sources.json"));
  const app = ['"use strict"', "const eventLessons="+JSON.stringify(eventLessons).replaceAll("<","\\u003c"), 'const cloud = ' + (hosted ? 'createCloud()' : 'null'), ...modules, ...data, "const helperGuide="+JSON.stringify(guide).replaceAll("<","\\u003c"), ...scripts.map(source)].join("\n;\n");
  new Script(app, { filename: "studio.js" });
  if (/<\/script\b/i.test(app)) throw Error("Unexpected script terminator");
  // The document and the embedded editor are separate style trees.
  const shared = ["styles/scrollbars.css","styles/text-inputs.css"].map(source).join("\n");
  const original = source("styles/editor.css");
  const host = original.match(/:root\s*\{[^}]*\}/)[0].replace(":root", ":host");
  const parts = {
    STUDIO_CSS: styles
      .map(source)
      .join("\n")
      .replace("/* SCROLLBARS */", () => shared),
    VENDOR: vendor(),
    EDITOR_CSS: [original, host, source("styles/inline.css"), shared].join("\n"),
    EDITOR_BODY: source("layout/editor.html").replace("@@SCRIPT_LENGTH@@", String(ScriptLimits.length)),
    APP: app,
  };
  return (
    source("layout/shell.html").replace("connect-src 'none'", hosted ? "connect-src 'self'" : "connect-src 'none'").replace("img-src 'none'", "img-src data:").replace(/@@([A-Z_]+)@@/g, (_, name) => {
      if (!Object.hasOwn(parts, name)) throw Error("Unknown placeholder " + name);
      return parts[name];
    }) + "\n"
  );
}
if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const args = process.argv.slice(2);
  if (args.length && (args.length !== 2 || args[0] !== "--out"))
    throw Error("Usage: node build.mjs [--out filename.html]");
  const out = args.length ? resolve(args[1]) : resolve(root, "../PLScript-Studio-Prototype.html");
  writeFileSync(out, assemble(), "utf8");
  console.log(out);
}

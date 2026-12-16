"use strict";
const $ = (id) => document.getElementById(id),
  data = JSON.parse($("data").textContent);
const entries = data.entries,
  lessons = data.lessons,
  all = entries.concat(lessons);
const byId = new Map(all.map((t) => [t.id, t]));
const sectionOf = (t) => t.section || "course";
const sections = {
  topics: entries.filter((t) => t.section === "topics"),
  course: lessons.concat(entries.filter((t) => t.section === "course")),
  appendix: entries.filter((t) => t.section === "appendix"),
};
const sectionNames = { topics: "语法词典", course: "实作教程", appendix: "附录" };
const groups = [...new Set(entries.map((t) => t.category))];
const esc = (x) =>
  String(x ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
const norm = (x) =>
  String(x ?? "")
    .toLowerCase()
    .replace(/[\s，。？！、！“”]/g, "");
const search = $("search"),
  rail = $("index"),
  page = $("page"),
  body = $("content");
const small = matchMedia("(max-width:760px)");
const saved = new Set();
try {
  for (const id of JSON.parse(localStorage.getItem("pls.favorites") || "[]"))
    if (byId.has(id)) saved.add(id);
} catch {}
const positions = new Map(),
  expanded = new Set(),
  last = { topics: "get", course: lessons[0].id, appendix: "effect-mark" };
let mode = "topics",
  active,
  chosen = -1,
  timer;
const prepared = entries.map((t) => ({
  t,
  key: norm(t.keyword),
  primary: t.primary.map(norm),
  terms: [t.title, ...t.aliases].map(norm),
  text: norm([t.category, t.summary, ...t.facts.flat(), ...t.forms.flat()].join(" ")),
}));
function rank(item, q) {
  const { key, terms, text } = item;
  if (key === q) return 0;
  if (item.primary.includes(q)) return 0.5;
  if (terms.includes(q)) return 1;
  if (/^[^\w\u3400-\u9fff]+$/.test(q)) return 100;
  if (key.startsWith(q)) return 2;
  if (terms.some((t) => t.startsWith(q))) return 3;
  if (key.includes(q)) return 4;
  if (terms.some((t) => t.includes(q))) return 5;
  const hits = terms.filter((t) => t.length > 1 && q.includes(t));
  if (hits.length) return 6 + 1 / Math.max(...hits.map((t) => t.length));
  return text.includes(q) ? 8 : 100;
}
function resultRows(q) {
  const hits = prepared
    .map((item) => ({ topic: item.t, score: rank(item, q) }))
    .filter((x) => x.score < 100);
  // Specific names can reach any section. Generic prefixes stay in the active reference.
  const matches = hits.filter((x) => x.topic.section === "topics" || x.topic.section === mode || x.score <= 1);
  return (matches.length ? matches : hits.filter((x) => x.score <= 5))
    .sort(
      (a, b) => a.score - b.score || Number(a.topic.section !== mode) - Number(b.topic.section !== mode),
    )
    .map((x) => x.topic);
}
function row(t) {
  return (
    '<a href="#' +
    t.id +
    '" ' +
    (active === t ? 'aria-current="true"' : "") +
    ">" +
    (t.keyword
      ? "<b>" +
        esc(t.keyword) +
        "</b><small>" +
        (sectionOf(t) !== mode && mode !== "saved" ? sectionNames[sectionOf(t)] + " · " : "") +
        esc(t.title) +
        "</small>"
      : esc(t.title)) +
    "</a>"
  );
}
function menu(ensure = false) {
  const q = norm(search.value),
    old = rail.scrollTop;
  $("clear").hidden = !search.value;
  document.querySelector("kbd").hidden = !!search.value;
  for (const b of document.querySelectorAll("[data-mode]"))
    b.setAttribute("aria-pressed", String(b.dataset.mode === mode));
  let html = "";
  if (q) {
    const list = resultRows(q);
    html = list.length
      ? "<p>词典中找到 " + list.length + " 项</p>" + list.map(row).join("")
      : "<p>没有匹配项。试试状态名、命令或符号。</p>";
  } else if (mode === "course")
    html =
      lessons.map(row).join("") +
      "<p>完整示例</p>" +
      sections.course
        .filter((t) => !t.body)
        .map(row)
        .join("");
  else if (mode === "saved")
    html =
      [...saved].map((id) => row(byId.get(id))).join("") || "<p>点右侧文章的「收藏」，方便下次查阅。</p>";
  else
    html = groups
      .map((name, i) => {
        const rows = sections[mode].filter((t) => t.category === name),
          open = expanded.has(name);
        if (!rows.length) return "";
        return (
          '<button class="group" data-group="' +
          i +
          '" aria-controls="group' +
          i +
          '" aria-expanded="' +
          open +
          '">' +
          esc(name) +
          "<small>" +
          rows.length +
          '</small></button><div class="groupItems" id="group' +
          i +
          '" ' +
          (open ? "" : "hidden") +
          ">" +
          (open ? rows.map(row).join("") : "") +
          "</div>"
        );
      })
      .join("");
  rail.innerHTML = html;
  rail.scrollTop = old;
  chosen = -1;
  if (ensure) rail.querySelector("[aria-current]")?.scrollIntoView({ block: "nearest" });
}
function hint(s) {
  clearTimeout(timer);
  $("notice").textContent = s;
  timer = setTimeout(() => ($("notice").textContent = ""), 2200);
}
function drawer(open) {
  document.body.classList.toggle("open", open && small.matches);
  $("drawer").setAttribute("aria-expanded", String(open && small.matches));
  page.inert = small.matches && open;
  if (open && small.matches) rail.querySelector("[aria-current]")?.scrollIntoView({ block: "nearest" });
}
$("drawer").onclick = () => drawer(!document.body.classList.contains("open"));
$("scrim").onclick = () => drawer(false);
small.onchange = () => drawer(false);
search.oninput = () => {
  menu();
  rail.scrollTop = 0;
};
function clearQuery() {
  search.value = "";
  menu(true);
}
$("clear").onclick = () => {
  clearQuery();
  search.focus();
};
document.addEventListener("keydown", (e) => {
  if (e.isComposing) return;
  if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
    e.preventDefault();
    drawer(true);
    search.focus({ preventScroll: true });
    search.select();
    return;
  }
  if (e.key === "Escape") {
    if (search.value) {
      clearQuery();
      search.focus();
    } else {
      drawer(false);
      page.focus({ preventScroll: true });
    }
    return;
  }
  if (e.target !== search) return;
  const hits = [...rail.querySelectorAll("a")];
  if (!hits.length) return;
  if (e.key === "Enter") {
    e.preventDefault();
    hits[Math.max(0, chosen)].click();
    return;
  }
  if (!["ArrowUp", "ArrowDown"].includes(e.key)) return;
  e.preventDefault();
  hits[chosen]?.classList.remove("chosen");
  chosen = Math.max(0, Math.min(hits.length - 1, chosen + (e.key === "ArrowDown" ? 1 : -1)));
  hits[chosen].classList.add("chosen");
  hits[chosen].scrollIntoView({ block: "nearest" });
});
const triggers = new Map(entries.filter((t) => t.category === "触发器").map((t) => [t.keyword, t]));
const subjects = new Map(entries.filter((t) => t.category === "匹配关系").map((t) => [t.keyword, t]));
const link = (t, label) =>
  t ? '<a href="#' + t.id + '">' + esc(label || t.keyword) + "</a>" : "<code>" + esc(label) + "</code>";
function scriptMarkup(text) {
  const box = document.createElement("div");
  drawScript(text, box, -1, data, (tag, value = "", style = "") => {
    const span = document.createElement(tag);
    if (style) span.className = style;
    span.textContent = value;
    return span;
  });
  return box.innerHTML;
}
function example(line, label, copy = true, json = false) {
  return (
    '<section class="sample"><div><div class="context">' +
    label +
    "</div>" +
    (copy ? '<button class="copy">' + (json ? "复制配置" : "复制脚本") + "</button>" : "") +
    "</div>" +
    (json
      ? '<pre class="source json">' + esc(line) + "</pre>"
      : '<div class="source">' + scriptMarkup(line) + "</div>") +
    "</section>"
  );
}
function inline(s) {
  return esc(s)
    .replace(/\x60([^\x60]+)\x60/g, "<code>$1</code>")
    .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
    .replace(/\[([^\]]+)\]\(diagnostics\.md\)/g, '<a href="#diagnostics">$1</a>');
}
function markdown(s) {
  const lines = s.split("\n");
  let out = "";
  for (let i = 0; i < lines.length; i++) {
    let line = lines[i].trim();
    if (!line) continue;
    if (line.startsWith("```")) {
      const json = line.endsWith("json"),
        block = [];
      while (++i < lines.length && !lines[i].startsWith("```")) block.push(lines[i]);
      out += example(block.join("\n"), json ? "词条配置" : "PLScript", true, json);
      continue;
    }
    if (line.startsWith("|")) {
      out += "<table>";
      let j = 0;
      do {
        line = lines[i].trim();
        const tag = j ? "td" : "th";
        if (j !== 1)
          out +=
            "<tr>" +
            line
              .slice(1, -1)
              .split(/\|(?=(?:[^\x60]*\x60[^\x60]*\x60)*[^\x60]*$)/)
              .map((v) => "<" + tag + ">" + inline(v.trim()) + "</" + tag + ">")
              .join("") +
            "</tr>";
        j++;
        i++;
      } while (lines[i]?.startsWith("|"));
      i--;
      out += "</table>";
      continue;
    }
    if (line.startsWith("- ")) {
      out += '<ul class="notes">';
      while (lines[i]?.startsWith("- ")) out += "<li>" + inline(lines[i++].slice(2)) + "</li>";
      out += "</ul>";
      i--;
      continue;
    }
    const tag = line.startsWith("### ")
      ? "h3"
      : line.startsWith("## ")
        ? "h2"
        : line.startsWith("> ")
          ? "blockquote"
          : "p";
    out += "<" + tag + ">" + inline(line.replace(/^(?:#{2,3}|>) /, "")) + "</" + tag + ">";
  }
  return out;
}
function forms(t) {
  if (!t.forms.length) return "";
  const params = Object.entries(t.slots);
  const names = params.length
    ? '<button class="legend" data-reveal="meanings" aria-controls="meanings" aria-expanded="false">查看占位词含义</button>'
    : "";
  const legend = params.length
    ? '<dl id="meanings" class="pairs" hidden>' +
      params.map(([k, v]) => "<dt><code>" + esc(k) + "</code></dt><dd>" + esc(v) + "</dd>").join("") +
      "</dl>"
    : "";
  return (
    '<div class="formHead"><h2>写法</h2>' +
    names +
    "</div>" +
    legend +
    '<dl class="pairs forms">' +
    t.forms
      .map(([label, s]) => {
        const code = s
          .split(/(?<![\w-])([a-z]+)\b/g)
          .map((token, i) =>
            i % 2 && Object.hasOwn(t.slots, token)
              ? '<em title="' + esc(t.slots[token]) + '">' + esc(token) + "</em>"
              : esc(token),
          )
          .join("");
        return "<dt>" + esc(label) + "</dt><dd><code>" + code + "</code></dd>";
      })
      .join("") +
    "</dl>"
  );
}
function lookupTables(t) {
  return Object.entries(t.index || {})
    .map(([label, keys], i) => {
      const items = keys.map((id) => byId.get(id));
      return (
        '<section class="lookup"><button class="legend" data-reveal="index-' +
        i +
        '" aria-expanded="false">' +
        esc(label) +
        "<small>" +
        items.length +
        '</small></button><div class="indexRows" id="index-' +
        i +
        '" hidden>' +
        items.map(row).join("") +
        "</div></section>"
      );
    })
    .join("");
}
function topic(t) {
  const game = t.status === "game";
  const title =
    '<div class="term"><h1>' + esc(t.keyword) + "</h1><strong>" + esc(t.title) + "</strong></div>";
  const badge = game
    ? ""
    : '<div class="status">' +
      (t.status === "native"
        ? "仅供查阅内核名称，不能据此直接编写玩家脚本。"
        : t.status === "prototype"
          ? "仅限本地样稿，游戏版暂不支持。"
          : "游戏版不支持这个写法。") +
      "</div>";
  const facts = t.facts.length
    ? '<dl class="pairs facts">' +
      t.facts.map(([k, v]) => "<dt>" + esc(k) + "</dt><dd>" + esc(v) + "</dd>").join("") +
      "</dl>"
    : "";
  const context =
    (t.trigger ? "<span>示例时机　" + link(triggers.get(t.trigger), t.trigger) + "</span>" : "") +
    (t.subject ? "<span>主体　" + link(subjects.get(t.subject), t.subject) + "</span>" : "");
  const sample = t.example ? example(t.example, game ? context : "样稿演示", game) : "";
  const inLesson = t.section === "course" || t.status === "prototype" || t.operation;
  const demo =
    sample && !inLesson
      ? '<button class="legend demo" data-reveal="demo" aria-expanded="false">查看单行示例</button><div id="demo" hidden>' +
        sample +
        "</div>"
      : sample;
  const op = t.operation
    ? "<h2>配套定义</h2>" + example(JSON.stringify(t.operation, null, 2), "operation", game, true)
    : "";
  const more = t.related.length
    ? '<h2>相关写法</h2><div class="links">' +
      t.related.map((id) => link(byId.get(id))).join("") +
      "</div>"
    : "";
  return (
    title +
    badge +
    '<p class="lead">' +
    esc(t.summary) +
    "</p>" +
    forms(t) +
    facts +
    (t.notes.length
      ? '<ul class="notes">' + t.notes.map((n) => "<li>" + inline(n) + "</li>").join("") + "</ul>"
      : "") +
    lookupTables(t) +
    demo +
    op +
    more
  );
}
function pager(t) {
  const list = sections[sectionOf(t)],
    at = list.indexOf(t),
    prev = list[at - 1],
    next = list[at + 1];
  return (
    '<div class="pager">' +
    (prev ? link(prev, "← " + (prev.keyword || prev.title)) : "") +
    (next ? link(next, (next.keyword || next.title) + " →") : "") +
    "</div>"
  );
}
function bookmark() {
  const star = body.querySelector(".bookmark"),
    on = saved.has(active.id);
  star.textContent = on ? "已收藏" : "收藏";
  star.setAttribute("aria-pressed", String(on));
}
function openTopic(id, restore = false) {
  const t = byId.get(id) || byId.get("get");
  if (active) positions.set(active.id, page.scrollTop);
  active = t;
  const where = sectionOf(t);
  if (mode !== "saved" || !saved.has(id)) mode = where;
  last[where] = t.id;
  expanded.add(t.category);
  const lesson = !!t.body;
  body.classList.toggle("lesson", lesson);
  body.innerHTML =
    '<div class="chapter"><span>' +
    esc(sectionNames[where] + "　/　" + t.category) +
    '</span><button class="bookmark"></button></div>' +
    (lesson ? "<h1>" + esc(t.title) + "</h1>" + markdown(t.body) : topic(t)) +
    pager(t);
  bookmark();
  document.title = (t.keyword ? t.keyword + " · " : "") + t.title + " — PLScript";
  menu(true);
  drawer(false);
  page.scrollTop = restore ? positions.get(t.id) || 0 : 0;
  if (small.matches) page.focus({ preventScroll: true });
}
function visit(id) {
  if (!byId.has(id)) return;
  if (location.hash !== "#" + id) history.pushState(null, "", "#" + id);
  openTopic(id);
}
async function copy(btn) {
  const text = btn.closest(".sample").querySelector(".source").textContent;
  try {
    await navigator.clipboard.writeText(text);
  } catch {
    const range = document.createRange(),
      s = getSelection();
    range.selectNodeContents(btn.closest(".sample").querySelector(".source"));
    s.removeAllRanges();
    s.addRange(range);
    let ok = false;
    try {
      ok = document.execCommand("copy");
    } catch {}
    if (!ok) return hint("已选中，请按 Ctrl C 复制");
    s.removeAllRanges();
  }
  hint("已复制");
}
document.addEventListener("click", (e) => {
  const target = e.target.closest("a,button");
  if (!target) return;
  if (target.tagName === "A") {
    if (e.metaKey || e.ctrlKey || e.shiftKey) return;
    e.preventDefault();
    const id = target.hash.slice(1);
    if (search.value && !rail.contains(target)) search.value = "";
    visit(id);
    return;
  }
  const { group, mode: section, reveal } = target.dataset;
  if (reveal) {
    const pane = $(reveal);
    pane.hidden = !pane.hidden;
    target.setAttribute("aria-expanded", String(!pane.hidden));
    if (!reveal.startsWith("index-"))
      target.textContent =
        (pane.hidden ? "查看" : "收起") + (reveal === "meanings" ? "占位词含义" : "单行示例");
    return;
  }
  if (group !== undefined) {
    const name = groups[+group],
      open = !expanded.has(name);
    if (open) expanded.add(name);
    else expanded.delete(name);
    const pane = $("group" + group);
    if (open && !pane.children.length)
      pane.innerHTML = sections[mode]
        .filter((t) => t.category === name)
        .map(row)
        .join("");
    pane.hidden = !open;
    target.setAttribute("aria-expanded", String(open));
    return;
  }
  if (section) {
    search.value = "";
    mode = section;
    if (section === "saved") {
      menu(true);
      drawer(true);
      return;
    }
    const requested = last[section];
    if (active?.id !== requested) visit(requested);
    else menu(true);
    if (small.matches) drawer(true);
    return;
  }
  if (target.classList.contains("copy")) return copy(target);
  if (target.classList.contains("bookmark")) {
    if (saved.has(active.id)) saved.delete(active.id);
    else saved.add(active.id);
    try {
      localStorage.setItem("pls.favorites", JSON.stringify([...saved]));
    } catch {
      hint("此浏览器仅在本次打开时保存收藏");
    }
    bookmark();
    if (mode === "saved") menu();
  }
});
history.scrollRestoration = "manual";
window.onpopstate = () => {
  search.value = "";
  mode = "topics";
  openTopic(location.hash.slice(1), true);
};
openTopic(location.hash.slice(1));

const $ = (id) => document.getElementById(id),
  q = (sel, p = document) => p.querySelector(sel),
  qa = (sel, p = document) => [...p.querySelectorAll(sel)],
  esc = (t) =>
    String(t ?? "").replace(
      /[&<>"']/g,
      (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c],
    ),
  clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v)),
  snap = (v) => JSON.parse(JSON.stringify(v));
const paths = {
  brand:
    "M12 0L14.4 8.5L23 12L14.4 15.5L12 24L9.1 15.4L1 12L9.1 8.6Z M3 2L10 5L8 8L5 9Z M22 2L19 9L16 8L15 5Z M3 22L5 15L8 16L9 19Z M22 22L15 19L16 16L19 15Z",
  cards: "M7 7h13v14H7z M4 17L2 4L15 2L16 4 M11 14l2.5-3 2.5 3-2.5 3Z",
  team: "M12 2Q20 10 12 18Q4 10 12 2Z M7 10L2 8Q1 19 12 19Q23 19 22 8L17 10 M5 22Q12 17 19 22",
  down: "M6 9l6 6 6-6",
  right: "M9 6l6 6-6 6",
  left: "M15 6l-6 6 6 6",
  arrow: "M3 12h18m-7-7 7 7-7 7",
  close: "M6 6l12 12M6 18L18 6",
  plus: "M5 12H19M12 5V19",
  minus: "M5 12h14",
  undo: "M9 5l-6 6 6 6 M3 11h11q7 0 7 8",
  redo: "M15 5l6 6-6 6 M21 11h-11q-7 0-7 8",
  book: "M12 6Q8 3 2 4V19Q8 18 12 21Q16 18 22 19V4Q16 3 12 6V21",
  eye: "M2 12Q12-4 22 12Q12 28 2 12Z M15.5 12A3.5 3.5 0 1 1 8.5 12A3.5 3.5 0 1 1 15.5 12Z",
  out: "M12 15V3 M7 10l5 5 5-5 M3 15V20H21V15",
  imp: "M12 15V3 M7 8l5-5 5 5 M3 15V20H21V15",
  help: "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0ZM8.7 8.7Q9 6 12 6C16 6 16.5 10 13 11.6Q12 12.1 12 14M12 17v.2",
  pen: "M4 16L16 4Q17 3 18 4L20 6Q21 7 20 8L8 20L3 21Z M14 6l4 4",
  change: "M3 8L7 4M3 8H21M21 16L17 20M21 16H3",
  more: "M5 12h.1 M12 12h.1 M19 12h.1",
  tick: "M4 12l5 5L20 6",
  copy: "M8 8h12v13H8z M4 16V3H15",
  heart: "M12 21C9 17 2 14 2 8.5C2 3 9 1 12 6C15 1 22 3 22 8.5C22 14 15 17 12 21Z",
  rank: "M2 6l5 4 5-7 5 7 5-4-3 11H5Z M6 21H18",
  spark: "M12 1 Q13 11 22 12 Q13 13 12 23 Q11 13 2 12 Q11 11 12 1Z M19 2v5m-2.5-2.5h5",
  trigger: "M13.5 2L4 14H11L10.5 22L20 10H13Z",
  play: "M6 3L21 12L6 21Z",
  trial: "M7 3h10M9 3v7L3 19q-1 2 2 2h14q3 0 2-2L15 10V3 M6.5 14q2 2 5 0t6.5 0",
  draw: "M12 2L22 12L12 22L2 12Z M12 7L16 12L12 17L8 12Z",
  drag: "M9 6h.1M15 6h.1M9 12h.1M15 12h.1M9 18h.1M15 18h.1",
  slash: "M4 20L20 3 M3 16L15 4 M9 21L20 10",
  pierce: "M3 21L17 7 M9 8L21 3L16 15L15 9Z",
  blunt: "M4 20L14 10 M13 2l9 9-4 4-9-9Z",
  block: "M12 2L3 5V11Q3 17 12 22Q21 17 21 11V5Z M12 7V16",
  evade: "M3 5L9 12L3 19M11 5l6 7-6 7 M19 9L22 12L19 15",
  dice: "M12 2L22 8V16L12 22L2 16V8Z M2 8l10 6 10-6 M12 14V22",
  code: "M7 6L2 12L7 18 M17 6L22 12L17 18 M14 3L10 21",
  trash: "M3 6H21M9 6V3H15V6 M5 6L6 21H18L19 6 M10 10v7m4-7v7",
  info: "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0ZM12 11v6m0-10v.15",
  stack: "M12 2L22 7L12 12L2 7Z M2 12L12 17L22 12 M2 17L12 22L22 17",
  energy: "M12 1L5 9L4 16L12 23L20 16L19 9Z M5 9L12 14L19 9 M12 14L12 22 M12 1V14",
  sort: "M4 7h16M4 12h11M4 17h7",
  search: "M18 10a8 8 0 1 1-16 0 8 8 0 1 1 16 0ZM16 16L22 22",
  flow: "M3 16Q7 3 11 12T21 5 M3 21Q7 8 11 17T21 10",
  reset: "M3 4v6h6M3 10a9 9 0 1 1 2 8",
  flag: "M5 22V3q4-2 8 0t8 0V14q-4 2-8 0t-8 0",
};
function ic(n, cls = "") {
  return (
    '<canvas aria-hidden="true" width="72" height="72" class="ic ' +
    cls +
    '" data-icon="' +
    n +
    '"></canvas>'
  );
}
function icons(root = document) {
  qa("canvas[data-icon]", root).forEach((e) => {
    const c = e.getContext("2d"),
      name = e.dataset.icon;
    if (!paths[name]) return;
    let color = getComputedStyle(e).color;
    c.setTransform(3, 0, 0, 3, 0, 0);
    c.clearRect(0, 0, 24, 24);
    c.strokeStyle = c.fillStyle = color;
    c.lineWidth = ["more", "drag"].includes(name) ? 3.6 : 1.8;
    c.lineCap = c.lineJoin = "round";
    const path = new Path2D(paths[name]);
    ["brand", "play"].includes(name) ? c.fill(path) : c.stroke(path);
  });
}
const motion = matchMedia("(prefers-reduced-motion: reduce)");
let pulse = 0;

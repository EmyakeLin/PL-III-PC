const scrollSurfaces = new Set(),
  scrollTracks = new Map();
let queuedBars = 0;
function queueSliders() {
  if (!queuedBars) queuedBars = requestAnimationFrame(placeSliders);
}
function observeSurface(root) {
  scrollSurfaces.add(root);
  const watch = new MutationObserver((changes) => {
    if (
      changes.some(
        (c) =>
          !c.target.closest?.(".trackPL") &&
          [...c.addedNodes, ...c.removedNodes].some((n) => !n.matches?.(".trackPL")),
      )
    )
      queueSliders();
  });
  watch.observe(root, { childList: true, subtree: true });
  root.addEventListener("scroll", queueSliders, true);
  root.addEventListener("input", queueSliders, true);
  root.addEventListener(
    "wheel",
    (ev) => {
      if (ev.ctrlKey || ev.metaKey) return;
      const bar = ev.target.closest?.(".slots,.rules,.documents,.trackPL");
      if (!bar) return;
      const track = bar.plData,
        sc = track?.node || bar,
        dir = track?.vertical;
      const value =
        (ev.deltaX || ev.deltaY) * (ev.deltaMode === 1 ? 16 : ev.deltaMode === 2 ? sc.clientWidth : 1);
      if (dir) {
        sc.scrollTop += value;
        ev.preventDefault();
        return;
      }
      if (sc.scrollWidth <= sc.clientWidth + 1) return;
      ev.preventDefault();
      sc.scrollLeft += value;
    },
    { passive: false },
  );
}
function createTrack(node, vertical, container) {
  const track = document.createElement("div"),
    thumb = document.createElement("i");
  track.className = "trackPL " + (vertical ? "y" : "x");
  track.setAttribute("aria-hidden", "true");
  track.append(thumb);
  const data = { node, vertical, track, thumb, range: 0, travel: 0 };
  track.plData = data;
  container.append(track);
  let start = null;
  const at = (ev) => (vertical ? ev.clientY : ev.clientX);
  function move(ev) {
    if (!start) return;
    const next = clamp(
      start.value + ((at(ev) - start.pos) * data.range) / Math.max(1, data.travel),
      0,
      data.range,
    );
    if (vertical) node.scrollTop = next;
    else node.scrollLeft = next;
    queueSliders();
  }
  track.onpointerdown = (ev) => {
    ev.stopPropagation();
    ev.preventDefault();
    track.setPointerCapture(ev.pointerId);
    track.classList.add("held");
    const rect = thumb.getBoundingClientRect(),
      coord = at(ev),
      min = vertical ? rect.top : rect.left,
      max = vertical ? rect.bottom : rect.right;
    start = {
      value: vertical ? node.scrollTop : node.scrollLeft,
      pos: coord < min || coord > max ? (min + max) / 2 : coord,
    };
    move(ev);
  };
  track.onpointermove = move;
  track.onlostpointercapture =
    track.onpointercancel =
    track.onpointerup =
      () => {
        start = null;
        track.classList.remove("held");
      };
  return data;
}
function placeSliders() {
  queuedBars = 0;
  const visited = new Set();
  for (const root of scrollSurfaces) {
    if (root.host && !root.host.isConnected) continue;
    const embedded = root !== document;
    const outer = q(".desk");
    const modal = embedded
      ? root.querySelector("dialog[open]")
      : !$("overlay").hidden
        ? $("overlay")
        : null;
    const popup = embedded
      ? root.querySelector("#popover:not([hidden])")
      : !$("pop").hidden
        ? $("pop")
        : null;
    const nodes = root.querySelectorAll(
      embedded
        ? "#code,#trial,#suggestions,#popover,#dialog,#dialog textarea,.pickerList,.pickList,.readList"
        : "#railList,.desk,.matrix,.slots,.rules,.menuBody,.sheet .body,#found,.sheet textarea,.source textarea,.documents,#dock,.dockBody,#hints,#hits,.popupCode",
    );
    for (const node of nodes) {
      if (!node.getClientRects().length || node.closest("[inert]")) continue;
      if (modal && !modal.contains(node)) continue;
      if (popup && !popup.contains(node)) continue;
      const vertical = !node.matches(".slots,.rules,.documents,.horizontal,.nowrap textarea");
      const range = vertical
        ? node.scrollHeight - node.clientHeight
        : node.scrollWidth - node.clientWidth;
      if (range <= 1 || node.clientHeight < 12 || node.clientWidth < 12) continue;
      const r = node.getBoundingClientRect(),
        clip = node.closest(".desk,.matrix,.sheet .body,#dock") || (!modal && embedded ? outer : null);
      if (clip && !clip.contains?.(modal) && clip !== node) {
        const box = clip.getBoundingClientRect();
        if (r.bottom > box.bottom + 1 || r.bottom < box.top + 8) continue;
      }
      if (r.bottom > innerHeight + 1 || r.right < 0 || r.bottom < 3) continue;
      const length = (vertical ? node.clientHeight : node.clientWidth) - 8;
      if (length < 24) continue;
      const container = modal?.matches("dialog") ? modal : embedded ? root : document.body;
      let data = scrollTracks.get(node);
      if (data && (data.vertical !== vertical || data.track.parentNode !== container)) {
        data.track.remove();
        scrollTracks.delete(node);
        data = null;
      }
      if (!data) {
        data = createTrack(node, vertical, container);
        scrollTracks.set(node, data);
      }
      visited.add(node);
      const { track, thumb } = data;
      const size = Math.min(length - 2, Math.max(30, Math.round((length * length) / (length + range))));
      data.range = range;
      data.travel = length - size;
      const offset = clamp((vertical ? node.scrollTop : node.scrollLeft) / range, 0, 1) * data.travel;
      Object.assign(
        track.style,
        vertical
          ? { left: r.right - 11 + "px", top: r.top + 4 + "px", width: "10px", height: length + "px" }
          : { left: r.left + 4 + "px", top: r.bottom - 7 + "px", width: length + "px", height: "8px" },
      );
      if (vertical) thumb.style.height = size + "px";
      else thumb.style.width = size + "px";
      thumb.style.transform = (vertical ? "translateY(" : "translateX(") + offset + "px)";
    }
  }
  for (const [node, data] of scrollTracks)
    if (!visited.has(node)) {
      data.track.remove();
      scrollTracks.delete(node);
    }
}

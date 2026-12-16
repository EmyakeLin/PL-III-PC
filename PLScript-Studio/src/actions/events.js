function move(kind, from, to) {
  let pages = kind === "skill",
    rows = kind === "entry",
    arr = pages ? actor().pages : rows ? place().entries : skillNow().dice;
  if (from === to || !arr[from] || !arr[to] || (pages && !!arr[from].passive !== !!arr[to].passive))
    return;
  let obj = pages ? skillNow() : rows ? current() : place();
  change(() => {
    arr.splice(to, 0, ...arr.splice(from, 1));
    if (pages) sel.k = arr.indexOf(obj);
    else if (rows) {
      sel.e = arr.indexOf(obj);
      markDie(place());
    } else sel.d = arr.indexOf(obj);
  }, true);
}
let scrub = null,
  blockClick = 0,
  dragging = null,
  tipTimer = 0;
document.addEventListener("focusin", (ev) => {
  setActiveAt(ev.target);
  const id = ev.target.dataset.code;
  if (variant === "B" && id && id !== "main") {
    const [a, k, d, e] = pos(id);
    Object.assign(sel, { a, k, d, e });
    qa(".mx.active").forEach((x) => x.classList.remove("active"));
    ev.target.closest(".mx")?.classList.add("active");
  }
});
document.addEventListener("focusin", (ev) => {
  const x = ev.target;
  if (x.hasAttribute?.("data-skillname")) x.dataset.original = x.value;
});
document.addEventListener("focusout", (ev) => {
  const x = ev.target;
  if (x.hasAttribute?.("data-skillname") && !x.value.trim()) {
    x.value = x.dataset.original || "未命名";
    x.dispatchEvent(new Event("input", { bubbles: true }));
  }
});
document.addEventListener("input", (ev) => {
  const x = ev.target;
  if (x.id === "findEffects") {
    filterStatuses();
    return;
  }
  if (x.id === "lookupAll") {
    searchRows();
    return;
  }
  if (x.hasAttribute("data-skillname")) {
    remember("name:" + sel.a + ":" + sel.k);
    skillNow().name = x.value;
    const nav = actBtn("skill:" + sel.k);
    if (nav && !faction()) q("u", nav).textContent = x.value;
    const tab = q(".pageTab.selected button");
    if (tab) tab.textContent = x.value;
    return;
  }
  if (x.id === "lookup") {
    searchText = x.value;
    lookup();
    return;
  }
  if (x.id === "filterPop") {
    const s = x.value.toLowerCase().trim();
    let first;
    qa("#pop .item").forEach((b) => {
      b.hidden = !b.textContent.toLowerCase().includes(s);
      if (!b.hidden) first ??= b;
      b.classList.toggle("hot", b === first && !!s);
    });
    q(".menuEmpty", $("pop")).hidden = !!first;
    q(".menuBody", $("pop")).scrollTop = 0;
    return;
  }
  const adr = x.dataset.code || x.dataset.desc;
  if (!adr) return;
  if (x.dataset.desc) {
    setActiveAt(x);
    remember("desc" + adr);
    getE(adr).desc = x.value;
    fitText(x);
    if (sel.d >= 0) markDie(place());
    return;
  }
  if (!ev.isComposing)
    codeChange(x, ev.inputType === "insertText" || ev.inputType === "deleteContentBackward");
});

document.addEventListener("selectionchange", () => {
  if (document.activeElement?.dataset.code) cursorStatus();
});
document.addEventListener(
  "scroll",
  (ev) => {
    const el = ev.target;
    if (el.dataset?.code) sync(el);
    $("tip").hidden = true;
    if (!el.closest?.("#pop,#hints") && el !== hintTarget) {
      hideHints();
      if (popAnchor && el.contains?.(popAnchor)) clearPop();
    }
  },
  true,
);
document.addEventListener("compositionend", (ev) => {
  if (ev.target.dataset.code) codeChange(ev.target);
});
document.addEventListener("paste", (ev) => {
  const x = ev.target;
  if (!x.dataset.code) return;
  ev.preventDefault();
  writeCode(x, plainLine(ev.clipboardData.getData("text/plain")));
});
document.addEventListener("beforeinput", (ev) => {
  if (ev.target.dataset.code && ["insertLineBreak", "insertParagraph"].includes(ev.inputType))
    ev.preventDefault();
});
document.addEventListener("pointerdown", (ev) => {
  const x = ev.target;
  setActiveAt(x);
  if (x.closest("#hints")) {
    ev.preventDefault();
    return;
  }
  hideHints();
  if (x.dataset.code) x.dataset.touched = "1";
  if (!x.closest("#pop") && !$("pop").hidden && !popAnchor?.contains(x)) clearPop();
  if (x === $("veil")) {
    toggleRail(false);
    return;
  }
  const n = x.closest("[data-num]");
  if (n && ev.button === 0)
    scrub = { key: n.dataset.num, v: +n.textContent, x: ev.clientX, moved: false };
});
window.addEventListener("pointermove", (ev) => {
  if (!scrub) return;
  const diff = ev.clientX - scrub.x;
  if (Math.abs(diff) >= 6 || scrub.moved) {
    scrub.moved = true;
    numberSet(scrub.key, scrub.v + Math.round(diff / 9));
  }
});
window.addEventListener("pointerup", () => {
  if (scrub?.moved) {
    blockClick = 1;
    setTimeout(() => (blockClick = 0), 0);
  }
  scrub = null;
});
window.addEventListener("pointercancel", () => (scrub = null));
document.addEventListener(
  "wheel",
  (ev) => {
    if (ev.ctrlKey || ev.metaKey) return;
    const x = ev.target.closest("[data-code]");
    if (x && (ev.shiftKey || Math.abs(ev.deltaX) > Math.abs(ev.deltaY))) {
      const amount =
        (ev.deltaX || ev.deltaY) * (ev.deltaMode === 1 ? 20 : ev.deltaMode === 2 ? x.clientWidth : 1);
      if (!amount) return;
      ev.preventDefault();
      hideHints();
      if (wrapSource) {
        const m = q("pre", x.parentElement);
        if (m.scrollHeight < 40) return;
        toggleWrap(false);
      }
      x.scrollLeft = clamp(x.scrollLeft + amount, 0, x.scrollWidth - x.clientWidth);
      sync(x);
      return;
    }
    const n = ev.target.closest("[data-num]");
    if (n && ev.deltaY) {
      ev.preventDefault();
      numberSet(n.dataset.num, +n.textContent - Math.sign(ev.deltaY));
    }
  },
  { passive: false },
);
document.addEventListener("click", (ev) => {
  if (blockClick) {
    blockClick = 0;
    return;
  }
  const target = ev.target;
  if (target === $("overlay")) return dismissSheet();
  let n = target.closest("[data-num]");
  if (n) return openNumber(n);
  let b = target.closest("[data-do]");
  if (b) dispatch(b);
});
document.addEventListener("dragstart", (ev) => {
  const x = ev.target.closest("[data-drop]");
  if (x) {
    dragging = x.dataset.drop;
    ev.dataTransfer.effectAllowed = "move";
    ev.dataTransfer.setData("text/plain", dragging);
  }
});
document.addEventListener("dragover", (ev) => {
  if (!dragging) return;
  let x = ev.target.closest("[data-drop]");
  if (x && x.dataset.drop[0] === dragging[0]) {
    ev.preventDefault();
    x.classList.add("over");
  }
});
document.addEventListener("dragleave", (ev) =>
  ev.target.closest("[data-drop]")?.classList.remove("over"),
);
document.addEventListener("drop", (ev) => {
  if (!dragging) return;
  ev.preventDefault();
  let x = ev.target.closest("[data-drop]"),
    kind = dragging.replace(/\d+$/, "");
  qa(".over").forEach((o) => o.classList.remove("over"));
  if (x && x.dataset.drop.startsWith(kind))
    move(kind, +dragging.slice(kind.length), +x.dataset.drop.slice(kind.length));
  dragging = null;
});
document.addEventListener("dragend", () => {
  dragging = null;
  qa(".over").forEach((x) => x.classList.remove("over"));
});
document.addEventListener("mouseover", (ev) => {
  let b = ev.target.closest("[data-hint]");
  clearTimeout(tipTimer);
  $("tip").hidden = true;
  if (!b) return;
  tipTimer = setTimeout(() => {
    if (!b.isConnected || !b.matches(":hover")) return;
    let tip = $("tip"),
      r = b.getBoundingClientRect();
    tip.textContent = b.dataset.hint;
    tip.hidden = false;
    tip.style.top =
      (r.bottom + tip.offsetHeight + 10 < innerHeight ? r.bottom + 6 : r.top - tip.offsetHeight - 6) +
      "px";
    tip.style.left =
      clamp(r.left + r.width / 2 - tip.offsetWidth / 2, 6, innerWidth - tip.offsetWidth - 6) + "px";
  }, 590);
});
document.addEventListener("mouseout", () => {
  clearTimeout(tipTimer);
  $("tip").hidden = true;
});
document.addEventListener("keydown", (ev) => {
  if (ev.isComposing) return;
  const x = ev.target,
    k = ev.key,
    ctrl = ev.ctrlKey || ev.metaKey,
    mode = k.toLowerCase(),
    stop = () => ev.preventDefault();

  if (x.dataset.code) {
    if (k === " " && ctrl) {
      stop();
      complete(x, true);
      return;
    }
    if (hintTarget === x) {
      if (k === "Escape") {
        stop();
        hideHints();
        return;
      }
      if (["ArrowUp", "ArrowDown"].includes(k)) {
        stop();
        highlightHint(hintIndex + (k === "ArrowUp" ? -1 : 1));
        return;
      }
      if ((k === "Tab" || k === "Enter") && !ctrl && !ev.shiftKey) {
        stop();
        applyHint(hintIndex);
        return;
      }
      if (["ArrowLeft", "ArrowRight", "Home", "End", "Tab", "PageDown", "PageUp"].includes(k) || ctrl)
        hideHints();
    }
    if (k === "Enter" && !ctrl) {
      stop();
      return;
    }
  }
  if (k === "Escape") {
    if (!$("pop").hidden) {
      const b = popAnchor;
      clearPop();
      b?.focus({ preventScroll: true });
    } else if (!$("overlay").hidden) dismissSheet();
    else if (variant === "A" && dock) openDock("");
    else if (wideFlow) flowWide();
    else if ($("rail").classList.contains("reveal")) {
      toggleRail(false);
      actBtn("sidebar")?.focus();
    } else x.blur();
    return;
  }
  const trap = (root) => {
    const els = qa('input:not([hidden]),textarea,button:not(:disabled),[tabindex="0"]', root).filter(
      (b) => b.getClientRects().length,
    );
    if (!els.length) return;
    if (ev.shiftKey && x === els[0]) {
      stop();
      els.at(-1).focus();
    } else if (!ev.shiftKey && x === els.at(-1)) {
      stop();
      els[0].focus();
    }
  };
  if (!$("pop").hidden) {
    const list = qa("#pop button:not([hidden])");
    if (["ArrowUp", "ArrowDown"].includes(k)) {
      stop();
      const at = list.indexOf(x);
      if (list.length)
        list[
          at < 0
            ? k === "ArrowUp"
              ? list.length - 1
              : 0
            : (at + (k === "ArrowDown" ? 1 : -1) + list.length) % list.length
        ].focus();
    }
    if (k === "Enter" && x.id === "filterPop") {
      stop();
      list[0]?.click();
    }
    if (k === "Tab") trap($("pop"));
    return;
  }
  if (!$("overlay").hidden) {
    if (k === "Tab") trap($("overlay"));
    if (ctrl && mode === "s") {
      stop();
      q("#overlay button[type=submit]")?.click();
    }
    if (k === "Enter" && x.id === "lookupAll") {
      stop();
      q("#hits button")?.click();
    }
    if (k === "Enter" && x.id === "lookup") {
      stop();
      q('#found [data-do^="use:"]')?.focus();
    }
    return;
  }
  if ($("rail").classList.contains("reveal") && k === "Tab") {
    trap($("rail"));
    return;
  }
  if (ctrl && mode === "k") {
    stop();
    docs();
    return;
  }
  if (ctrl && mode === "p") {
    stop();
    searchProject();
    return;
  }
  if (ctrl && k === "Enter") {
    stop();
    if(current()?.stack){
      const addr=variant==="C"?"main":here();
      const input=q('[data-stack="'+addr+'"]');
      if(input)stackAction("stackRun",addr,input);
      return;
    }
    if (variant === "A") openDock("trial", false);
    else if (variant === "C") playFlow();
    else runTrace();
    return;
  }
  if (x.hasAttribute("data-skillname") && k === "Enter") {
    stop();
    x.blur();
    return;
  }
  if (ctrl && mode === "s") {
    stop();
    saveDraft();
    return;
  }
  if (ctrl && ["z", "y"].includes(mode)) {
    stop();
    step(mode === "z" && !ev.shiftKey);
    return;
  }
  if (x.matches("input,textarea")) return;
  if (x.dataset.num) {
    if (k === "Enter" || k === " ") {
      stop();
      openNumber(x);
      return;
    }
    if (k.startsWith("Arrow")) {
      stop();
      numberSet(x.dataset.num, +x.textContent + (["ArrowUp", "ArrowRight"].includes(k) ? 1 : -1));
      numEl(x.dataset.num)?.focus({ preventScroll: true });
      return;
    }
  }
  if (x.matches(".pipePiece") && (k === "Enter" || k === " ")) {
    stop();
    x.click();
    return;
  }
  if (!ctrl && ev.altKey && ev.shiftKey && ["ArrowLeft", "ArrowRight"].includes(k)) {
    stop();
    flip(k === "ArrowRight" ? 1 : -1);
  }
});

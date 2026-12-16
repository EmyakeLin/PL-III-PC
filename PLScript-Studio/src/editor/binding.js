const recentRules = new WeakMap(),
  stripPositions = new WeakMap(),
  draftMemory = new WeakMap();
let currentEditor,
  embeddedNode,
  embeddedRoot,
  wideFlow = false;
function inlineModel() {
  return { row: current() || place(), data: inlineSnapshot(), info: localInfo(), book: cloud ? cloud.directory() : pack().runs };
}
function commitInline(item, libraryChanged = false) {
  if (!$("inlineArea") || current()?.native || item.id !== here()) return;
  let e = current();
  const creating = !e;
  if (!e && !item.line && !libraryChanged) return;
  if (!creating && item.line === e.line && !libraryChanged) return;
  remember(libraryChanged ? "" : "script" + here());
  if (creating) {
    newRule(item.trigger || defaultTime());
    e = current();
  }
  setLine(e, item.line);
  if (libraryChanged) {
    Object.assign(e, {
      desc: item.desc,
      trigger: item.trigger,
      subject: item.subject,
      damage_part: !!item.damage_part,
    });
    const op = ((e.raw ??= {}).operation ??= {});
    for (const k of ["runs", "choices"]) {
      if (Object.keys(item.library?.[k] || {}).length) op[k] = snap(item.library[k]);
      else delete op[k];
    }
  }
  if (variant !== "C") {
    refreshCompact(item);
    return;
  }
  if (creating || libraryChanged) {
    viewport.preserve(() => {
      const above = q(".aboveFlow");
      above.outerHTML = flowHeader(e);
      const next = q(".aboveFlow");
      icons(next);
      fitText(q("[data-desc]", next));
      syncControls();
      rememberRule();
      helperSync();
    });
  }
}
function rememberRule() {
  if (current()) recentRules.set(place(), current());
}
function stopFlowPlay() {
  currentEditor?.stop();
}
function playFlow() {
  currentEditor?.play();
}
function flowWide() {
  if (!$("inlineArea")) return;
  if (variant !== "C") {
    closeRowView();
    return;
  }
  wideFlow = !wideFlow;
  document.body.classList.toggle("reading", wideFlow);
  q(".flowDesk").scrollTop = 0;
  currentEditor?.wide(wideFlow);
  queueSliders();
}
function bindInline() {
  updateContext(true);
  const area = $("inlineArea");
  if (!area) {
    currentEditor?.stop();
    return;
  }
  if (!embeddedNode) {
    embeddedNode = document.createElement("div");
    embeddedNode.className = "inlineWorkbench";
    embeddedRoot = embeddedNode.attachShadow({ mode: "open" });
    embeddedRoot.append($("scriptContent").content.cloneNode(true));
    area.append(embeddedNode);
    const localDocument = new Proxy(document, {
      get(doc, k) {
        if (k === "activeElement") return embeddedRoot.activeElement;
        if (
          [
            "getElementById",
            "querySelector",
            "querySelectorAll",
            "addEventListener",
            "removeEventListener",
          ].includes(k)
        )
          return embeddedRoot[k].bind(embeddedRoot);
        const value = doc[k];
        return typeof value === "function" ? value.bind(doc) : value;
      },
    });
    const localWindow = {
      addEventListener(type, cb) {
        if (type === "resize") window.addEventListener(type, cb);
      },
    };
    const bridge = {
      model: inlineModel,
      changed: commitInline,
      options: pickResults,
      words: suggestWords,
      refresh: () => updateContext(true),
      save: saveDraft,
      wide: flowWide,
      recipe: (b) => dispatch(b),
      docs,
      notify,
      sliders: queueSliders,
      info: localInfo,
    };
    currentEditor = mountScript(
      localDocument,
      localWindow,
      localEditorRequest,
      { pathname: "/studio/edit", search: "" },
      bridge,
    );
    observeSurface(embeddedRoot);
  } else {
    if (embeddedNode.parentElement !== area) area.append(embeddedNode);
    currentEditor.bind(inlineModel());
  }
  currentEditor.wide(wideFlow || variant !== "C");
  rememberRule();
}

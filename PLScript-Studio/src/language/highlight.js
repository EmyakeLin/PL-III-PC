function drawScript(text, where, marked, meta, node) {
  where.replaceChildren();
  const frag = document.createDocumentFragment();
  let i = 0,
    wrap = node("span");
  const push = () => {
    if (i === marked) wrap.className = "marked";
    frag.append(wrap);
    wrap = node("span");
  };
  for (const word of text.split(/("(?:[^"\\]|\\.)*"|\|\||[|]|->|&&|===|[<>=!]=|@[A-Za-z-]+(?:\.\w+)?|[\w.:-]+)/)) {
    if (word === "|") {
      push();
      frag.append(node("span", "|", "tpipe"));
      i++;
      continue;
    }
    const cls = [">", "<", "->", "&&", "||", "==", "===", "!="].includes(word)
      ? "tpipe"
      : word.startsWith("@")
        ? "tactor"
        : /^\d/.test(word)
          ? "tnum"
          : word.includes(".")
            ? "tfield"
            : /^(Val|Bool|Inst|List)/.test(word)
              ? "tvar"
              : meta.words.includes(word)
                ? "tcommand"
                : "";
    wrap.append(cls ? node("span", word, cls) : document.createTextNode(word));
  }
  push();
  where.append(frag);
}

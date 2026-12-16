function high(line) {
  return line
    .split(
      /(@[\w.-]+|\b(?:Val|Inst|Bool|List)[\w-]*|\b(?:Get|Operate|Apply|If|Set|Check|Run|Publish|Choose|Max|Min|Round-Up|Round-Down|Round|Log|Spend|Loop|On|After|Before|Adjust|Transfer|Abs|Break|Continue|Cancel|Find)\b|\d+|->|[|><=]+)/g,
    )
    .map((t) => {
      const k =
        t[0] === "@" || /^(Val|Inst|Bool|List)/.test(t)
          ? "b"
          : /^\d/.test(t)
            ? "u"
            : /^[|<>=-]/.test(t)
              ? "i"
              : lib.CMDS.includes(t) || t === "If"
                ? "em"
                : "";
      return k ? "<" + k + ">" + esc(t) + "</" + k + ">" : esc(t);
    })
    .join("");
}
function segments(s) {
  return scriptPipes(s).map((t) => t.trim()).filter(Boolean);
}
// Keep raw spacing and indices for the text editor, including quoted pipes and logical OR.
function scriptPipes(s) {
  const parts = [];
  let start = 0;
  for (const m of s.matchAll(/"(?:[^"\\]|\\.)*(?:"|$)|(?<!\|)\|(?!\|)/g)) {
    if (m[0] !== "|") continue;
    parts.push(s.slice(start, m.index));
    start = m.index + 1;
  }
  parts.push(s.slice(start));
  return parts;
}
function description(e) {
  return e.desc || "";
}

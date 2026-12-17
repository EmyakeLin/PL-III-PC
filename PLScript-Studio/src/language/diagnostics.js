// Saving checks the active buffer only. The native parser resolves ambiguous
// syntax on the server. Unlinked names and unfinished content remain editable.
function syntaxIssues(e) {
  if (!e?.stack) return issues(e, true);
  try {
    readStack(e);
    return [];
  } catch (error) {
    return [error.message];
  }
}
function issues(e, syntaxOnly = false) {
  if (!e || e.native) return [];
  let stack = [],
    errors = [],
    s = (e.line || "").trim();
  if (!s) return syntaxOnly ? [] : ["脚本为空"];
  if (/[\r\n]/.test(e.line)) errors.push("PLScript 需要单行文本");
  if (!syntaxOnly && (s.length > ScriptLimits.length || segments(s).length > ScriptLimits.steps))
    errors.push("脚本超过单行限制");
  const report = (i, t) => errors.push("第 " + (i + 1) + " 节 · " + t);
  scriptPipes(s).forEach((v, i, all) => {
    const t = v.trim().replace(/"(?:[^"\\]|\\.)*"/g, (quoted) => {
        try { JSON.parse(quoted); } catch { report(i, "字符串转义无效"); }
        return '""';
      }),
      head = t.split(/\s+/)[0];
    if (!t) {
      if (i !== all.length - 1) report(i, "空管道");
      return;
    }
    if (t.replaceAll('""', '').includes('"')) report(i, "引号不配对");
    if (t.includes("//")) report(i, "除法请用 /，取整另接 Round-Down");
    let depth = 0;
    for (const c of t) {
      if (c === "[") depth++;
      if (c === "]" && --depth < 0) break;
    }
    if (depth) report(i, "方括号不配对");
    if (/\s(?:->|=|[+*/-]|===?|!=|[<>]=?|\|\||&&|\?\?)$/.test(t)) report(i, "末尾缺少输入");
    if (head === "Apply" && !t.includes("->")) report(i, "请用 -> 指定施加对象");
    if (/^Get(?:\s+\S+)?$/.test(t)) report(i, "请填写读取对象和字段");
    if (head === "Loop" || head === "Check") stack.push({ head, i, branches: [] });
    if (head === "True:" || head === "False:") {
      const h = stack.at(-1);
      if (h?.head !== "Check" || h.branches.includes(head)) report(i, "分支没有对应的 Check 或已重复");
      else h.branches.push(head);
    }
    if (head === "Loop-End" || head === "Check-End") {
      const h = stack.at(-1);
      if (h?.head !== head.split("-")[0]) report(i, "结束位置不匹配");
      else {
        if (h.head === "Check" && !h.branches.length) report(i, "缺少 True: 或 False:");
        stack.pop();
      }
    }
    if (syntaxOnly) return;
    if (["Continue", "Break"].includes(head) && !stack.some((x) => x.head === "Loop"))
      report(i, "需要放在循环内");
    if (head === "Operate" && !lib.ACTIONS.includes(t.split(/\s+/)[1])) report(i, "找不到该操作");
    if (head === "Run" || head === "Choose") {
      const k = head === "Run" ? "runs" : "choices",
        name = t.split(/\s+/)[1];
      if (!Object.hasOwn(e.raw?.operation?.[k] || {}, name) && !Object.hasOwn(pack()[k], name) &&
          !(cloud && k === "runs" && Object.hasOwn(cloud.book,name)))
        report(i, "当前包未定义 " + name);
    }
    if (
      !lib.CMDS.includes(head) &&
      !/^(?:If|Val|Bool|Inst|List|None|True|False|Add-Item:\d+|@|[-+*/\d])/.test(head)
    )
      report(i, "未识别 " + head);
  });
  for (const h of stack) report(h.i, "缺少 " + h.head + "-End");
  if (syntaxOnly) return errors;
  if (cloud && /Stat\.HandCount|Effect\.Energy\b/.test(s)) errors.push("此扩展只能在离线工作台使用");
  else if (s.includes("Stat.HandCount") && !handPattern.test(s)) errors.push("此写法只能保存在草稿里");
  return errors;
}
function showIssue(x) {
  if (!x) return;
  const row = x.closest(".docLine"),
    out = row?.querySelector(".inlineIssue");
  if (!out) return;
  const e = getE(x.dataset.code),
    first = issues(e)[0];
  out.textContent = first || "";
  row.classList.toggle("hasIssue", !!first);
  if (!first && /Stat\.HandCount|Effect\.Energy\b/.test(e.line))
    out.innerHTML = btn("explain", "样稿扩展 · 查看本地游戏写法", "quietLink");
}

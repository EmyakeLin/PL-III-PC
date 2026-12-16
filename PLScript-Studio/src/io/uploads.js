function parseJSON(s) {
  return JSON.parse(s.replace(/^\uFEFF/, ""), (k, v) => {
    if (["__proto__", "prototype", "constructor"].includes(k)) throw Error("不支持此字段");
    if (k === "icon_svg" && typeof v === "string" && v.trim().startsWith("<")) checkSvg(v, true);
    return v;
  });
}
function checkSvg(s, status = false) {
  if (
    typeof s !== "string" ||
    s.length > (status ? 16384 : 1024 * 1024) ||
    /<!DOCTYPE|<!ENTITY|<\?xml-stylesheet/i.test(s)
  )
    throw Error(status ? "状态 SVG 需要小于 16,384 字符且不含外部引用" : "请使用 1 MB 内的独立 SVG");
  const doc = new DOMParser().parseFromString(s, "image/svg+xml"),
    root = doc.documentElement;
  if (root.localName !== "svg" || doc.querySelector("parsererror")) throw Error("无效的 SVG 文件");
  for (let node of doc.querySelectorAll("*")) {
    if (
      !/^(svg|g|defs|path|line|polyline|polygon|rect|circle|ellipse|title|desc|text|tspan|linearGradient|radialGradient|stop|clipPath|mask|pattern|symbol|use|filter|feGaussianBlur|feOffset|feMerge|feMergeNode|metadata)$/i.test(
        node.localName,
      )
    )
      throw Error("仅支持静态 SVG，不能包含脚本、嵌入图片或外部资源");
    for (let a of node.attributes)
      if (
        /^on/i.test(a.name) ||
        (/^(href|src)$/i.test(a.localName) && !/^#[\w.-]+$/.test(a.value)) ||
        /javascript:|@import|url\s*\(\s*[^#\s]|\\|data:/i.test(a.value)
      )
        throw Error("请移除外部引用或事件");
  }
  return new XMLSerializer().serializeToString(root).replace(/\/>$/, "></svg>");
}
function chooseFile(accept, cb) {
  let f = $("asset");
  f.accept = accept;
  f.value = "";
  f.onchange = async () => {
    let file = f.files[0];
    if (!file) return;
    try {
      if (file.size > 6 * 1024 * 1024) throw Error("文件过大");
      cb(await file.text(), file.name);
    } catch (err) {
      notify("无法导入 · " + err.message.slice(0, 130));
    }
  };
  f.click();
}
function statusFile() {
  chooseFile(".json", (s, name) => {
    let obj = parseJSON(s);
    if (!structured(obj)) throw Error("请上传状态规则对象");
    let rules = obj.status_rules || {},
      rows = obj.status_entries || {};
    if (!obj.status_rules && !obj.status_entries) {
      let { name: key = name.slice(0, -5), entries = [], ...spec } = obj;
      rules = { [safeName(key)]: spec };
      if (entries.length) rows = { [key]: entries };
    }
    if (
      !structured(rules) ||
      !structured(rows) ||
      !Object.values(rules).every(structured) ||
      !Object.values(rows).every((x) => Array.isArray(x) && x.every(structured))
    )
      throw Error("请核对状态定义结构");
    let keys = [...new Set([...Object.keys(rules), ...Object.keys(rows)])];
    keys.forEach(safeName);
    if (!keys.length) throw Error("没有可导入的状态");
    let save = () => {
      change(() => {
        Object.assign(pack().status_rules, rules);
        Object.assign(pack().status_entries, rows);
      }, true);
      statuses();
      notify("已导入 " + keys.length + " 项状态");
    };
    if (keys.some((k) => statusKeys().includes(k)))
      sheet(
        "覆盖同名状态",
        note(keys.join("、")),
        () => {
          save();
          return false;
        },
        "导入",
      );
    else save();
  });
}
function uploadIcon(index) {
  const key = statusKeys()[index];
  chooseFile(".svg", (s, file) => {
    if ($("statusImage")) {
      showPendingIcon(checkSvg(s, true));
      return;
    }
    let n = safeName(key || file.slice(0, -4)),
      icon = checkSvg(s, true);
    let save = () => {
      change(() => {
        pack().status_rules[n] = { ...pack().status_rules[n], icon_svg: icon };
      }, true);
      statuses();
      notify(n + " · 已导入 SVG");
    };
    if (!key && pack().status_rules[n]?.icon_svg)
      sheet(
        "替换 " + n + " 的 SVG",
        note(file),
        () => {
          save();
          return false;
        },
        "替换",
      );
    else save();
  });
}

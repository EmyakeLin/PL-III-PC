function trial(line) {
  const vals = {},
    events = [],
    rows = [],
    s = { ...test, hp: Math.min(test.hp, actor().hp) },
    checks = [];
  let log = 0,
    previous = false,
    valid = true,
    cond = null;
  const val = (k) => {
    k = k.trim();
    if (/^(-?\d+)(\.\d+)?$/.test(k)) return +k;
    if (typeof vals[k] === "number") return vals[k];
    throw Error("这里需要数值或已赋值的 Val");
  };
  const exp = (t) => {
    const m = t.trim().match(/^([\w.-]+)\s+([-+*/])\s+([\w.-]+)$/);
    if (!m) return val(t);
    let a = val(m[1]),
      b = val(m[3]);
    let v = m[2] == "*" ? a * b : m[2] == "/" ? a / b : m[2] == "+" ? a + b : a - b;
    if (!Number.isFinite(v)) throw Error("数值不可用");
    return v;
  };
  const which = (to, fx) => {
    if (to === "@S" && (fx === "Burn" || fx === "Tremor")) return "self" + fx;
    if (fx === "Energy" && to === "@S") return "energy";
    if (to === "@T" && (fx === "Burn" || fx === "Tremor")) return fx.toLowerCase();
    return to + "." + fx;
  };
  const read = (to, field) => {
    if (field === "Status.TurnCount" && to === "@G") return s.turn;
    if (field === "Stat.Speed") return to === "@T" ? s.otherSpeed : s.speed;
    if (field.startsWith("Effect.") && effectRecord(field.slice(7)) && ["@S", "@T"].includes(to))
      return s[which(to, field.slice(7))] ?? 0;
    if (field === "Stat.HandCount" && to === "@S-P") return s.hand;
    if (field === "Stat.MaxHP" && to === "@S") return actor().hp;
    if (field === "Stat.HP") return to === "@T" ? s.enemy : s.hp;
    if (field === "[Effect.Burn + Effect.Tremor]" && ["@S", "@T"].includes(to))
      return read(to, "Effect.Burn") + read(to, "Effect.Tremor");
    throw Error("此读取需到游戏中验证");
  };
  function add(k, b, a, to = "", delayed = false) {
    if (!Number.isFinite(a)) throw Error("不是有效的数值");
    rows.push([k, b, a, to, delayed]);
    return a - b;
  }
  let pos = 0;
  try {
    if (!line.trim()) throw Error("请写入第一条命令");
    if (segments(line).length > ScriptLimits.steps) throw Error("超出单行管道容量");
    for (let seg of segments(line)) {
      pos++;
      let t = seg,
        guard = seg.split(" If "),
        m,
        ok = true,
        reply = "",
        nextBare = false;
      if (guard.length > 1) {
        t = guard[0];
        m = guard[1].match(/^([\w.-]+) (>=|<=|==|!=|>|<) ([\w.-]+)$/);
        if (!m) throw Error("此条件未在样稿内试算");
        let x = val(m[1]),
          y = val(m[3]);
        ok = { ">=": x >= y, "<=": x <= y, "==": x === y, "!=": x !== y, ">": x > y, "<": x < y }[m[2]];
        cond = ok;
        checks.push(ok);
      }
      let delayed = t.match(/ After (Turn|Duel)\s*\+(\d+)$/);
      if (delayed) t = t.slice(0, -delayed[0].length);
      function put(x, key) {
        vals[key || "Val"] = x;
        nextBare = !key;
        reply = (key || "Val") + " = " + +x.toFixed(4);
      }
      if (/^[+*/-]\s+/.test(t)) {
        if (!previous) throw Error("省略 Val 时，上一步必须产生裸数值");
        t = "Val " + t;
      }
      if ((m = t.match(/^Get (@[\w.-]+) (.+?)(?: -> (Val[\w-]*))?$/))) {
        if (ok) put(read(m[1], m[2]), m[3]);
      } else if (
        !/^(?:Min|Max|Round(?:-Up|-Down)?|Abs)\b/.test(t) &&
        (m = t.match(/^(?:Set (Val[\w-]*) = )?(-?[\w.-]+(?:\s+[-+*/]\s+[\w.-]+)?)(?: -> (Val[\w-]*))?$/))
      ) {
        if (ok) put(m[2] === "Log" ? log : exp(m[2]), m[1] || m[3]);
      } else if (
        (m = t.match(/^(Min|Max|Abs|Round|Round-Down|Round-Up)(?: (.*?))?(?: -> (Val[\w-]*))?$/))
      ) {
        let a = m[2] ? m[2].split(",").map(val) : [],
          size = ["Min", "Max"].includes(m[1]) ? 2 : 1;
        if (a.length < size) {
          if (!previous) throw Error("省略 Val 时，上一步必须产生裸数值");
          a.unshift(vals.Val);
        }
        if (a.length !== size) throw Error("参数数量不符");
        if (ok)
          put(
            {
              Min: Math.min,
              Max: Math.max,
              Abs: Math.abs,
              Round: (x) => Math.sign(x) * Math.round(Math.abs(x)),
              "Round-Up": Math.ceil,
              "Round-Down": Math.floor,
            }[m[1]](...a),
            m[3],
          );
      } else if ((m = t.match(/^Spend(:Full)? (@S|@T) Effect\.(Burn|Tremor|Energy) (.+)$/))) {
        const k = which(m[2], m[3]),
          n = m[4] === "All" ? s[k] : exp(m[4]);
        if (ok) {
          let used = m[1] && n > s[k] ? 0 : Math.min(n, s[k]);
          add(effects[m[3]], s[k], s[k] - used, m[2]);
          s[k] -= used;
          log = used;
          reply = "消耗 " + used;
        }
      } else if (
        (m = t.match(
          /^Apply (Effect\.([\p{L}_][\p{L}\w]*)|Stat\.FinalScore) ([+-])\s*(.+?) -> (@[\w-]+)$/u,
        ))
      ) {
        let [_, field, fx, sign, amt, to] = m;
        if (fx && !effectRecord(fx)) throw Error("此效果未在样稿内试算");
        let k = fx ? which(to, fx) : to + ".score",
          b = s[k] ?? 0,
          delta = exp(amt) * (sign === "-" ? -1 : 1);
        if (!Number.isInteger(delta)) throw Error("施加前需要取整");
        if (!["@S", "@T", "@D", "@C"].includes(to)) throw Error("多人或对位目标需在游戏中验证");
        let a = ok
          ? Math.min(
              fx === "Tremor" ? 20 : Infinity,
              Math.max(field.startsWith("Stat") ? -999 : 0, b + delta),
            )
          : b;
        log = add(effectRecord(fx)?.title || "最终点数", b, a, to, delayed);
        if (!delayed) s[k] = a;
        reply = (effectRecord(fx)?.title || "最终点数") + " " + (log >= 0 ? "+" : "") + log;
      } else if (
        (m = t.match(
          /^Operate (Damage(?:\.Normal|\.Pierce|\.Real|\.Concept)?|Shield(?:\.Reinforced|\.Concept)?|Heal|Draw) (.+?)(?: -> (@[\w-]+))?$/,
        ))
      ) {
        const dmg = m[1].startsWith("Damage"),
          to = m[3] || (dmg ? "@T" : "@S"),
          k =
            m[1] === "Draw"
              ? "hand"
              : m[1].startsWith("Shield")
                ? to + "." + m[1]
                : to === "@T"
                  ? "enemy"
                  : "hp",
          b = s[k] || 0,
          n = ok ? exp(m[2]) : 0;
        if (!["@S", "@T"].includes(to)) throw Error("多人目标需在游戏中验证");
        const a = Math.max(
          0,
          Math.min(m[1] === "Heal" && to === "@S" ? actor().hp : Infinity, b + (dmg ? -n : n)),
        );
        log = add(
          { hand: "手牌", shield: "护盾", hp: "生命", enemy: "生命" }[k] || acts[m[1]],
          b,
          a,
          to,
          delayed,
        );
        if (!delayed) s[k] = a;
        reply = acts[m[1]] + " " + Math.abs(log);
      } else throw Error("此节需要游戏运行时，草稿仍可编辑");
      events.push([seg, ok ? reply : "条件不成立，跳过"]);
      previous = nextBare;
    }
  } catch (err) {
    return {
      valid: false,
      error: "第 " + (pos || 1) + " 节 · " + err.message,
      events,
      rows: [],
      cond: null,
    };
  }
  return { valid, events, rows, cond };
}

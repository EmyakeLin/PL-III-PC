// One ordered history. Crossing a scope requires returning to the editor that owns the change.
export function createHistory({ depth, mergeMs }) {
  const past = [],
    future = [];
  let group = "",
    stamp = -Infinity;
  function canMove(back, scope) {
    const row = (back ? past : future).at(-1);
    return !!row && row.scope === scope;
  }
  function remember(snapshot, scope, key = "", time = Date.now()) {
    if (!key || key !== group || time - stamp > mergeMs || past.at(-1)?.scope !== scope) {
      past.push({ scope, value: snapshot() });
      if (past.length > depth) past.shift();
    }
    future.length = 0;
    group = key;
    stamp = time;
  }
  function move(back, scope, snapshot) {
    if (!canMove(back, scope)) return;
    const from = back ? past : future,
      to = back ? future : past;
    to.push({ scope, value: snapshot() });
    group = "";
    return from.pop().value;
  }
  return Object.freeze({
    canMove,
    remember,
    move,
    breakGroup() {
      group = "";
    },
  });
}

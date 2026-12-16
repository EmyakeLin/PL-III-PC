function layoutTabs() {
  if (variant !== "C") return;
  for (const [bar, obj] of [
    [q(".flowDesk .slots"), skillNow()],
    [q(".flowDesk .rules"), place()],
  ]) {
    if (!bar) continue;
    const visible = q(".focus,.active", bar);
    const state = stripPositions.get(obj) || {};
    bar.scrollLeft = state[bar.className] || 0;
    if (visible) {
      const bounds = bar.getBoundingClientRect(),
        box = visible.getBoundingClientRect(),
        plus = q(".plus,[data-do=add]", bar);
      const right = bounds.right - (plus?.offsetWidth || 0) - 7;
      if (box.right > right) bar.scrollLeft += box.right - right;
      else if (box.left < bounds.left + 3) bar.scrollLeft += box.left - bounds.left - 3;
    }
    bar.onscroll = () => {
      if (!bar.isConnected) return;
      const memo = stripPositions.get(obj) || {};
      memo[bar.className] = bar.scrollLeft;
      stripPositions.set(obj, memo);
    };
  }
  rememberRule();
}

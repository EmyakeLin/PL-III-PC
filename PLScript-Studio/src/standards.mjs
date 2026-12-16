// View names and capabilities are declared once. A role is never a field on a skill.
export const Views = Object.freeze({
  A: Object.freeze({ label: "整张技能", scope: "skill", renderer: "skill", multi: false }),
  B: Object.freeze({ label: "批量编辑", scope: "selection", renderer: "batch", multi: true }),
  C: Object.freeze({ label: "管道编辑", scope: "entry", renderer: "pipeline", multi: false }),
});
export const ScriptLimits = Object.freeze({ length: 8192, steps: 512, description: 2400 });
export const HistoryLimits = Object.freeze({ depth: 65, mergeMs: 850 });
export const ViewLabels = Object.freeze(
  Object.fromEntries(Object.entries(Views).map(([id, view]) => [id, view.label])),
);
export const ProfilePolicy = (() => {
  const allowed = new Set([
    "profileUndo",
    "profileRedo",
    "newActor",
    "createRank",
    "cloneActor",
    "removeActor",
    "roleRank",
    "roleArt",
    "clearRoleArt",
    "rankConfirm",
  ]);
  const obsolete = new Set(["actorMenu", "rank", "rankSet", "sprite", "spritePick", "removeSprite"]);
  const protectedFields = new Set(["name", "title", "hp", "rank", "sprite"]);
  function command(action, key, inProfile) {
    if (allowed.has(action)) return inProfile ? "profile" : "blocked";
    if (obsolete.has(action) || (["edit", "step"].includes(action) && protectedFields.has(key)))
      return "blocked";
    return "studio";
  }
  return Object.freeze({ command, isProfileField: (key) => protectedFields.has(key) });
})();
export function entryAddress(a, k, d, e) {
  return [a, k, d, e].join(":");
}
export function parseAddress(addr) {
  return addr.split(":").map(Number);
}
// Pack index 0 is the faction page. Each status owns its own page after it.
export function packPages(p) {
  return [p.team, ...(p.effects || [])];
}
export function pageAt(p, a, k) {
  return a < 0 ? packPages(p)[k] : p.actors[a]?.pages[k];
}
export function lookupEntry(p, addr) {
  const [a, k, d, e] = parseAddress(addr);
  const sk = pageAt(p,a,k);
  return (d < 0 ? sk : sk.dice[d]).entries[e];
}
export function checkScope(owner, current, modalOpen, inert) {
  return Boolean(owner && owner.pack === current && modalOpen && inert);
}

// Only navigation changes the reading position. A surviving control has priority
// over the old scroll offset, including when a toolbar above the desk wraps.
export function readingPosition(saved, currentTop, clientY) {
  if (!Number.isFinite(clientY) || !Number.isFinite(saved.clientY)) return saved.top;
  return Math.max(0, currentTop + clientY - saved.clientY);
}
export function reserveHeight(wanted, naturalLimit) {
  return wanted <= 0 ? 0 : Math.max(0, Math.ceil(wanted - naturalLimit));
}

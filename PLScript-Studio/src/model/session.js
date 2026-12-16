let packs = [cloud ? makePack("") : sample()],
  sel = { p: 0, a: cloud ? 0 : 2, k: cloud ? 0 : 3, d: -1, e: 0 },
  dirty = false;
const revisions = createHistory(HistoryLimits);
let testing = false;
const test = {
  hand: 3,
  energy: 0,
  hp: 14,
  burn: 10,
  tremor: 5,
  selfBurn: 0,
  selfTremor: 0,
  enemy: 24,
  turn: 1,
  speed: 3,
  otherSpeed: 2,
};
const variantNames = ViewLabels;
let variant = new URL(location.href).searchParams.get("variant")?.toUpperCase();
if (!Object.hasOwn(Views, variant)) variant = "C";
const pack = () => packs[sel.p],
  actor = () => pack().actors[Math.max(sel.a, 0)] || { name: pack().name, rank: 0, hp: 12, pages: [] },
  faction = () => sel.a === -1,
  skillNow = () => pageAt(pack(),sel.a,sel.k),
  effectPage = () => faction() && sel.k > 0,
  scopeTitle = () => effectPage() ? "状态效果" : faction() ? "阵营被动" : actor().name,
  place = () => (sel.d < 0 ? skillNow() : skillNow().dice[sel.d]),
  current = () => place()?.entries[sel.e],
  active = () => !skillNow().passive;
const state = () => JSON.stringify([packs, sel]);
function remember(group = "") {
  revisions.remember(state, inRoleScope(), group);
  dirty = true;
  histButtons();
}
function change(fn, hold) {
  const previous = skillNow();
  remember();
  fn();
  render(hold ?? previous === skillNow());
}
function step(back) {
  const focus = editorLocation(),
    tabs = opened.map((t) => [
      allPages()
        .find(([s]) => s === t.page)
        ?.slice(1),
      t,
    ]);
  const roleUndo = inRoleScope(),
    saved = revisions.move(back, roleUndo, state);
  if (!saved) return;
  const oldP = sel.p;
  [packs, sel] = JSON.parse(saved);
  if (oldP === sel.p)
    opened = tabs.flatMap(([pair, t]) => {
      if (!pair) return [];
      const [a, k] = pair,
        s = pageAt(pack(),a,k);
      if (!s || s.id !== t.page.id) return [];
      const d = s.dice[t.d] ? t.d : -1;
      return [
        {
          ...t,
          pack: pack(),
          page: s,
          d,
          e: Math.max(0, Math.min(t.e, (d < 0 ? s : s.dice[d]).entries.length - 1)),
        },
      ];
    });
  revisions.breakGroup();
  dirty = true;
  closeAll();
  render(true);
  restoreEditor(focus);
  if (roleUndo) roleDesk();
}
function go(a, k = 0, d, e = 0) {
  wideFlow = false;
  if (faction() || pack().actors[sel.a]?.pages?.[sel.k]) rememberPos();
  const same = a === sel.a && k === sel.k && variant !== "B";
  testing = false;
  closeAll();
  sel.a = a;
  sel.k = k;
  sel.d = d ?? (active() && !skillNow().entries.length && skillNow().dice?.length ? 0 : -1);
  sel.e = e;
  revisions.breakGroup();
  render(same);
}
function variantGo(id) {
  let old = variant;
  variant = id;
  let u = new URL(location.href);
  u.searchParams.set("variant", id);
  try {
    history.replaceState(null, "", u);
  } catch {}
  closeAll();
  render();
  if (variant === "B") q(".mx.active")?.scrollIntoView({ block: "nearest" });
  if (old !== id && !motion.matches)
    $("main").animate([{ opacity: 0.8 }, { opacity: 1 }], { duration: 115 });
}
let wrapSource = true,
  pipeVisible = false,
  showPoints = false,
  showSubject = false;
Object.assign(T, {
  on_clash_draw: "拼点打平时",
  before_turn_start: "回合开始前",
  after_turn_start: "回合开始后",
  before_turn_end: "回合结束前",
  on_turn_end: "回合结束时",
  after_turn_end: "回合结束后",
  before_duel_start: "交锋开始前",
  after_duel_end: "交锋结束后",
  before_clash_win: "拼点胜利前",
  after_clash_win: "拼点胜利后",
  before_clash_lose: "拼点失败前",
  after_clash_lose: "拼点失败后",
  before_clash_draw: "拼点打平前",
  after_clash_draw: "拼点打平后",
  before_dice_clash: "拼点前",
  on_dice_clash: "拼点时",
  after_dice_clash: "拼点后",
  before_place: "置入前",
  on_place: "置入时",
  after_place: "置入后",
  before_reveal: "开牌前",
  after_reveal: "开牌后",
  near_before_reveal: "即将开牌时",
  after_duel_start: "交锋开始后",
  before_duel_end: "交锋结束前",
  on_before_reveal_phase_start: "开牌前阶段开始时",
  after_before_reveal_phase_start: "开牌前阶段开始后",
  before_before_reveal_phase_end: "开牌前阶段结束前",
  on_before_reveal_phase_end: "开牌前阶段结束时",
  after_before_reveal_phase_end: "开牌前阶段结束后",
});

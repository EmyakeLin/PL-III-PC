"""Observation fixtures for Studio. Only local dummy characters can be selected."""
from models.card import Card
from models.opcode import OpCode
from entry.entry import TriggerType
from pipeline import timings


class Scene:
    def __init__(self, spec, inputs, whole_die):
        self.whole_die = whole_die
        self.subject = spec.get("subject", "owner")
        self.mode = inputs.get("origin", "auto")
        if self.mode not in ("auto", "self", "other", "ally", "same", "none"):
            raise ValueError("请从试算中的来源选项选择角色。")
        # Use the linked body, including Run and Choose definitions. Ordinary
        # legacy trials keep their existing fields unless a scene is requested.
        operation = str(spec.get("operation", {}))
        self.active = not whole_die and not spec.get("studio_stack") and (
            self.mode != "auto" or "@F" in operation or "Status.Source" in operation
            or (spec.get("trigger") == "AFTER RESOLVE_HIT" and self.subject not in ("source", "owner")))
        self.group = self.active and "@F-A" in operation
        self.automatic = self.mode == "auto"
        self.report = []
        if not self.active:
            return
        name = spec["trigger"]
        self.hit = name == "AFTER RESOLVE_HIT"
        self.pipeline = timings.pipeline_triggers().get(name)
        # Only assign an automatic role when the fixture actually supplies one.
        if self.automatic:
            if self.hit or self.pipeline in ("card", "die"):
                if self.subject in ("any", "ally"):
                    self.mode = "ally"
                elif self.subject in ("target", "enemy"):
                    self.mode = "other"
                else:
                    self.mode = "self"
            elif name.endswith(" PAY_COST"):
                self.mode = "self"
            else:
                self.mode = "none"
        if self.hit and (self.mode == "none" or inputs.get("noTarget")):
            raise ValueError("真实命中需要来源和目标。无来源可选战斗开始时。")

    def rosters(self, dummy):
        own, other = [dummy("自己", "self")], [dummy("目标", "target")]
        if self.active:
            if self.mode == "ally" or self.group:
                own.append(dummy("友方", "source"))
            if self.group and self.mode in ("other", "same"):
                other.append(dummy("对方队友", "mate"))
        return [own, other]

    def arrange(self, ctx, entry, a, b, fields, n):
        self.owner = a
        self.people = [("自身", a), ("目标", b)]
        if not self.active:
            return
        p, q = a.player, b.player
        if len(p.characters) > 1:
            self.people.append(("友方", p.characters[1]))
        if len(q.characters) > 1:
            self.people.append(("对方队友", q.characters[1]))
        if self.subject == "target":
            target = a
        elif self.mode == "other":
            target = a
        else:
            target = b
        if n("noTarget"):
            target = None
        source = {"self": a, "other": b, "none": None, "ally": p.characters[-1], "same": target}[self.mode]
        if entry.trigger in (timings.ON_BATTLE_START, timings.ON_HAND_CHANGED, timings.ON_TURN_PREPARED):
            if source is not None:
                raise ValueError("此原生事件没有来源角色。请选择自动或无来源。")
            target = None
        if entry.trigger == OpCode.PAY_COST and source is not a:
            raise ValueError("费用试算使用当前技能，来源为使用技能的角色。")
        if self.mode == "none" and entry.trigger_type == TriggerType.PIPELINE:
            target = None
        if self.mode == "other":
            self.people[1] = ("对方", b)
        if source is not None and source.player is q:
            hand = n("sourceHand", 3)
            if hand > 64:
                raise ValueError("试算手牌数需要在 0 至 64 之间。")
            for _ in range(hand):
                q.cardspace.hand.content.append(Card(q, dict(id="hand",name="试算",cost=1,dice=[]), b))
        if source is not None and source is not a:
            card = Card(source.player, dict(id="incoming",name="试算",cost=1,
                        dice=[dict(type="slash",level=3,entries=[])]), source)
            fields.update(card=card, die=card.get_current_die(ctx.game),
                          opponent_card=fields["card"], opponent_die=fields["die"])
        if source is None:
            fields.update(card=None, die=None, opponent_card=None, opponent_die=None)
        fields.update(source=source, target=target, side=source.player.side if source else None)
        labels = {person: label for label, person in self.people}
        self.report.append(f"@S 自身 · @F {labels.get(source, '无')} · @T {labels.get(target, '无')}")
        if self.mode == "none" and self.automatic:
            self.report.append("本场景未提供来源角色，@F-P 为空，@F-A 为空名单。")

    def dispatch(self, ctx, entry, fields):
        """Real hit or pipeline dispatch. Other single-opcode trials use the existing pending frame."""
        if not self.active:
            return False
        if self.hit or entry.trigger_type == TriggerType.PIPELINE:
            ctx.entries.append(entry)
            try:
                if self.hit:
                    ctx.resolve_hit(fields["die"], fields["target"])
                elif entry.trigger == timings.ON_BATTLE_START:
                    ctx.dispatch_pipeline(entry.trigger, source=None, target=None, side=None)
                elif entry.trigger == timings.ON_TURN_PREPARED:
                    ctx.dispatch_pipeline(entry.trigger, turn_number=ctx.game.turn_number)
                elif entry.trigger == timings.ON_HAND_CHANGED:
                    player = self.owner.player
                    card = Card(player, dict(id="draw",name="试算",cost=1,dice=[]), player.characters[0])
                    player.cardspace.hand.add_card(card)
                else:
                    ctx.dispatch_pipeline(entry.trigger, **{k:v for k,v in fields.items() if k != "node_id"})
                if not ctx.studio_trace:
                    self.report.append("当前场景没有执行此词条，请核对时机和主体。")
            finally:
                if entry in ctx.entries:
                    ctx.entries.remove(entry)
            return True
        return False

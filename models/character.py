import random
from collections import ChainMap, Counter
from decimal import Decimal
from enum import Enum, auto
from typing import TYPE_CHECKING

from entry.authority import HIGHEST, NORMAL
from loader import require_status_id, validate_effect_declarations
from models.card import Card
from models.dice import Dice, DiceLevel, dice_value_range
from models.observations import balances, fact, observable, own_only
from models.opcode import OpCode
from models.values import ValueBounds
from pipeline import timings

if TYPE_CHECKING:
    from numbers import Number as number

    from game import Game
    from models.die_response import DieResponse
    from models.observations import Balance, TurnMemory
    from player.player import Player


class CharacterRank(Enum):
    NORMAL = auto()
    ELITE = auto()
    BOSS = auto()
    EMPOWERED_BOSS = auto()
    EXTREME = auto()


@observable
class SpeedDie(Dice):
    """An initiative die uses the same level ladder as combat dice."""
    owner: "Character"
    character: "Character"


    def __init__(self, owner, high):
        grade = next((level for level, bounds in dice_value_range.items() if bounds[1] >= high), DiceLevel.D20)
        super().__init__({"type": "blank", "level": grade.value, "roll_max": high}, owner.game)
        self.owner = self.character = owner


RANK_DUEL_MAP = dict(zip(CharacterRank, (1, 2, 3, 4, 5)))
RANK_SKILL_COUNT = dict(zip(CharacterRank, (3, 5, 7, 11, 15)))
SHIELD_FIELDS = {
    "normal": "shield", "shield": "shield", "护盾": "shield", "普通护盾": "shield",
    "reinforced": "reinforced_shield", "强化护盾": "reinforced_shield",
    "concept": "concept_shield", "概念护盾": "concept_shield",
}
DAMAGE_GRADES = {
    "normal": "normal", "普通": "normal", "普通伤害": "normal",
    "pierce": "pierce", "piercing": "pierce", "armor_piercing": "pierce", "穿甲": "pierce",
    "concept": "concept", "super_armor_piercing": "concept", "超穿甲": "concept",
}


def _public_amount(value):
    """Keep whole amounts integral in public snapshots and receipts."""
    return int(value) if value == int(value) else float(value)


@observable
class Character:
    game: "Game"
    player: "Player"
    id: str
    rules_id: str
    name: str
    faction: str
    rank: str
    turn_duel_bonus: int
    next_turn_duels: int
    speed: int
    original_max_hp: int
    max_lightcore_hp: int
    lightcore_hp: int
    used_duels: int
    independent_cost: int
    used_independent_cost: int
    turn_cost_adjustment: int
    shield: int
    reinforced_shield: int
    concept_shield: int
    is_alive: bool
    reserved_dice: "list[DieResponse]"

    @own_only
    def skill_cards(self) -> "list[Card]":
        return tuple(self.skills)

    turn_state: "TurnMemory"

    @fact
    def hand_plays(self) -> int:
        return self.game.turn_history.hand_plays.get(self, 0)

    @fact
    def previous_hand_plays(self) -> int:
        return self.game.turn_history.previous_hand_plays.get(self, 0)

    @fact
    def remaining_duels(self) -> int:
        return max(0, self.max_duels - self.used_duels)

    @fact
    def effects(self) -> "list[Balance]":
        return balances(self.statuses)

    @fact
    def personal_effects(self) -> "list[Balance]":
        return balances(self.personal_statuses)

    @fact
    def overflow(self) -> "list[Balance]":
        return balances(self.status_overflow)

    @fact
    def abilities(self) -> "list[Balance]":
        return balances(self.ability_effects)

    @fact
    def resident_effects(self) -> "list[str]":
        return tuple(sorted(self.resident_statuses))

    @fact
    def activating_effects(self) -> "list[str]":
        return tuple(sorted(self.activating_statuses))

    @fact
    def active_effects(self) -> "list[str]":
        return tuple(sorted(self.active_statuses))

    @fact
    def round_trigger_count(self, key: str) -> int:
        return self.round_triggers.get(key, 0)

    @fact
    def round_triggers_used(self) -> "list[Balance]":
        return balances(self.round_triggers)

    @fact
    def ability_use_count(self, name: str) -> int:
        return self.game.special.ability_uses.get((self, name), 0)

    @fact
    def skill_use_count(self, card: Card) -> int:
        return self.game.turn_history.skill_uses.get((self, card.id), 0)

    @fact
    def clash_count(self, outcome: str) -> int:
        return self.game.turn_history.clash_count(self, outcome)

    def __init__(self, data, player):
        validate_effect_declarations(data)
        self.player = player
        self.game = getattr(player, "game", None)
        self.data = data
        self.faction = data.get("faction", "")
        self.id = data["id"]
        self.rules_id = data.get("rules_id", self.id)
        self.name = data["name"]
        self.rank = CharacterRank[data["rank"]]
        self.turn_duel_bonus = 0
        self.next_turn_duels = 0
        self.speed = 0
        self.original_max_hp = data["max_hp"]
        self._base_max_hp = self.original_max_hp
        self._status_max_hp_delta = 0
        self.max_lightcore_hp = self.initial_lightcore_max(self.original_max_hp)
        self.lightcore_hp = self.max_lightcore_hp
        self.passive_skill_data = data.get("passive_skills", [])
        self.passive_skills = self.passive_skill_data
        self.skill_data = data["skills"]
        self.skills = []
        self.conditional_cards = []
        self.hp = self.max_hp
        self.is_alive = True
        self.used_duels = 0
        self.reset_shields()
        self.independent_cost = 0
        self.used_independent_cost = 0
        self.turn_cost_adjustment = 0
        self.team_statuses = getattr(player, "team_statuses", {})
        self.statuses = ChainMap({}, self.team_statuses)
        self.ability_effects = {}
        self.reserved_dice = []
        self.rule_state = {}
        self.turn_state = {}
        self.status_overflow = {}
        # While a source supplies stacks, keep the ordinary stacks independently
        # so expiring the turn or removing the source only removes its own part.
        self._ordinary_stacks = {}
        self._sustained_stacks = {}
        self._sustained_sources = {}
        self._status_listeners = {}
        self.resident_statuses = frozenset(data.get("resident_statuses", ()))
        self.activating_statuses = set()
        self.active_statuses = set()
        self.round_triggers = Counter()
        if self.game:
            self._effect_context = self.game.context
            self.game.status_entries.update(data.get("status_entries", {}))
            self.game.status_rules.update(data.get("status_rules", {}))
            self.game.context.register_status_programs(data.get("status_rules", {}))
            self.game.ability_rules.update(data.get("ability_rules", {}))
            self.game.context.register_status_programs(data.get("ability_rules", {}))
            self.game.turn_end_statuses.update(data.get("turn_end_statuses", ()))
            self.game.context.register_entries(self, self.passive_skill_data)
            player.register_faction_passives(self)
        else:
            from context.context import Context
            from loader import base_effects

            shared = base_effects()
            self._effect_context = Context()
            self._standalone_status_rules = {**shared.status_rules, **data.get("status_rules", {})}
            self._standalone_status_entries = {**shared.status_entries, **data.get("status_entries", {})}
            self._standalone_ability_rules = {**shared.ability_rules, **data.get("ability_rules", {})}
        for name in self.resident_statuses:
            self._set_status(name, 0, 0, notify=False)

    @property
    @fact
    def won_clash_this_turn(self) -> "bool":
        return self.game is not None and self.game.turn_history.clash_count(self, "win") > 0

    @property
    @fact
    def hp(self) -> "int":
        return int(self._hp)

    @hp.setter
    def hp(self, value):
        self._hp = max(Decimal(0), Decimal(str(value)))

    @property
    @fact
    def exact_hp(self) -> "Decimal":
        return self._hp

    def _deduct_hp(self, amount):
        lost = min(self._hp, Decimal(str(amount)))
        self._hp -= lost
        return _public_amount(lost)

    @property
    @fact
    def max_hp(self) -> "int":
        return max(0, self._base_max_hp + self._status_max_hp_delta)

    @max_hp.setter
    def max_hp(self, value):
        self._base_max_hp = value - self._status_max_hp_delta

    @property
    @fact
    def max_duels(self) -> "int":
        return max(self.data.get("min_max_duels", 0), self.base_duels(self.data) + self.turn_duel_bonus)

    @property
    @fact
    def combat_name(self) -> "str":
        if self.game and any(c is not self and c.name == self.name
                             for player in self.game.players for c in player.characters):
            return f"{self.player.name}的{self.name}"
        return self.name

    @staticmethod
    def initial_lightcore_max(original_max_hp):
        return ((original_max_hp + 2) // 3) * 4 + 4

    @staticmethod
    def base_duels(data):
        return data.get("base_max_duels", RANK_DUEL_MAP[CharacterRank[data["rank"]]])

    @property
    @fact
    def available_cost(self) -> "int":
        return self.independent_cost + self.turn_cost_adjustment - self.used_independent_cost

    @property
    def personal_statuses(self):
        """Ordinary personal stacks exclude team pools and sustained contributions."""
        return {name: amount for name in self.statuses.maps[0]
                if (amount := self._ordinary_status(name)) > 0}

    def restore_personal_stacks(self, name, amount):
        if self.status_rules.get(name, {}).get("pool") == "team" or name in self.ability_rules:
            return
        if type(amount) is not int or amount < 0:
            raise ValueError("回退后的个人状态层数须为非负整数")
        return self._set_status(name, amount, self._sustained_stacks.get(name, 0),
                                notify=False, restoring=True)

    def record(self, kind, **fields):
        self._effect_context.record(kind, side=self.player.side, character_id=self.id,
                                    character_name=self.name, **fields)

    def roll_speed(self):
        low, high = self.data.get("speed_die", (1, 4))
        die = SpeedDie(self, high)
        ctx = self.game.context
        minimum = ValueBounds()
        ctx.dispatch_pipeline(timings.BEFORE_SPEED_ROLL, source=self, side=self.player.side, die=die,
                              value_ref=minimum, printed_min=low, roll_kind="speed")
        high = die.roll_max
        low = min(high, max(1, minimum.apply(low)))
        with ctx.binding(roll_kind="speed", clash_roll=False):
            rolled = ctx.eval_block([low, high, 0, die, OpCode.ROLL])
        raw = min(high, max(low, die.value)) if rolled is not None else 0
        self.speed = raw + self.status_modifier("speed")
        self.record("initiative_die", raw=raw, speed=self.speed, modifiers=dict(self.statuses))
        return self.speed

    @fact
    def status_modifier(self, value: str) -> "number":
        """Read continuous per-stack adjustments without triggering effects in a preview."""
        rules = self.status_rules
        contributions = (count * rules.get(name, {}).get("per_stack", {}).get(value, 0)
                         for name, count in self.statuses.items())
        if value == "final_score" and self.turn_state.get("suppress_dice_increases"):
            return sum(min(0, n) for n in contributions)
        return sum(contributions)

    def init_cards(self):
        self.skills = [Card(self.player, skill, self) for skill in self.skill_data]

    def setup_deck(self):
        for card in self.skills:
            zone = self.player.cardspace.out_of_combat if card.out_of_combat else card.home_deck
            zone.add_card(card)

    def reset_shields(self):
        self.shield = self.reinforced_shield = self.concept_shield = 0

    def combat_summary(self):
        parts = [f"{self.name}　生命 {self.hp}/{self.max_hp}", f"完整度 {self.lightcore_hp}/{self.max_lightcore_hp}"]
        for label, value in (("护盾", self.shield), ("强化护盾", self.reinforced_shield),
                             ("概念护盾", self.concept_shield)):
            if value:
                parts.append(f"{label} {value}")
        for key, value in self.statuses.items():
            if key in self.team_statuses:
                continue
            rule = self.status_rules.get(key, {})
            label = rule.get("display_name", key)
            if key in self.active_statuses:
                label = rule.get("active_label", label)
            parts.append(f"{label} {value}")
        for name, amount in self.status_overflow.items():
            threshold = self.status_rules.get(name, {}).get("overflow_threshold")
            balance = str(amount) if threshold is None else f"{amount}/{threshold}"
            parts.append(f"{self.status_rules.get(name, {}).get('display_name', name)}溢出 {balance}")
        parts.extend(f"能力 {self.ability_rules.get(k, {}).get('display_name', k)} {count}次" for k, count in self.ability_effects.items())
        parts.extend(f"迎击「{reply.template.card.name}」第{reply.template.position}骰 ×{reply.remaining}"
                     for reply in self.reserved_dice)
        return " · ".join(parts)

    @fact
    def available_die_responses(self, trigger: str, turn_number: int) -> "list[DieResponse]":
        return [reply for reply in self.reserved_dice if reply.available(trigger, turn_number)]

    def expire_die_responses(self, finished_turn):
        self.reserved_dice[:] = [reply for reply in self.reserved_dice
                                 if reply.through_turn is None or reply.through_turn > finished_turn]

    def add_shield(self, kind, amount):
        field = SHIELD_FIELDS[kind]
        previous = getattr(self, field)
        value = max(0, previous + int(amount))
        setattr(self, field, value)
        if value != previous:
            self.record("shield_balance", field=field, before=previous, after=value)
        return value

    @property
    def ability_rules(self):
        return self.game.ability_rules if self.game else self._standalone_ability_rules

    def add_ability_effect(self, name, amount):
        return self._effect_context.eval_block([self, name, amount, OpCode.ABILITY_EFFECT])

    def apply_ability_delta(self, name, amount):
        if name not in self.ability_rules or not self.is_alive:
            return 0
        remaining = max(0, self.ability_effects.get(name, 0) + amount)
        if remaining:
            self.ability_effects[name] = remaining
        else:
            self.ability_effects.pop(name, None)
        return remaining

    @fact
    def ability_permission(self, permission: str) -> str:
        return next((name for name in self.ability_effects
                     if self.ability_rules[name].get("permission") == permission
                     or permission in self.ability_rules[name].get("permissions", ())), None)

    def spend_ability_effect(self, name, amount=1):
        ctx = self._effect_context
        ctx.stack.extend((self, name, amount))
        return bool(ctx.execute_op(OpCode.SPEND_ABILITY_EFFECT, require_full=True, result_field="paid_in_full"))

    def expire_turn_abilities(self):
        for name in tuple(self.ability_effects):
            if name in self.ability_effects and self.ability_rules[name].get("turn_end"):
                count = self.ability_effects.pop(name)
                self._effect_context.dispatch_pipeline(timings.ON_ABILITY_EXPIRED, source=self, target=self,
                                                       side=self.player.side, ability=name, status=None, amount=count)

    def action_specs(self):
        yield from self.data.get("actions", ())
        for name in self.ability_effects:
            action = self.ability_rules[name].get("action")
            if action:
                yield action

    def add_status(self, name, amount):
        """Apply a status through the same listeners as a card or delayed effect."""
        return self._effect_context.eval_block([self, name, amount, OpCode.STATUS])

    @property
    def status_rules(self):
        return self.game.status_rules if self.game else self._standalone_status_rules

    @fact
    def status_cap(self, name: str) -> int:
        global_cap = self.status_rules.get(name, {}).get("cap")
        personal = self.data.get("resource_rules", {}).get("caps", {}).get(name)
        if global_cap is None:
            return personal
        return min(global_cap, personal) if personal is not None else global_cap

    def status_holder_name(self, name):
        return self.player.name if self.status_rules.get(name, {}).get("pool") == "team" else self.combat_name

    def _ordinary_status(self, name):
        return self._ordinary_stacks.get(name, self.statuses.get(name, 0))

    @fact
    def spendable_status(self, name: str) -> int:
        return 0 if self.status_rules.get(name, {}).get("permanent") else self._ordinary_status(name)

    def set_sustained_stacks(self, name, source, amount):
        """Set one source's contribution to a personal status, preserving all other stacks."""
        require_status_id(self.status_rules, name)
        if type(amount) is not int or amount < 0:
            raise ValueError("常驻层数须为非负整数")
        if not isinstance(source, str) or not source:
            raise ValueError("常驻层数需要来源名称")
        if self.status_rules.get(name, {}).get("pool") == "team" or name in self.ability_rules:
            raise ValueError("常驻层数需要个人状态")
        key = (name, source)
        previous = self._sustained_sources.get(key, 0)
        if previous == amount:
            return self.statuses.get(name, 0)
        if amount:
            self._sustained_sources[key] = amount
        else:
            self._sustained_sources.pop(key)
        total = self._sustained_stacks.get(name, 0) + amount - previous
        return self._set_status(name, self._ordinary_status(name), total)

    @fact
    def skill_restricted(self, card: Card) -> bool:
        from entry.play_conditions import denies_skill_use
        return not card.ignore_conditions and (not card.meets_use_requirements() or denies_skill_use(self, card))

    def apply_status_delta(self, name, amount, *, notify=True, defer_effects=False):
        """Commit a resolved STATUS or SPEND_STATUS and bind entries to its holder."""
        if not self.is_alive or name in self.ability_rules:
            return 0
        rule = self.status_rules.get(name, {})
        required = rule.get("requires_status")
        if required and not self.statuses.get(required) and not defer_effects:
            return 0
        amount = int(amount)
        if amount < 0 and rule.get("permanent"):
            return self.statuses.get(name, 0)
        cap = self.status_cap(name)
        if amount > 0 and cap is not None:
            accepted = min(amount, max(0, cap - self.statuses.get(name, 0)))
            if accepted < amount and rule.get("track_overflow"):
                self.status_overflow[name] = self.status_overflow.get(name, 0) + amount - accepted
            amount = accepted
        return self._set_status(name, max(0, self._ordinary_status(name) + amount),
                                self._sustained_stacks.get(name, 0), notify=notify, defer_effects=defer_effects)

    def _set_status(self, name, ordinary, sustained, *, notify=True, defer_effects=False, restoring=False):
        require_status_id(self.status_rules, name)
        previous = self.statuses.get(name, 0)
        balances = self.team_statuses if self.status_rules.get(name, {}).get("pool") == "team" else self.statuses
        if sustained:
            self._ordinary_stacks[name] = ordinary
            self._sustained_stacks[name] = sustained
        else:
            self._ordinary_stacks.pop(name, None)
            self._sustained_stacks.pop(name, None)
        cap = self.status_cap(name)
        value = ordinary + sustained if cap is None else min(cap, ordinary + sustained)
        if value or name in self.resident_statuses:
            balances[name] = value
            definitions = self.game.status_entries if self.game else self._standalone_status_entries
            if name not in self._status_listeners and name in definitions:
                listeners = self._effect_context.register_entries(
                    self, definitions[name], shared_rule=not self.status_rules[name].get("studio_pack"))
                for listener in listeners:
                    listener.origin, listener.status_name = "status", name
                self._status_listeners[name] = listeners
        else:
            balances.pop(name, None)
            listeners = self._status_listeners.pop(name, ())
            if listeners:
                entries = self._effect_context.entries
                entries[:] = [entry for entry in entries if entry not in listeners]
        threshold = self.status_rules.get(name, {}).get("active_from")
        if threshold is not None and value >= threshold:
            self.active_statuses.add(name)
        elif not value:
            self.active_statuses.discard(name)
        if not defer_effects:
            self.finish_status_change(name, previous, value, notify=notify, restoring=restoring)
        return value

    def finish_status_change(self, name, previous, value, *, notify=True, restoring=False):
        """Resolve dependent statuses and notify listeners after committing the new balance."""
        cap_delta = (value - previous) * self.status_rules.get(name, {}).get("max_hp_per_stack", 0)
        if cap_delta:
            self._status_max_hp_delta += cap_delta
            self.hp = min(self._hp, self.max_hp)
            self.check_death()
        if previous != value:
            for card in self.conditional_cards:
                if card.printed_data["form_when"]["status"] == name:
                    card.refresh_status_form()
        sustain_from = self.status_rules.get(name, {}).get("sustain_from", 1)
        if (previous >= sustain_from) != (value >= sustain_from):
            for other, count in self.status_rules.get(name, {}).get("sustain", {}).items():
                grants = self._sustained_stacks.get(other, 0) + (count if value >= sustain_from else -count)
                self._set_status(other, self._ordinary_status(other), grants,
                                 notify=not restoring, restoring=restoring)
        if previous and not value:
            for other, rule in self.status_rules.items():
                if rule.get("requires_status") == name and self.statuses.get(other):
                    if restoring:
                        self.restore_personal_stacks(other, 0)
                    else:
                        self.clear_status(other)
        if notify:
            self.notify_status_change(name, previous, value)

    def notify_status_change(self, name, previous, current):
        if previous != current:
            self.record("status_balance", status=name, before=previous, after=current,
                        active=name in self.active_statuses)
            duel = self.game.resolving_duel if self.game is not None else None
            if duel is not None and current < previous:
                key = self.player.side, name
                duel.status_lost[key] = duel.status_lost.get(key, 0) + previous - current
            self._status_event(timings.ON_STATUS_CHANGED, status=name, previous_stacks=previous,
                               current_stacks=current, actual_delta=current - previous)

    def clear_status(self, name):
        """Expire ordinary stacks; ongoing contributions live as long as their sources."""
        if not self.status_rules.get(name, {}).get("permanent"):
            self._set_status(name, 0, self._sustained_stacks.get(name, 0))

    def begin_dice_round(self):
        # An interrupt retains the outer round's counter until it resumes.
        self.round_triggers = Counter()

    def _status_event(self, event, **fields):
        if self.is_alive:
            self._effect_context.dispatch_pipeline(event, source=self, target=self, side=getattr(self.player, "side", None),
                                                   damage_part=False, hit_modifiers=(), **fields)

    def on_duel_start(self):
        self._status_event(timings.ON_CHARACTER_DUEL_START)

    def after_damage_part(self):
        self._status_event(timings.AFTER_DAMAGE_PART)

    def _roll_status_check(self, event):
        """A status pack defines the die and the consequences of checking its stacks."""
        from entry.entry import Entry

        if not self.is_alive:
            return False
        succeeded = False
        for name, rule in tuple(self.status_rules.items()):
            if not self.is_alive or self.game is not None and self.game.is_over:
                break
            check = rule.get("check")
            if not check or check["event"] != event:
                continue
            stacks = self.statuses.get(name, 0)
            if not stacks and "failure" not in check:
                continue
            roll = getattr(self.game, "rng", random).randint(1, check["sides"])
            passed = roll <= stacks
            outcome = check.get("success" if passed else "failure")
            if outcome:
                entry = Entry.from_spec(self, {"trigger": event, "operation": outcome, "origin": "status"})
                with self._effect_context.binding(source=self, target=self, damage_part=False):
                    self._effect_context._invoke(entry)
            self.record("status_check", check=event, status=name, roll=roll, sides=check["sides"],
                        before=stacks, after=self.statuses.get(name, 0), passed=passed)
            succeeded = succeeded or passed
        return succeeded

    def on_attack_hit(self, die, target):
        die.critical = self._roll_status_check("critical")
        if die.critical and self.game:
            self.game.context.record("critical", actor=self.name)
            self.game.context.dispatch_pipeline(timings.ON_CRITICAL, source=self, target=target,
                                                side=self.player.side, card=die.card, die=die)
            self.record("critical_resolved", target_id=getattr(target, "id", None), balances=dict(self.statuses))
        return die.critical

    def trigger_stagger(self):
        before = dict(self.statuses)
        passed = self._roll_status_check("stagger")
        self.record("stagger_resolved", before=before, passed=passed)
        return passed

    def on_turn_end(self):
        self._status_event(timings.ON_CHARACTER_TURN_END)

    def heal(self, amount):
        if not self.is_alive or amount <= 0:
            return 0
        old_hp = self._hp
        self.hp = min(self.max_hp, old_hp + Decimal(str(amount)))
        recovered = _public_amount(self._hp - old_hp)
        if recovered > 0 and old_hp >= self.max_lightcore_hp:
            ctx = self._effect_context
            issuer = ctx.event.get("_authority_owner") or ctx.event.get("source") or self
            with ctx.binding(authority=HIGHEST, _authority_owner=issuer):
                ctx.push(self)
                ctx.execute_op(OpCode.CHECK_DEATH, lethal=True)
            if self.game and self.game.is_over:
                self.game.context.close_combat_effects()
        if recovered:
            self.record("health_recovered", amount=recovered, hp=self.hp, maximum=self.max_hp)
        return recovered

    def lose_hp(self, amount):
        if not self.is_alive or amount <= 0:
            return 0
        lost = self._deduct_hp(amount)
        self.check_death()
        if lost:
            self.record("health_lost", amount=lost, hp=self.hp, maximum=self.max_hp)
        return lost

    def take_damage(self, amount, penetration="normal", attack_type="none", *,
                    modified=False, damage_cause=None, result_field="result"):
        """Resolve independent damage and return the requested measurement."""
        if result_field not in ("result", "hp_lost", "damage_dealt", "damage_received"):
            raise ValueError(f"未知伤害结果字段 {result_field!r}")
        if not self.is_alive:
            return False if result_field in ("damage_dealt", "damage_received") else 0
        grade = DAMAGE_GRADES[getattr(penetration, "name", str(penetration)).lower()]
        return self._effect_context.deal_damage(self, self, amount, grade, attack_type,
                                                damage_cause=damage_cause, damage_die=None, modified=modified,
                                                result_field=result_field)

    def apply_resolved_damage(self, incoming, grade):
        """Settle a resolved damage amount against shields and return the HP lost to this hit."""
        from entry.program import execute_program_block

        if not self.is_alive or incoming <= 0:
            return 0
        remaining = Decimal(str(incoming))
        absorbed, eroded = {}, {}
        ctx = self._effect_context
        multiplier = ctx.event.get("damage_multiplier", 1)
        # A shield below the incident grade wears down even when it cannot absorb damage.
        if grade == "concept":
            absorb = ("concept",)
            erode = ["shield", "reinforced_shield"]
        elif grade == "pierce":
            absorb = ("reinforced",)
            erode = ["shield"]
        else:
            absorb = ("reinforced", "normal")
            erode = []
        settlement = {
            "target": self,
            "incoming": Decimal(str(incoming)),
            "remaining": remaining,
            "absorbed": absorbed,
            "eroded": eroded,
            "erode_pools": erode,
            "borrowed_absorbed": [],
            "borrowed_eroded": [],
        }
        with ctx.binding(_shield_settlement=settlement, _authority_owner=self, authority=NORMAL):
            for kind in absorb:
                field = SHIELD_FIELDS[kind]
                absorbed[field] = 0
                blocked = min(Decimal(str(getattr(self, field))), settlement["remaining"])
                if blocked > 0:
                    ctx.stack.extend((self, kind, blocked, blocked))
                    ctx.execute_op(OpCode.SHIELD_ABSORB)
        for holder, rule, authority, issuer in ctx.event.get("shield_defenses") or ():
            if holder is not None and not holder.is_alive:
                continue
            previous_stack = ctx.stack
            ctx.stack = []
            try:
                with ctx.binding(
                    holder=holder,
                    target=self,
                    incoming=_public_amount(settlement["incoming"]),
                    remaining=_public_amount(settlement["remaining"]),
                    penetration=grade,
                    erode_pools=settlement["erode_pools"],
                    authority=authority,
                    _authority_owner=issuer,
                    _shield_settlement=settlement,
                ):
                    execute_program_block(ctx, rule)
            finally:
                ctx.stack = previous_stack
        remaining = settlement["remaining"]
        for field in erode:
            balance = Decimal(str(getattr(self, field)))
            worn = min(balance, Decimal(str(incoming)))
            setattr(self, field, _public_amount(balance - worn))
            eroded[field] = _public_amount(worn)
        shield_absorbed = _public_amount(sum(Decimal(str(v)) for v in absorbed.values()))
        shield_eroded = _public_amount(sum(Decimal(str(v)) for v in eroded.values()))
        ctx.event.update(
            absorbed=absorbed,
            eroded=eroded,
            shield_absorbed=shield_absorbed,
            shield_eroded=shield_eroded,
            shield_lost=_public_amount(Decimal(str(shield_absorbed)) + Decimal(str(shield_eroded))),
            borrowed_absorbed=settlement["borrowed_absorbed"],
            borrowed_eroded=settlement["borrowed_eroded"],
        )
        lost = self._deduct_hp(remaining)
        self._status_event(timings.ON_DIRECT_DAMAGE_APPLIED,
                           suppressed_damage_statuses=ctx.event.get("suppressed_damage_statuses", ()))
        self.check_death()
        extra = {}
        if settlement["borrowed_absorbed"]:
            extra["borrowed_absorbed"] = settlement["borrowed_absorbed"]
        if settlement["borrowed_eroded"]:
            extra["borrowed_eroded"] = settlement["borrowed_eroded"]
        self.record("damage_settled", grade=grade, incoming=incoming, multiplier=multiplier,
                    source_side=getattr(getattr(ctx.event.get("source"), "player", None), "side", None),
                    absorbed=absorbed, eroded=eroded, hp_lost=lost, hp=self.hp, maximum=self.max_hp,
                    cause=ctx.event.get("damage_cause"), **extra)
        return lost

    def check_death(self):
        """At zero HP, allow death prevention before retiring cards and checking victory."""
        if self.is_alive and self.hp == 0:
            if self.game:
                self.game.context.eval_block([self, OpCode.CHECK_DEATH])
            else:
                self._die()

    def _die(self):
        self.is_alive = False
        if not self.game:
            return
        self.game.context.unregister_entries(self)
        self._status_listeners.clear()
        self.player.retire_faction_passives(self)
        zones = self.player.cardspace
        removed = [card for card in self.skills if card.belongs_to(self)]
        hand_changes = []
        for player in self.game.players:
            spaces = player.cardspace
            hand = spaces.hand
            before = len(hand.content)
            taken = hand.remove_character(self, notify=False)
            if taken:
                hand_changes.append((hand, before, len(hand.content)))
                removed.extend(taken)
            for pile in (spaces.draw, spaces.decisive, spaces.delayed_discard):
                removed.extend(pile.remove_character(self))
        for slot in self.game.board_slots():
            for card in slot.remove_character(self):
                if card.character is not card.printed_owner:
                    self.game.pipeline.withdraw_skill(slot, card)
                removed.append(card)
            self.game.sync_rear_duels(slot)
        for card in dict.fromkeys(removed):
            if card.deck_owner is not self:
                card.return_to_printed_owner()
                card.home_deck.add_card(card)
                continue
            card.set_controller(self)
            card.destroyed = True
            self.game.context.unregister_entries(card)
            for die in card.instantiated_dice or ():
                if die:
                    die.destroyed = True
                    self.game.context.unregister_entries(die)
            if card not in zones.out_of_combat.content:
                zones.out_of_combat.add_card(card)
        # Death relocates all affected cards as one change, including borrowed cards.
        for hand, before, after in hand_changes:
            hand._on_size_changed(before, after)
        self.game.check_game_over()
        self.record("character_died")

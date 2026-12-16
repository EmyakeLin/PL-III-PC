"""Native pipeline broadcasts, shared by emitters, Entry and waiting continuations."""

from models.observations import ContractError, spelling


# These broadcasts occur inside a game operation, outside a step packet.
# Each emitter uses its declaration below. Packet triggers come from the
# scheduler itself, so internal logic and queue waits cannot be subscribed to.
_broadcasts = {}


def _broadcast(name, subject=None, *, community=False):
    if name in _broadcasts:
        raise ValueError(f"重复广播 {name}")
    _broadcasts[name] = (subject, community)
    return name


ON_BATTLE_START = _broadcast("on_battle_start", community=True)
ON_TURN_LIMITS_RESET = _broadcast("on_turn_limits_reset")
ON_TURN_PREPARED = _broadcast("on_turn_prepared", community=True)
ON_TURN_CLOSING = _broadcast("on_turn_closing")
ON_HAND_CHANGED = _broadcast("on_hand_changed", "player", community=True)
BEFORE_PLACE = _broadcast("before_place", "card")
ON_PLACE = _broadcast("on_place", "card")
AFTER_PLACE = _broadcast("after_place", "card")
ON_CARD_REVEAL = _broadcast("on_card_reveal", "card")
ON_PRE_REVEAL_PLAY = _broadcast("on_pre_reveal_play", "card", community=True)
ON_ANYTIME_PLAY = _broadcast("on_anytime_play", "card")
ON_SKILL_REPLACED = _broadcast("on_skill_replaced", "card", community=True)
ON_SKILL_DISABLED = _broadcast("on_skill_disabled", "card")
BEFORE_UNOPPOSED_RANGED_SKILL = _broadcast("before_unopposed_ranged_skill", "card")
BEFORE_SKILL_START = _broadcast("before_skill_start", "card")
BEFORE_SKILL_PAIR = _broadcast("before_skill_pair", "card")
BEFORE_DICE_PAIR = _broadcast("before_dice_pair", "die", community=True)
BEFORE_ATTACK_TARGET = _broadcast("before_attack_target", "die", community=True)
BEFORE_ONE_SIDED_ATTACK = _broadcast("before_one_sided_attack", "die", community=True)
ON_SOLO_SCORE_READY = _broadcast("on_solo_score_ready", "die")
ON_CLASH_SCORES_READY = _broadcast("on_clash_scores_ready", "die")
BEFORE_CLASH_RESULT = _broadcast("before_clash_result", "die")
ON_CLASH_RESULT_RECORDED = _broadcast("on_clash_result_recorded", "die")
ON_VARIABLE_VALUE_SET = _broadcast("on_variable_value_set", "die")
ON_CRITICAL = _broadcast("on_critical", "die")
ON_LIGHTCORE_LOST = _broadcast("on_lightcore_lost", "source")
AFTER_LIGHTCORE_COLLAPSE = _broadcast("after_lightcore_collapse", "source")
BEFORE_SPEED_ROLL = _broadcast("before_speed_roll", "source", community=True)
ON_ABILITY_EXPIRED = _broadcast("on_ability_expired", "source")
ON_STATUS_CHANGED = _broadcast("on_status_changed", "source", community=True)
ON_CHARACTER_DUEL_START = _broadcast("on_character_duel_start", "source")
ON_CHARACTER_TURN_END = _broadcast("on_character_turn_end", "source", community=True)
AFTER_DAMAGE_PART = _broadcast("after_damage_part", "source")
ON_DIRECT_DAMAGE_APPLIED = _broadcast("on_direct_damage_applied", "source")


def pipeline_triggers(*, community=False, continuation=False):
    """Native name -> continuation subject. None denotes a global broadcast."""
    from models.pack_types import PackType
    from pipeline.combat_steps import trigger_steps
    from pipeline.pipeline_base import PipelineTriggerNode
    from pipeline.pipeline_steps import step_list

    result = {name: subject for name, (subject, public) in _broadcasts.items() if not community or public}
    result.update((node.id, None) for node in step_list if isinstance(node, PipelineTriggerNode)
                  and (not community or node.community or continuation and node.continuation))
    for node in trigger_steps():
        if community and not node.community and not (continuation and node.pack_type == PackType.DUEL):
            continue
        result[node.id] = ("duel" if node.pack_type == PackType.DUEL else
                           "card" if node.pack_type == PackType.SKILL else "die")
    return result


def entry_triggers():
    """Entry listens to broadcasts and opcode hooks. Named events are pack-local."""
    from models.opcode import OpCode
    from models.opcodes import DISPATCH_TABLE

    codes = (*DISPATCH_TABLE, OpCode.ENTRY)
    return (*sorted(pipeline_triggers()), *sorted(f"{when} {op.name}" for op in codes
                                                 for when in ("BEFORE", "AFTER")))


def community_entry_triggers():
    """Permission to observe a window grants no operation, adjustment or private operand."""
    from models.opcodes import DISPATCH_TABLE, OPERANDS

    windows = (f"{when} {op.name}" for op, spec in OPERANDS.items()
               if op in DISPATCH_TABLE for when in spec.listeners)
    return (*sorted(pipeline_triggers(community=True)), *sorted(windows))


def wait_headers(*, community=False):
    """Generate only the On/Before/After headers that can actually be delivered."""
    result = {}
    for name in pipeline_triggers(community=community, continuation=True):
        head, _, subject = name.partition("_")
        if head not in ("on", "before", "after"):
            continue
        group, _, stage = subject.partition("_")
        if not stage and head == "on":
            # Single-word On is the established Publish channel.
            continue
        key = head.title() + " " + spelling(group) + ("." + spelling(stage) if stage else "")
        if key in result:
            raise ContractError(f"等待时机重名 {key}")
        result[key] = name
    return result


def resolve_wait(head, name, pack, *, community=False):
    """The legacy short heads are reserved grammar, never silently named events."""
    if name in ("Duel", "Turn"):
        name += ".End" if head == "After" else ".Start"
    elif name == "Hit":
        name = "Dice.Hit"
    elif head == "On" and "." not in name:
        return ["event", f"{pack}.{name}" if pack else name]
    event = wait_headers(community=community).get(f"{head} {name}")
    if not event:
        raise ContractError(f"未声明的管线时机 {head} {name}")
    return ["pipeline", event]


def check_trigger(raw, *, community=False):
    """Validate PLScript Entry triggers without restricting native program blocks."""
    from models.opcode import OpCode

    trigger = raw.get("trigger")
    if "trigger" not in raw:
        if "trigger_type" in raw:
            raise ContractError("词条缺少触发时机")
        return  # A standalone operation, e.g. a choice body.
    kind = raw.get("trigger_type")
    if kind == "event":
        if (not isinstance(trigger, str) or not trigger.strip() or " " in trigger
                or community and (not trigger.isascii() or not trigger.isidentifier() or trigger.startswith("_"))):
            raise ContractError("命名事件需要事件名")
        return
    if isinstance(trigger, OpCode) or str(kind).lower() == "opcode":
        name = trigger.name if isinstance(trigger, OpCode) else trigger
        trigger = f"{raw.get('timing', 'AFTER')} {name}"
    allowed = community_entry_triggers() if community else entry_triggers()
    if not isinstance(trigger, str) or trigger not in allowed:
        raise ContractError(f"未声明的触发时机 {trigger}")

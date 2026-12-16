"""Only a pending numeric operand declared by its native window can be adjusted."""
from models.opcode import OpCode
from models.observations import ContractError, checked


def pending_before(vm, expected=None):
    """A choice can preserve an observation after the corresponding stack frame is gone."""
    event = vm.event
    op = vm.current_op
    return (op is not None and (expected is None or op == expected)
            and event.get("timing") == "BEFORE" and event.get("opcode") == op.name
            and event.get("opcode_frame") == len(vm.op_stack) - 1)


def windows():
    from models.opcodes import OPERANDS

    result = {"HitDamage": []}
    for op, spec in OPERANDS.items():
        if spec.adjustment:
            result.setdefault(spec.adjustment, []).append(op)
    return result


def adjust(vm, view, key, sign, amount):
    from models.actions import actions
    from models.opcodes import OPERANDS

    event = vm.event
    if checked(amount, "number") is None:
        raise ContractError("修正需要数值")
    delta = -amount if sign == "-" else amount
    if key == "HitDamage":
        if event.get("node_id") != "before_dice_hit":
            raise ContractError("命中加值需要命中前窗口")
        actions()["AddDamageModifier"].execute(
            vm, view, event.get("target"), ("hit_modifiers", "damage_add", delta, "normal")
        )
        return delta
    op = vm.current_op
    if (not pending_before(vm) or op not in windows().get(key, ())
            or not vm.executions or vm.executions[-1].entry.trigger != op
            or len(vm.stack) < len(OPERANDS[op])):
        raise ContractError(f"Adjust {key} 需要匹配的原生 BEFORE 结算窗口")
    previous = checked(vm.stack[-1], "number")
    if previous is None:
        raise ContractError("当前没有待结算数值")
    result = previous + delta if sign else amount
    if key in ("Cost", "Range", "Restore") or op == OpCode.SPEND_STATUS:
        result = max(0, result)
    if abs(result) > 1000000 or type(previous) is int and int(result) != result:
        raise ContractError("修正超出原生操作数的范围或精度")
    vm.stack[-1] = int(result) if type(previous) is int else result
    return vm.stack[-1]

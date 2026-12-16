"""Shared arithmetic authoring commands, expressed entirely in entry instructions."""
from entry.commands import builtins
from models.actions import Parameter


@builtins.define("DIVMOD", outputs=2)
def divide_with_remainder(dividend: "int", divisor: Parameter("int", domain="divisor")) -> "list[int]":
    """Leave the floor quotient and remainder on the stack, in that order."""
    return [
        dividend, divisor, {"literal": ["dividend", "divisor"]},
        ["$event.bindings.dividend", "$event.bindings.divisor", "FLOOR_DIV", "DUP",
         "$event.bindings.divisor", "MUL", "$event.bindings.dividend", "SWAP", "SUB"],
        "WITH_BINDINGS",
    ]


@builtins.define("CEIL_DIV", consumes=(("dividend", "int"), ("divisor", Parameter("int", domain="divisor"))))
def ceiling_divide() -> "int":
    """Consume a dividend and divisor. ceil(a / b) equals -floor(-a / b)."""
    return ["SWAP", -1, "MUL", "SWAP", "FLOOR_DIV", -1, "MUL"]

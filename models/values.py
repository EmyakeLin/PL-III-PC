from typing import TYPE_CHECKING

from models.observations import fact, observable

if TYPE_CHECKING:
    from numbers import Number as number


@observable
class ValueBounds:
    """Bounds attached to one evaluation, applied after its ordinary modifiers."""
    minimum: "number"
    maximum: "number"


    def __init__(self):
        self.minimum = float("-inf")
        self.maximum = float("inf")

    @fact
    def apply(self, value: "number") -> "number":
        return min(self.maximum, max(self.minimum, value))

    def set_floor(self, value):
        # A later boundary can narrow the interval established by earlier entries.
        self.minimum = self.apply(value)

    def set_ceiling(self, value):
        self.maximum = self.apply(value)

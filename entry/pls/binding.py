"""Effect. binds directly to a native key. Display labels are never identifiers."""

from __future__ import annotations

import re
from dataclasses import dataclass

from loader import is_effect_id
from models.observations import ContractError as BindError
from models.observations import members

# Target grammar. Object member names never appear here.
ROOTS = {
    "@S": ("$self", "Character"),
    "@T": ("$event.target", "Character"),
    "@O": ("$owner", "dynamic"),
    "@G": ("$game", "Game"),
    "@S-P": ("$player", "Player"),
    "@T-P": ("$event.target.player", "Player"),
    "@C": ("$event.card", "Card"),
    "@D": ("$event.die", "Dice"),
    "@T-D": ("$event.opponent_die", "Dice"),
    "@T-C": ("$event.opponent_card", "Card"),
}


@dataclass(frozen=True)
class Symbol:
    category: str
    key: str

    @property
    def token(self):
        return self.category + "." + self.key


class Effects:
    category = "Effect"

    def __init__(self, engine, *, pack=None):
        self.engine = engine
        self.pack = pack

    def visible(self, key):
        if not is_effect_id(key):
            return False
        rule = self.engine.status_rules.get(key)
        return rule is not None and rule.get("studio_pack") in (None, self.pack)

    def resolve(self, key):
        if not self.visible(key):
            raise BindError(f"当前状态效果表没有登记 Effect.{key}。")
        return Symbol(self.category, key)

    def emit(self, key):
        return self.resolve(key).token

    def complete(self, prefix):
        for key in self.engine.status_rules:
            if key.startswith(prefix) and self.visible(key):
                yield self.emit(key)


class Scope:
    def __init__(self, engine, *, pack=None):
        self.effects = Effects(engine, pack=pack)

    def category(self, root):
        if root == self.effects.category:
            return self.effects
        raise BindError(f"未登记的类别 {root}。")

    def bind(self, token, *, model=None):
        root, dot, member = token.partition(".")
        if not dot:
            raise BindError(f"{token} 缺少类别。")
        if root == "Status":
            from models.observations import describe

            if not model:
                raise BindError("Status 需要指定对象类型")
            return describe(model, member)
        return self.category(root).resolve(member)

    def complete(self, before_cursor, *, owner="dynamic", types=None, view=None, instances=None):
        from models.actions import actions

        if operation := re.search(r"(?:^|\|)\s*Operate\s+(\w*)$", before_cursor):
            return sorted(
                name
                for name, spec in actions().items()
                if len(spec.arguments) == 1 and name.startswith(operation[1])
            )
        match = re.search(r"(?<![\w.])([^\W\d]\w*)\.(\w*)$", before_cursor)
        if not match:
            return []
        if match[1] == "Status":
            source = re.search(r"\bGet\s+(\S+)\s+[^|]*$", before_cursor)
            if not source:
                return []
            key = source[1]
            if view is not None and instances and key in instances:
                return sorted("Status." + k for k in view.discover(instances[key]) if k.startswith(match[2]))
            model = owner if key == "@O" else ROOTS.get(key, (None, (types or {}).get(key)))[1]
            if key in ("@S-A", "@T-A", "@G-A"):
                model = "Character"
            if not model or model in ("dynamic", "object", "str"):
                return []
            return sorted("Status." + k for k in members(model) if k.startswith(match[2]))
        return sorted(self.category(match[1]).complete(match[2]))

    def scan(self, source):
        source = re.sub(r'"(?:[^"\\]|\\.)*"', "", source)
        for m in re.finditer(r"(?<![\w.])([^\W\d][\w-]*)\.([\w.]*)", source):
            if re.fullmatch(r"List(?:\d+|-[\w-]+)?", m[1]) and m[2] == "extract":
                continue
            if m[1] == "Status":
                continue  # Resolved against the actual receiver at each Get.
            yield self.bind(m[0])

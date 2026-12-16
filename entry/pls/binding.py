"""Effect. binds directly to a native key. Display labels are never identifiers."""

from __future__ import annotations

import re
from dataclasses import dataclass

from loader import is_effect_id
from models.observations import ContractError as BindError
from models.observations import members, slot, spelling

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


def separate(text, separator):
    """Only separators outside quoted values can divide a pipe or its arguments."""
    start = 0
    parts = []
    for match in re.finditer(r'"(?:[^"\\]|\\.)*"|' + separator, text):
        if not match[0].startswith('"'):
            parts.append(text[start : match.start()])
            start = match.end()
    parts.append(text[start:])
    return parts


def default_receiver(kind):
    return next((key for key, (_, model) in ROOTS.items() if model == kind), None)


@dataclass(frozen=True)
class Usage:
    source: str
    variables: dict[str, str]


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

    def keywords(self):
        for key, rule in self.engine.status_rules.items():
            if self.visible(key):
                for word in rule.get("activation", {}).get("keywords", ()):
                    if word.isascii():
                        yield word[:1].upper() + word[1:], key

    def activation(self, name):
        keys = {key for word, key in self.keywords() if word == name}
        if len(keys) != 1:
            raise BindError(f"未声明或冲突的操作 {name}")
        return next(iter(keys))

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

    def usage(self, name):
        """Render a typed example for editors using the same action as the compiler."""
        from models.actions import actions

        spec = actions().get(name)
        if not spec:
            raise BindError(f"未声明的操作 {name}")
        variables = {}
        args = []
        target = ""
        if spec.owner:
            model = spec.owner.split("|")[0]
            symbol = default_receiver(model) or "Inst"
            if symbol == "Inst":
                variables[symbol] = model
            target = " -> " + symbol
        for key, parameter in spec.inputs:
            kind = parameter.kind.split("|")[0]
            if choices := parameter.accepted_values():
                token = choices[0]
            elif parameter.domain == "effect":
                token = next(self.effects.complete(""), "Effect.")
            elif parameter.domain == "memory":
                token = '"Val-Record"'
            elif kind == "str":
                token = '"Example"'
            else:
                token = (slot(kind) or "Val") + "-" + spelling(key)
                variables[token] = kind if kind != "dynamic" else "int"
            args.append(token)
        line = "Operate " + name + (" " + ", ".join(args) if args else "") + target
        if spec.result:
            dest = slot(spec.result)
            line += " | Log" + (" -> " + dest + "-Result" if dest else "")
        return Usage(line, variables)

    def complete(self, before_cursor, *, owner="dynamic", types=None, view=None, instances=None):
        from models.actions import actions

        if operation := re.search(r"(?:^|\|)\s*Operate\s+(\w*)$", before_cursor):
            names = set(actions()) | {name for name, _ in self.effects.keywords()}
            return sorted(name for name in names if name.startswith(operation[1]))
        if match := re.search(r"(?:^|\|)\s*Operate\s+(\w+)\s+([^|]*)$", before_cursor):
            spec = actions().get(match[1])
            parts = separate(match[2], ",")
            if spec and len(parts) <= len(spec.inputs):
                param = spec.inputs[len(parts) - 1][1]
                prefix = parts[-1].strip()
                if param.domain == "effect":
                    return sorted(v for v in self.effects.complete("") if v.startswith(prefix))
                if param.accepted_values():
                    return [v for v in param.accepted_values() if v.startswith(prefix)]
        match = re.search(r"(?<![\w.])([^\W\d]\w*)\.(\w*)$", before_cursor)
        if not match:
            return []
        if match[1] == "Char" and re.search(r"\bGet @[GST]-A Char\.\w*$", before_cursor):
            return [key for key in ("Char.List", "Char.List:ID") if key.startswith(match[0])]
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
            if not model or model in ("dynamic", "object", "str") or " | " in model:
                return []
            return sorted("Status." + k for k in members(model) if k.startswith(match[2]))
        return sorted(self.category(match[1]).complete(match[2]))

    def scan(self, source):
        source = re.sub(r'"(?:[^"\\]|\\.)*"', "", source)
        source = re.sub(r"(?:^|\|)\s*(?:Run|Choose|On|Before|After)\s+[\w.-]+", "", source)
        for m in re.finditer(r"(?<![\w.])([^\W\d][\w-]*)\.([\w.]*)", source):
            if re.fullmatch(r"List(?:\d+|-[\w-]+)?", m[1]) and m[2] == "extract":
                continue
            if m[0] == "Char.List" or m[1] == "Status":
                continue  # Resolved against the actual receiver at each Get.
            yield self.bind(m[0])

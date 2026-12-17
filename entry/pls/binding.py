"""Effect. binds directly to a native key. Display labels are never identifiers."""

from __future__ import annotations

import re
from dataclasses import dataclass

from models.observations import ContractError as BindError
from models.observations import activation_keywords, effect_rule, members, slot, spelling

# Roots lower to VM fields, zero-input interfaces, or a query on another root.
# Keep the existing default receiver first for each model.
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
    "@F": ("event_source", "Character"),
    "@F-P": (("@F", "Status.Player"), "Player"),
}
GROUP_ROOTS = {"@G-A": "@G", "@S-A": "@S-P", "@T-A": "@T-P", "@F-A": "@F-P"}
SELECT_SOURCE = "@C"
TARGET_SELECTION = "Target:Select"


class SyntaxIssue(BindError):
    """A malformed expression or pipeline, independent of its bindings."""


def separators(text, separator):
    """Quoted values and list elements belong to the enclosing operand."""
    depth = 0
    for match in re.finditer(r'"(?:[^"\\]|\\.)*"|\[|\]|' + separator, text):
        if match[0] == "[":
            depth += 1
        elif match[0] == "]":
            depth -= 1
        elif not depth and not match[0].startswith('"'):
            yield match


def separate(text, separator):
    start = 0
    parts = []
    for match in separators(text, separator):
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
        return effect_rule(self.engine.status_rules, key, self.pack) is not None

    def keywords(self):
        keys = {}
        for key, rule in self.engine.status_rules.items():
            if self.visible(key):
                for name, _ in activation_keywords(rule):
                    keys.setdefault(name, set()).add(key)
        for name, matches in keys.items():
            if len(matches) == 1:
                yield name, next(iter(matches))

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
    def __init__(self, engine, *, pack=None, community=False):
        self.effects = Effects(engine, pack=pack)
        self.community = community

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

    def signature(self, name):
        """Return the underlying operation and the caller-supplied inputs."""
        from models.actions import actions, activation_action

        spec = actions().get(name)
        if spec:
            return spec, spec.inputs
        self.effects.activation(name)
        spec = actions()[activation_action()]
        return spec, tuple((k, p) for k, p in spec.inputs if p.domain != "effect")

    def usage(self, name):
        """Render a typed example for editors using the same action as the compiler."""
        spec, inputs = self.signature(name)
        variables = {}
        args = []
        target = ""
        if spec.owner:
            model = spec.owner.split("|")[0]
            symbol = "@T" if inputs != spec.inputs else default_receiver(model) or "Inst"
            if symbol == "Inst":
                variables[symbol] = model
            target = " -> " + symbol
        for key, parameter in inputs:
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

        if reference := re.search(r"(?:^|\|)\s*Get\s+(@[\w-]*)$", before_cursor):
            return sorted(key for key in (*ROOTS, *GROUP_ROOTS) if key.startswith(reference[1]))
        selection = re.search(r"(?:^|\|)\s*Get (\S+) ([\w:]*)$", before_cursor)
        if selection and selection[1] == SELECT_SOURCE and TARGET_SELECTION.startswith(selection[2]):
            return [TARGET_SELECTION]
        if header := re.search(r"(?:^|\|)\s*((?:On|Before|After) [\w.]*)$", before_cursor):
            from pipeline.timings import wait_headers
            return sorted(h + ":" for h in wait_headers(community=self.community) if h.startswith(header[1]))
        if operation := re.search(r"(?:^|\|)\s*Operate\s+(\w*)$", before_cursor):
            names = set(actions()) | {name for name, _ in self.effects.keywords()}
            return sorted(name for name in names if name.startswith(operation[1]))
        if match := re.search(r"(?:^|\|)\s*Operate\s+(\w+)\s+([^|]*)$", before_cursor):
            try:
                _, inputs = self.signature(match[1])
            except BindError:
                return []
            parts = separate(match[2], ",")
            if len(parts) <= len(inputs):
                param = inputs[len(parts) - 1][1]
                prefix = parts[-1].strip()
                if param.domain == "effect":
                    return sorted(v for v in self.effects.complete("") if v.startswith(prefix))
                if param.accepted_values():
                    return [v for v in param.accepted_values() if v.startswith(prefix)]
        match = re.search(r"(?<![\w.])([^\W\d]\w*)\.([\w-]*)$", before_cursor)
        if not match:
            return []
        if match[1] == "Char" and (group := re.search(r"\bGet (\S+) Char\.\w*$", before_cursor)) and group[1] in GROUP_ROOTS:
            return [key for key in ("Char.List", "Char.List:ID") if key.startswith(match[0])]
        if match[1] == "Status":
            source = re.search(r"\bGet\s+(\S+)\s+[^|]*$", before_cursor)
            if not source:
                return []
            key = source[1]
            if view is not None and instances and key in instances:
                receiver = instances[key]
                if key in GROUP_ROOTS and isinstance(receiver, (tuple, list)):
                    # A group query reads every member under the same observer.
                    visible = [set(view.discover(actor)) for actor in receiver]
                    fields = set.intersection(*visible) if visible else set()
                else:
                    fields = view.discover(receiver)
                return sorted("Status." + k for k in fields if k.startswith(match[2]))
            model = owner if key == "@O" else ROOTS.get(key, (None, (types or {}).get(key)))[1]
            if key in GROUP_ROOTS:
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

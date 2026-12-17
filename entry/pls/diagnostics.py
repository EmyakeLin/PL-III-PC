"""Parse editable drafts without linking them, authorizing actions or running code."""

import json
import re
from types import SimpleNamespace

from entry.compiler import token_form
from entry.pls.binding import BindError, SyntaxIssue
from entry.pls.flow import parse
from entry.pls.native import Native
from entry.pls.pipes import Compiler


class _Draft(Compiler):
    """Use the normal parser. An unresolved leaf must not hide errors in later pipes."""

    def __init__(self):
        super().__init__(Native(SimpleNamespace(status_rules={})), {}, "dynamic")

    def expression(self, text, source=None):
        try:
            return super().expression(text, source)
        except SyntaxIssue:
            # A name may be an enum value or a reference not yet declared.
            if not re.fullmatch(r"[^\W\d][\w.-]*", text.strip()):
                raise
        except BindError:
            pass
        return [None], "dynamic"

    def condition(self, text):
        self.expression(text)
        return [None]

    def assign(self, rhs, typ, dest):
        # A Loop or selection may bind an as-yet untyped variable.
        return rhs

    def pipe(self, text, previous):
        try:
            return super().pipe(text, previous)
        except SyntaxIssue as exc:
            raise SyntaxIssue(f"第 {self.steps} 节 · {exc}") from exc
        except BindError:
            return [], None


def check_syntax(source):
    """Blank lines are valid drafts. Only a SyntaxIssue prevents saving."""
    if source is None or isinstance(source, str) and not source.strip():
        return
    if not isinstance(source, str) or len(source.splitlines(True)) != 1 or "\n" in source or "\r" in source:
        raise SyntaxIssue("PLScript 需要单行文本")
    decoder = json.JSONDecoder()
    depth = index = 0
    while index < len(source):
        char = source[index]
        if char == '"':
            try:
                _, index = decoder.raw_decode(source, index)
            except json.JSONDecodeError as exc:
                raise SyntaxIssue(f"第 {exc.colno} 个字符附近的引号或转义无效") from exc
            continue
        if char == "[":
            depth += 1
        elif char == "]":
            depth -= 1
            if depth < 0:
                raise SyntaxIssue("方括号不配对")
        index += 1
    if depth:
        raise SyntaxIssue("方括号不配对")
    try:
        parse(_Draft(), source, syntax_only=True)
    except SyntaxIssue:
        raise
    except BindError:
        # Compilation budgets and contextual constraints apply on publication.
        pass


def check_stack_syntax(code):
    """Check native JSON token shapes, leaving ownership, stack balance and availability to publication."""
    if code is None or isinstance(code, str) and not code.strip():
        return

    def path(name):
        return isinstance(name, str) and all(part.isidentifier() for part in name.split("."))

    def block(items):
        if not isinstance(items, list):
            raise SyntaxIssue("原生栈需要 JSON 指令数组")
        for i, token in enumerate(items, 1):
            if isinstance(token, list):
                block(token)
            elif isinstance(token, dict):
                form = token_form(token)
                if not form:
                    raise SyntaxIssue(f"第 {i} 项需要一个原生指令或常量")
                value = token[form]
                if form in ("field", "local") and not path(value):
                    raise SyntaxIssue(f"第 {i} 项需要合法的字段或局部变量名")
                if form == "call" and (not isinstance(value, str) or not value.isidentifier()):
                    raise SyntaxIssue(f"第 {i} 项需要操作名")
                if form == "schedule":
                    if not isinstance(value, dict):
                        raise SyntaxIssue(f"第 {i} 项的预约需要对象")
                    block([value[key] for key in ("source", "target") if key in value])
                    if "then" in value:
                        block(value["then"])
                if form == "op" and value == "program" and "code" in token:
                    block(token["code"])
            elif isinstance(token, str) and token.startswith("$") and not path(token[1:]):
                raise SyntaxIssue(f"第 {i} 项的字段路径无效")

    block(code)

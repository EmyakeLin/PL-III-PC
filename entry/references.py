"""Read named data from the current invocation without calling model methods."""

from collections.abc import Mapping


_STRICT = object()


def read_path(value, fields, *, missing=_STRICT, shared_rule=False):
    """Ordinary id reads identify the registered printing, including in scripts.

    Shared native effects identify the character across printings. Only their
    registration path sets this flag, never an entry field or event payload.
    """
    for field in fields:
        if not field.isidentifier() or field.startswith("_"):
            raise ValueError(f"无效的词条字段 {field!r}")
        if value is None:
            return None
        if shared_rule and field == "id":
            from models.character import Character
            if isinstance(value, Character):
                field = "rules_id"
        if isinstance(value, Mapping):
            value = value.get(field)
        else:
            try:
                value = getattr(value, field)
            except AttributeError as error:
                if missing is not _STRICT:
                    return missing
                raise ValueError(f"{type(value).__name__} 没有字段 {field!r}") from error
        if callable(value):
            raise ValueError(f"词条只能读取数据字段：{field}")
    return value

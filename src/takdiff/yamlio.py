"""The one YAML loader and dumper. Round-trip mode keeps a customer's key order, comments, and quoting."""

from __future__ import annotations

import datetime
import io
from typing import Any

from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedMap, CommentedSeq
from ruamel.yaml.error import YAMLError
from ruamel.yaml.scalarstring import DoubleQuotedScalarString

__all__ = ["YAMLError", "dump", "flow_list", "load", "mapping", "plain", "quoted"]

LINE_WIDTH = 4096


def _yaml() -> YAML:
    yaml = YAML()
    yaml.preserve_quotes = True
    yaml.width = LINE_WIDTH
    return yaml


def load(text: str) -> Any:
    """Parse YAML, keeping what a later dump needs to reproduce it."""
    return _yaml().load(text)


def dump(data: Any) -> str:
    stream = io.StringIO()
    _yaml().dump(data, stream)
    return stream.getvalue()


def plain(value: Any) -> Any:
    """Return loaded YAML as plain values, with dates as the ISO strings they were written as."""
    if isinstance(value, dict):
        return {str(key): plain(item) for key, item in value.items()}
    if isinstance(value, list):
        return [plain(item) for item in value]
    if isinstance(value, datetime.date):
        return value.isoformat()
    return value


def mapping() -> CommentedMap:
    return CommentedMap()


def quoted(text: str) -> DoubleQuotedScalarString:
    """Return a string that is always written in double quotes."""
    return DoubleQuotedScalarString(text)


def flow_list(items: list[Any]) -> CommentedSeq:
    """Return a list that is written on one line, as `[a, b]`."""
    sequence = CommentedSeq(items)
    sequence.fa.set_flow_style()
    return sequence

"""Core LDIF parsing logic.

This module implements a streaming parser for LDIF (RFC 2849). It handles
folded lines (continuation lines beginning with a space), base64-encoded
values (``::``), URL values (``:<``), and comment lines. The parser is
intentionally strict about the record separator: a blank line ends a record,
and a blank line is required between records. This matches common LDIF
exporters and avoids ambiguity when a value itself contains a blank line.
"""

from __future__ import annotations

import base64
import binascii
import re
from typing import Iterator, List, Tuple, Union


class LDIFError(ValueError):
    """Raised when an LDIF document is malformed."""


# A line that starts with a space is a continuation of the previous line.
_FOLD_RE = re.compile(r"^ ")

# Attribute description: attribute name optionally followed by options.
# We accept a broad set of characters to avoid rejecting valid directory data.
_ATTR_RE = re.compile(r"^([A-Za-z][A-Za-z0-9-]*)((?:;[A-Za-z0-9-]+)*)$")


class Record:
    """A single LDIF record.

    Records are immutable after construction. ``dn`` is the distinguished name
    (``None`` for change records that omit it, though this parser only handles
    content records). ``attributes`` maps attribute descriptions (lowercased)
    to a list of string values, preserving value order.
    """

    __slots__ = ("dn", "attributes")

    def __init__(self, dn: str, attributes: dict[str, list[str]]) -> None:
        self.dn = dn
        self.attributes = attributes

    def __repr__(self) -> str:
        return f"Record(dn={self.dn!r}, attributes={self.attributes!r})"

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Record):
            return NotImplemented
        return self.dn == other.dn and self.attributes == other.attributes

    def get(self, name: str, default: list[str] | None = None) -> list[str] | None:
        """Return the values for attribute *name* (case-insensitive).

        Returns *default* if the attribute is absent. The returned list is the
        live list stored in the record; callers should not mutate it.
        """
        return self.attributes.get(name.lower(), default)


# Type alias for a raw logical line: (attribute description, value, is_url).
_Line = Tuple[str, str, bool]


def _unfold(lines: Iterator[str]) -> Iterator[str]:
    """Yield logical lines, joining continuation lines.

    A continuation line starts with a single space; the space is removed and
    the remainder is appended to the previous line. A leading space on the
    first line of a record is an error because there is nothing to continue.
    """
    current: str | None = None
    for raw in lines:
        # Strip the line terminator only. Do not strip other whitespace: a
        # value may legitimately begin or end with spaces.
        line = raw.rstrip("\n\r")
        if line.startswith(" "):
            if current is None:
                raise LDIFError("continuation line without a preceding line")
            current += line[1:]
        else:
            if current is not None:
                yield current
            current = line
    if current is not None:
        yield current


def _split_line(line: str) -> _Line:
    """Parse one logical line into (attr, value, is_url).

    The grammar is ``attr: value``, ``attr:: base64``, or ``attr:< url``.
    The separator is the first colon that is followed by a space, a colon, or
    a less-than sign. This avoids mistaking a colon inside an attribute value
    for a separator.
    """
    if not line:
        raise LDIFError("empty line inside record")
    if line.startswith("#"):
        raise LDIFError("comment line inside record")

    colon = line.find(":")
    if colon == -1:
        raise LDIFError(f"line missing colon: {line!r}")

    attr = line[:colon]
    if not _ATTR_RE.match(attr):
        raise LDIFError(f"invalid attribute description: {attr!r}")

    rest = line[colon + 1 :]
    if rest.startswith(":"):
        # base64-encoded value
        encoded = rest[1:]
        if encoded.startswith(" "):
            encoded = encoded[1:]
        try:
            value = base64.b64decode(encoded, validate=True).decode("utf-8")
        except (binascii.Error, UnicodeDecodeError) as exc:
            raise LDIFError(f"invalid base64 value for {attr!r}") from exc
        return attr, value, False
    if rest.startswith("<"):
        # URL value; we do not fetch it. Return the URL so callers can decide.
        url = rest[1:]
        if url.startswith(" "):
            url = url[1:]
        return attr, url, True
    if rest.startswith(" "):
        return attr, rest[1:], False
    # A colon with no space, colon, or less-than after it is malformed.
    raise LDIFError(f"malformed line: {line!r}")


def _parse_records(text: str) -> Iterator[Record]:
    """Yield records from *text*.

    Records are separated by one or more blank lines. Comment lines (starting
    with ``#``) are ignored outside records. A record must contain a ``dn``
    attribute; it is removed from the attribute map and exposed as ``dn``.
    """
    lines = iter(text.splitlines())
    logical = _unfold(lines)

    current: list[_Line] = []
    for line in logical:
        if line == "":
            if current:
                yield _build_record(current)
                current = []
            continue
        if line.startswith("#"):
            # Comments are only allowed between records; a comment inside a
            # record is treated as an error by _split_line.
            if current:
                raise LDIFError("comment line inside record")
            continue
        current.append(_split_line(line))
    if current:
        yield _build_record(current)


def _build_record(lines: List[_Line]) -> Record:
    """Turn a list of parsed lines into a Record."""
    dn: str | None = None
    attributes: dict[str, list[str]] = {}
    for attr, value, is_url in lines:
        lower = attr.lower()
        if lower == "dn":
            if dn is not None:
                raise LDIFError("record contains more than one dn")
            dn = value
            continue
        attributes.setdefault(lower, []).append(value)
    if dn is None:
        raise LDIFError("record is missing a dn")
    return Record(dn, attributes)


def parse(text: str) -> list[Record]:
    """Parse LDIF *text* into a list of :class:`Record` objects.

    The parser does not perform network I/O. URL values are stored as the URL
    string itself; the caller is responsible for resolving them. Base64 values
    are decoded to UTF-8 strings. Folded lines are joined before parsing.
    """
    return list(_parse_records(text))


def parse_file(path: str) -> list[Record]:
    """Read *path* as UTF-8 and parse it into records."""
    with open(path, "r", encoding="utf-8") as handle:
        return parse(handle.read())

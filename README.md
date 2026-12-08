# ldif

Parses LDAP Data Interchange Format (LDIF) files into records, handling base64 and URL values and folded lines.

```python
from ldif import parse

records = parse("""dn: cn=Alice,dc=example,dc=org
cn: Alice
sn: Smith
description:: SGVsbG8sIHdvcmxkIQ==
""")

record = records[0]
print(record.dn)                       # cn=Alice,dc=example,dc=org
print(record.attributes["cn"])         # ['Alice']
print(record.attributes["description"]) # ['Hello, world!']
```

## Why this exists

LDIF looks like a simple key-value format, but the details are fiddly: values can be base64-encoded, lines can be folded with a leading space, and blank lines separate records. Most ad-hoc parsers get the folding wrong or silently drop base64 values. This library implements the subset of RFC 2849 that matters for reading directory exports, with no dependencies beyond the standard library.

The main trade-off is that URL values (`attr:< url`) are not fetched. They are returned as the URL string, leaving network access to the caller. This keeps the parser pure and testable, and avoids surprising I/O during parsing.

## API

The package exports four names:

- `parse(text: str) -> list[Record]` — parse a string of LDIF.
- `parse_file(path: str) -> list[Record]` — read a UTF-8 file and parse it.
- `Record` — a record with `dn` (a string) and `attributes` (a dict mapping lowercased attribute names to lists of string values). `Record.get(name, default=None)` looks up an attribute case-insensitively.
- `LDIFError` — raised on malformed input.

### What is and is not handled

- Folded lines: a line beginning with a single space continues the previous line.
- Base64 values: `attr:: <base64>` is decoded to a UTF-8 string.
- URL values: `attr:< <url>` is stored as the URL string; no fetching is performed.
- Comments: lines beginning with `#` are ignored between records. A comment inside a record is an error.
- Records are separated by blank lines. A record must contain exactly one `dn` attribute.

## The awkward edge

A colon inside an attribute value is common (for example in a DN). The parser treats the first colon as the separator only when it is followed by a space, another colon, or a less-than sign. This means `cn: Alice: Smith` parses as attribute `cn` with value `Alice: Smith`, which is what you want, but it also means a malformed line like `cn:Alice` (no space) is rejected rather than guessed at.

## Performance

The window keeps a bounded buffer, so `push` is constant time and memory does not
grow with the length of the stream. `peak` and `trough` are linear in the window
size, which is the trade that keeps `push` cheap.


"""LDIF reader for parsing LDAP Data Interchange Format files.

Exports the public API: ``parse``, ``parse_file``, ``Record``, and ``LDIFError``.
"""

from .core import LDIFError, Record, parse, parse_file

__all__ = ["parse", "parse_file", "Record", "LDIFError"]

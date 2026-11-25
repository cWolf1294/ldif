import os
import tempfile
import unittest

from ldif import LDIFError, Record, parse, parse_file


class ParseTests(unittest.TestCase):
    def test_single_record(self):
        text = "dn: cn=Alice,dc=example,dc=org\ncn: Alice\nsn: Smith\n"
        records = parse(text)
        self.assertEqual(len(records), 1)
        record = records[0]
        self.assertEqual(record.dn, "cn=Alice,dc=example,dc=org")
        self.assertEqual(record.attributes["cn"], ["Alice"])
        self.assertEqual(record.attributes["sn"], ["Smith"])

    def test_multiple_records(self):
        text = (
            "dn: cn=Alice,dc=example,dc=org\ncn: Alice\n\n"
            "dn: cn=Bob,dc=example,dc=org\ncn: Bob\n"
        )
        records = parse(text)
        self.assertEqual([r.dn for r in records], [
            "cn=Alice,dc=example,dc=org",
            "cn=Bob,dc=example,dc=org",
        ])
        self.assertEqual(records[1].attributes["cn"], ["Bob"])

    def test_folded_lines(self):
        text = "dn: cn=Alice,dc=example,dc=org\ndescription: first part\n  second part\n"
        records = parse(text)
        self.assertEqual(records[0].attributes["description"], ["first part second part"])

    def test_base64_value(self):
        # "Hello, world!" in base64 is SGVsbG8sIHdvcmxkIQ==
        text = "dn: cn=Alice,dc=example,dc=org\ndescription:: SGVsbG8sIHdvcmxkIQ==\n"
        records = parse(text)
        self.assertEqual(records[0].attributes["description"], ["Hello, world!"])

    def test_url_value(self):
        text = "dn: cn=Alice,dc=example,dc=org\njpegPhoto:< file:///tmp/photo.jpg\n"
        records = parse(text)
        # The parser stores the URL verbatim; it does not fetch it.
        self.assertEqual(records[0].attributes["jpegphoto"], ["file:///tmp/photo.jpg"])

    def test_comment_between_records(self):
        text = "# a comment\ndn: cn=Alice,dc=example,dc=org\ncn: Alice\n"
        records = parse(text)
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0].dn, "cn=Alice,dc=example,dc=org")

    def test_comment_inside_record_is_error(self):
        text = "dn: cn=Alice,dc=example,dc=org\n# comment\ncn: Alice\n"
        with self.assertRaises(LDIFError):
            parse(text)

    def test_missing_dn_is_error(self):
        text = "cn: Alice\nsn: Smith\n"
        with self.assertRaises(LDIFError):
            parse(text)

    def test_invalid_base64_is_error(self):
        text = "dn: cn=Alice,dc=example,dc=org\ndescription:: not-base64!\n"
        with self.assertRaises(LDIFError):
            parse(text)

    def test_continuation_without_preceding_line_is_error(self):
        text = " dn: cn=Alice,dc=example,dc=org\n"
        with self.assertRaises(LDIFError):
            parse(text)

    def test_attribute_names_are_case_insensitive(self):
        text = "dn: cn=Alice,dc=example,dc=org\nCN: Alice\ncn: Alice2\n"
        records = parse(text)
        self.assertEqual(records[0].attributes["cn"], ["Alice", "Alice2"])

    def test_get_helper(self):
        text = "dn: cn=Alice,dc=example,dc=org\ncn: Alice\n"
        record = parse(text)[0]
        self.assertEqual(record.get("CN"), ["Alice"])
        self.assertIsNone(record.get("missing"))
        self.assertEqual(record.get("missing", []), [])

    def test_parse_file(self):
        text = "dn: cn=Alice,dc=example,dc=org\ncn: Alice\n"
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", delete=False) as handle:
            handle.write(text)
            path = handle.name
        try:
            records = parse_file(path)
            self.assertEqual(len(records), 1)
            self.assertEqual(records[0].dn, "cn=Alice,dc=example,dc=org")
        finally:
            os.unlink(path)

    def test_empty_input(self):
        self.assertEqual(parse(""), [])

    def test_record_equality(self):
        a = Record("cn=a", {"cn": ["a"]})
        b = Record("cn=a", {"cn": ["a"]})
        c = Record("cn=b", {"cn": ["b"]})
        self.assertEqual(a, b)
        self.assertNotEqual(a, c)


if __name__ == "__main__":
    unittest.main()

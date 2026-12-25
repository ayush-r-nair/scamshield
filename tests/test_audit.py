#Synthetic fixtures only. No real messages or datasets are required.

import json
import tempfile
import unittest
from pathlib import Path

from ml.preprocessing.audit import audit


class AuditTests(unittest.TestCase):
    def check_csv(self, kind, text):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "fixture.csv"
            path.write_bytes(text.encode("cp1252" if kind == "sms" else "utf-8"))
            result = audit(kind, path)
            self.assertEqual(path.read_bytes(), text.encode(result["encoding_used"].replace("-sig", "")))
            self.assertNotIn("private", json.dumps(result))
            return result

    def test_sms(self):
        report = self.check_csv("sms", "LABEL,TEXT\nSpam,private £\nSpam,private £\nham,PRIVATE  £\nspam,\n")
        self.assertEqual(report["label_counts"], {"spam": 3, "ham": 1})
        self.assertEqual(report["extra_identical_rows"], 1)
        self.assertEqual(report["extra_normalized_content_rows"], 2)
        self.assertEqual(report["conflicting_normalized_groups"], 1)
        self.assertEqual(report["empty_content_rows"], 1)

    def test_email(self):
        report = self.check_csv("email", 'subject,body,label\n,"private\ntext",1\nshort,row\n')
        self.assertEqual(report["rows"], 2)
        self.assertEqual(report["wrong_width_rows_excluded"], 1)
        self.assertEqual(report["blank_cells_by_column"], {"subject": 1})

    def test_url(self):
        report = self.check_csv("url", "URL,label\nhttps://example.org/private,1\n"
                                "https://example.org/PRIVATE,0\nhttps://[oops,1\n")
        self.assertEqual(report["nonempty_urls_failing_basic_check"], 1)
        self.assertEqual(report["repeated_hostnames"], 1)
        self.assertEqual(report["extra_normalized_content_rows"], 0)

import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from octoconv_worker_docparse import convert, parse


class ConversionTests(unittest.TestCase):
    def test_memory_guard_ignores_cache_and_unlimited_hosts(self):
        with tempfile.TemporaryDirectory() as d:
            r = Path(d)
            (r / "cgroup.type").write_text("domain")
            (r / "memory.max").write_text(str(6 << 30))
            (r / "memory.stat").write_text(f"anon {1 << 30}\nfile {5 << 30}\nshmem 0")
            self.assertFalse(convert.memory_pressure(r))
            (r / "memory.stat").write_text(f"anon {5 << 30}\nshmem {512 << 20}")
            self.assertTrue(convert.memory_pressure(r))
            (r / "memory.max").write_text("max")
            self.assertFalse(convert.memory_pressure(r))

    def test_exports(self):
        doc = Mock()
        doc.export_to_markdown.return_value = "Тест"
        doc.export_to_dict.return_value = {"pages": {"1": {}}}
        self.assertEqual(parse.export(doc, "md").decode(), "Тест")
        self.assertEqual(json.loads(parse.export(doc, "json")), doc.export_to_dict.return_value)
        doc.export_to_markdown.return_value = "  "
        with self.assertRaises(ValueError):
            parse.export(doc, "md")
        with self.assertRaises(ValueError):
            parse.export(doc, "txt")

    def test_refuses_invalid_input(self):
        with patch.object(convert, "run_child") as child:
            for data, target, cap, deadline, stop in [
                (b"bad", "md", 45, 20, False),
                (b"%PDF-", "md", 0, 20, False),
                (b"%PDF-", "html", 45, 20, False),
                (b"%PDF-", "json", 45, -1, False),
                (b"%PDF-", "json", 45, 20, True),
            ]:
                with self.assertRaises(convert.ConversionError):
                    convert.convert_pdf(data, target, cap, time.time() + deadline, lambda s=stop: s)
            child.assert_not_called()

    def test_cleanup_and_limit(self):
        def fake(root, *args):
            (root / "result").write_bytes(b"123")

        with patch.object(convert, "run_child", side_effect=fake) as convert_impl:
            with self.assertRaises(convert.ConversionError):
                convert.convert_pdf(b"%PDF-", "md", 2, time.time() + 10, lambda: False)
            self.assertFalse(convert_impl.call_args.args[0].exists())

    def test_refuses_symlink_result(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "file"
            p.symlink_to(__file__)
            with self.assertRaises(OSError):
                convert.read_result(p, 1000)

    def test_cancel_kills_parser_group(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "helper.py"
            f.write_text("import time;time.sleep(30)")
            with patch.object(convert, "MODULE", f), self.assertRaises(convert.ConversionError):
                convert.run_child(Path(d), "md", 50, time.time() + 60, lambda: True)

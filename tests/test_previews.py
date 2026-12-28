import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from octoconv_worker_docparse.previews import preview_receipts


class PreviewTests(unittest.TestCase):
    def test_bad_plan_never_starts_rendering(self):
        flag = SimpleNamespace(outcome="", lease_until=time.time() + 30)
        plan = {
            "enabled": True,
            "format": "png",
            "sizes": [128],
            "links": ["https://example.org/cover"],
        }
        with patch("octoconv_worker_docparse.previews.run_child") as child:
            for bad in [
                {"sizes": [128, 128]},
                {"links": ["http://example.org/"]},
                {"enabled": False},
                {"animated": True},
                {"format": "jpeg"},
                {"sizes": [2048]},
                {"sizes": [False]},
                {"links": []},
            ]:
                self.assertEqual(
                    preview_receipts(
                        b"", {"extensions": {"preview": {**plan, **bad}}}, None, flag, time.time() + 240
                    ),
                    [],
                )
            child.assert_not_called()

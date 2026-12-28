import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from octoconv_worker_docparse.previews import preview_receipts


class PreviewTests(unittest.TestCase):
    def test_bad_plan_never_starts_rendering(self):
        flag = SimpleNamespace(outcome="", lease_until=time.time() + 30)
        plan = dict(enabled=True, format="png", sizes=[128], links=["https://example.org/cover"])
        with patch("octoconv_worker_docparse.previews.run_child") as child:
            for bad in [
                dict(sizes=[128, 128]),
                dict(links=["http://example.org/"]),
                dict(enabled=False),
                dict(animated=True),
                dict(format="jpeg"),
                dict(sizes=[2048]),
                dict(sizes=[False]),
                dict(links=[]),
            ]:
                self.assertEqual(
                    preview_receipts(
                        b"", {"extensions": {"preview": {**plan, **bad}}}, None, flag, time.time() + 240
                    ),
                    [],
                )
            child.assert_not_called()

"""Offline retention checks with one real small configured site."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import rehearse_retention as rehearsal
import repository


class RehearsalTests(unittest.TestCase):
    def test_private_preview_roundtrip_and_limit_without_changing_history(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            history = repository.build(root / "history")
            before = repository._tree_bytes(history)
            inventory = history / "release-inventory.json"
            output = io.StringIO()
            with patch.object(rehearsal.release_capacity, "INVENTORY", inventory), \
                    patch.object(repository, "MAX_RETAINED", 3), \
                    patch.object(tempfile, "tempdir", temporary), redirect_stdout(output):
                rehearsal.main(["--json"])
            result = json.loads(output.getvalue())
            self.assertTrue(result["synthetic"])
            self.assertTrue(result["overflow_rejected"])
            self.assertEqual(result["original_packages"], 2)
            self.assertEqual(result["added_video_packages"], 1)
            counts = result["usage"]
            self.assertEqual(counts["packages"], {"used": 3, "remaining": 0, "limit": 3})
            self.assertGreater(counts["artifact_members"]["used"], counts["site_files"]["used"])
            self.assertGreater(counts["artifact_bytes"]["used"], counts["site_bytes"]["used"])
            for metric in counts.values():
                self.assertGreater(metric["used"], 0)
                self.assertGreaterEqual(metric["remaining"], 0)
                self.assertEqual(metric["remaining"] + metric["used"], metric["limit"])
            self.assertEqual(repository._tree_bytes(history), before)
            self.assertEqual(list(root.iterdir()), [history])

    def test_lower_versions_skip_collisions_and_reserve_one_for_overflow(self):
        with patch.object(repository, "MAX_RETAINED", 2):
            records = {(rehearsal.VIDEO, "0.0.1"): {}}
            self.assertEqual(rehearsal._versions(records, "0.0.4"), ["0.0.2", "0.0.3"])
            with self.assertRaises(rehearsal.RehearsalError):
                rehearsal._versions(records, "0.0.3")
            records[(rehearsal.VIDEO, "0.0.4")] = {}
            self.assertEqual(rehearsal._versions(records, "0.0.4"), ["0.0.2"])

    def test_overflow_requires_the_specific_count_rejection(self):
        for failure in (None, ValueError("other bound")):
            with self.subTest(failure=failure), \
                    patch.object(repository, "_write_inventory", side_effect=failure), \
                    self.assertRaises(rehearsal.RehearsalError):
                rehearsal._reject_extra(Path("unused"))

    def test_checkout_temp_directory_rejected_before_building(self):
        with patch.object(tempfile, "gettempdir", return_value=str(rehearsal.package.ROOT)), \
                patch.object(repository, "build") as build, self.assertRaises(rehearsal.RehearsalError):
            rehearsal.rehearse()
        build.assert_not_called()

    def test_cleanup_and_redaction_when_builder_rejects_history(self):
        with tempfile.TemporaryDirectory() as temporary:
            output, error = io.StringIO(), io.StringIO()
            with patch.object(tempfile, "tempdir", temporary), \
                    patch.object(repository, "build", side_effect=ValueError("private-path")), \
                    redirect_stdout(output), redirect_stderr(error), self.assertRaises(SystemExit) as raised:
                rehearsal.main(["--json"])
            self.assertEqual(raised.exception.code, 1)
            self.assertEqual(output.getvalue(), "")
            self.assertEqual(error.getvalue(), "Synthetic retention rehearsal failed.\n")
            self.assertEqual(list(Path(temporary).iterdir()), [])

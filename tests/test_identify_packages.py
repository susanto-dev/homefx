"""Downloaded ZIP identification against a small history of real HomeFX builds."""
from contextlib import redirect_stderr, redirect_stdout
import hashlib
from io import StringIO
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import compare_packages
import identify_packages
import release_history
import repository


VIDEO = "plugin.video.homefx"
REPO = "repository.homefx"


class IdentificationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.history = repository.build(Path(temp.name) / "history")
        inventory = cls.history / "release-inventory.json"
        cls.current = {r["id"]: r["version"] for r in json.loads(inventory.read_bytes())["packages"]}
        older = compare_packages.INVENTORY.parent / "archives" / f"{VIDEO}-0.8.0.zip"
        shutil.copyfile(older, cls.history / VIDEO / older.name)
        repository._write_inventory(cls.history)

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "PRIVATE"
        self.retained = shutil.copytree(self.history, self.root / "history")
        self.inventory = self.retained / "release-inventory.json"
        self.enterContext(patch.object(compare_packages, "INVENTORY", self.inventory))
        self.old = self.root / f"{VIDEO}-{self.current[VIDEO]}.zip"
        shutil.copyfile(self.retained / VIDEO / f"{VIDEO}-0.8.0.zip", self.old)
        self.repo = self.root / "download (2).zip"
        shutil.copyfile(self.retained / REPO / f"{REPO}-{self.current[REPO]}.zip", self.repo)

    def _reject(self, *args):
        out, error = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(error), self.assertRaises(SystemExit) as failure:
            identify_packages.main(list(map(str, args)))
        self.assertIn(failure.exception.code, (1, 2))
        self.assertEqual(out.getvalue(), "")
        self.assertTrue(error.getvalue().strip())
        self.assertNotIn("PRIVATE", error.getvalue())
        self.assertNotIn("Traceback", error.getvalue())
        return error.getvalue()

    def test_json_matches_bytes_in_input_order_despite_misleading_names(self):
        inputs = [(self.repo, REPO, self.current[REPO]), (self.old, VIDEO, "0.8.0"),
                  (self.repo, REPO, self.current[REPO])]
        expected = []
        for position, (path, addon, version) in enumerate(inputs, 1):
            data = path.read_bytes()
            expected.append({"position": position, "addon": addon, "version": version,
                             "current": self.current[addon], "bytes": len(data),
                             "sha256": hashlib.sha256(data).hexdigest()})
        before = repository._tree_bytes(self.root)
        out, error = StringIO(), StringIO()
        with patch.object(release_history, "verify_history", wraps=release_history.verify_history) as verify:
            with redirect_stdout(out), redirect_stderr(error):
                identify_packages.main([str(path) for path, _, _ in inputs] + ["--json"])
            verify.assert_called_once_with(self.inventory)
        self.assertEqual(json.loads(out.getvalue()), expected)
        self.assertEqual(error.getvalue(), "")
        self.assertEqual(repository._tree_bytes(self.root), before)

    def test_text_distinguishes_old_download_from_checkout_without_paths(self):
        out = StringIO()
        with redirect_stdout(out):
            identify_packages.main([str(self.old)])
        report = out.getvalue()
        self.assertIn(VIDEO + " 0.8.0", report)
        self.assertIn(self.current[VIDEO], report)
        self.assertIn(hashlib.sha256(self.old.read_bytes()).hexdigest(), report)
        self.assertNotIn("PRIVATE", report)
        self.assertNotIn(self.old.name, report)

    def test_zip_comment_only_change_or_unknown_bytes_suppress_entire_batch(self):
        with ZipFile(self.old, "a") as archive:
            archive.comment = b"PRIVATE"
        error = self._reject(self.repo, self.old, "--json")
        self.old.write_bytes(b"PRIVATE")
        self.assertEqual(self._reject(self.repo, self.old), error)
        self.assertNotIn(hashlib.sha256(self.old.read_bytes()).hexdigest(), error)

    def test_missing_directory_and_symlinked_downloads_are_rejected(self):
        alias = self.root / "link.zip"
        alias.symlink_to(self.repo)
        ancestor = self.root / "linked"
        ancestor.symlink_to(self.retained, target_is_directory=True)
        nested = ancestor / VIDEO / f"{VIDEO}-0.8.0.zip"
        for path in (self.root / "missing.zip", self.root, alias, nested):
            with self.subTest(path=path):
                self._reject(path)

    def test_input_count_limits_and_invalid_option(self):
        self._reject()
        self._reject(self.old, "--PRIVATE")
        limit = repository.MAX_RETAINED
        matches = identify_packages.identify([self.repo] * limit)
        self.assertEqual([row["position"] for row in matches], list(range(1, limit + 1)))
        self._reject(*([self.repo] * (limit + 1)))

    def test_corrupt_unrelated_retained_zip_blocks_valid_download(self):
        (self.retained / VIDEO / f"{VIDEO}-0.8.0.zip").write_bytes(b"PRIVATE")
        self._reject(self.repo)

    def test_file_size_limit_is_applied_even_to_known_bytes(self):
        # Isolate the download limit from the same limit used to validate history.
        verified = release_history.verify_history(self.inventory)
        size = self.repo.stat().st_size
        with patch.object(release_history, "verify_history", return_value=verified):
            with patch.object(repository, "MAX_PACKAGE", size):
                self.assertEqual(identify_packages.identify([self.repo])[0]["bytes"], size)
            with patch.object(repository, "MAX_PACKAGE", size - 1):
                self._reject(self.repo)

    def test_inventory_swap_after_verification_suppresses_matches(self):
        verify = release_history.verify_history

        def change_history(path):
            result = verify(path)
            data = json.loads(path.read_bytes())
            data["packages"] = [row for row in data["packages"] if row["version"] != "0.8.0"]
            path.write_text(json.dumps(data))
            return result

        with patch.object(release_history, "verify_history", side_effect=change_history):
            self._reject(self.old, "--json")

"""Offline comparison against synthetic retained versions with distinct members."""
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
import compare_packages as comparison
import package
import repository


VIDEO = "plugin.video.homefx"
PAIR = [VIDEO, "0.0.1", "0.0.2"]


class ComparisonTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temporary = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temporary.cleanup)
        cls.source = repository.build(Path(temporary.name) / "sample")
        inventory = cls.source / "release-inventory.json"
        data = json.loads(inventory.read_bytes())
        current = package.validate()
        manifest = (package.ADDON / "addon.xml").read_bytes()
        for version, optional in zip(PAIR[1:], ("state.py", "routes.py")):
            path = cls.source / VIDEO / f"{VIDEO}-{version}.zip"
            with ZipFile(path, "w") as archive:
                for name in ("LICENSE", "resources/__init__.py", "resources/lib/__init__.py",
                             "resources/art/icon.png", "resources/art/poster.png", "resources/art/fanart.png"):
                    archive.writestr(VIDEO + "/" + name, (package.ADDON / name).read_bytes())
                archive.writestr(VIDEO + "/addon.xml", manifest.replace(
                    f'version="{current}"'.encode(), f'version="{version}"'.encode()))
                archive.writestr(VIDEO + "/default.py", f"# PRIVATE {version}\n")
                archive.writestr(VIDEO + "/resources/lib/" + optional, b"")
            data["packages"].append({"id": VIDEO, "version": version,
                                     "path": path.relative_to(cls.source).as_posix(),
                                     "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
        inventory.write_text(json.dumps(data))

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = shutil.copytree(self.source, Path(temporary.name) / "PRIVATE")
        self.inventory = self.root / "release-inventory.json"
        self.enterContext(patch.object(comparison, "INVENTORY", self.inventory))

    def test_json_reports_member_bytes_and_archive_hashes_in_both_directions(self):
        output = StringIO()
        with redirect_stdout(output):
            comparison.main([*PAIR, "--json"])
        self.assertNotIn("PRIVATE", output.getvalue())
        report = json.loads(output.getvalue())
        self.assertEqual(report["addon"], VIDEO)
        for key, version in zip(("before", "after"), PAIR[1:]):
            raw = (self.root / VIDEO / f"{VIDEO}-{version}.zip").read_bytes()
            self.assertEqual(report[key], {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest(),
                                           "version": version})
        groups = report["members"]
        self.assertEqual([item["path"] for item in groups["changed"]], ["addon.xml", "default.py"])
        entry = groups["changed"][1]
        self.assertEqual(entry["before"]["bytes"], entry["after"]["bytes"])
        self.assertEqual(entry["after"]["sha256"], hashlib.sha256(b"# PRIVATE 0.0.2\n").hexdigest())
        self.assertEqual(len(groups["unchanged"]), 6)
        self.assertEqual(groups["added"][0]["path"], "resources/lib/routes.py")
        self.assertIsNone(groups["added"][0]["before"])
        self.assertEqual(groups["added"][0]["after"]["bytes"], 0)
        self.assertEqual(groups["removed"][0]["path"], "resources/lib/state.py")
        self.assertIsNone(groups["removed"][0]["after"])
        reverse = comparison.compare(VIDEO, PAIR[2], PAIR[1])["members"]
        for key, other in (("added", "removed"), ("removed", "added"), ("changed", "changed"),
                           ("unchanged", "unchanged")):
            self.assertEqual(reverse[key], [dict(item, before=item["after"], after=item["before"])
                                            for item in groups[other]])

    def test_text_reports_direction_without_disclosing_content(self):
        output = StringIO()
        with redirect_stdout(output):
            comparison.main(PAIR)
        lines = output.getvalue().splitlines()
        self.assertTrue(lines[1].startswith("Before 0.0.1 "))
        self.assertTrue(lines[2].startswith("After 0.0.2 "))
        for heading in ("Added (1)", "Changed (2)", "Removed (1)", "Unchanged (6)"):
            self.assertIn(heading, lines)
        self.assertNotIn("PRIVATE", output.getvalue())

    def test_unknown_or_invalid_input_is_redacted(self):
        for args in ([VIDEO, "0.0.1", "0.0.1"], ["repository.homefx", *PAIR[1:]],
                     [VIDEO, "../PRIVATE", PAIR[2]], ["--PRIVATE"], PAIR + ["--PRIVATE"]):
            with self.subTest(args=args):
                stdout, stderr = StringIO(), StringIO()
                with redirect_stdout(stdout), redirect_stderr(stderr), self.assertRaises(SystemExit) as failure:
                    comparison.main(args)
                self.assertIn(failure.exception.code, (1, 2))
                self.assertEqual(stdout.getvalue(), "")
                self.assertNotIn("PRIVATE", stderr.getvalue())

    def test_corruption_in_selected_and_unrelated_archives_blocks_report(self):
        records = json.loads(self.inventory.read_bytes())["packages"]
        for record in (records[0], records[-1]):
            path = self.root / record["path"]
            original = path.read_bytes()
            path.write_bytes(original + b"PRIVATE")
            with self.assertRaises(comparison.ComparisonError):
                comparison.compare(*PAIR)
            path.write_bytes(original)

    def test_missing_current_package_blocks_comparison_of_old_versions(self):
        data = json.loads(self.inventory.read_bytes())
        data["packages"].pop(0)
        self.inventory.write_text(json.dumps(data))
        with self.assertRaises(comparison.ComparisonError):
            comparison.compare(*PAIR)

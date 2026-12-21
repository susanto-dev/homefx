"""Offline capacity reports against one shared synthetic package build."""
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

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import release_capacity as capacity
import repository


class ReleaseCapacityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temporary = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temporary.cleanup)
        cls.source = repository.build(Path(temporary.name) / "sample")

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.directory = shutil.copytree(self.source, self.root / "private")
        self.inventory = self.directory / "release-inventory.json"
        self.enterContext(patch.object(capacity, "INVENTORY", self.inventory))
        self.records = json.loads(self.inventory.read_bytes())["packages"]
        self.size = sum((self.directory / record["path"]).stat().st_size for record in self.records)

    def test_current_packages_counted_once_including_unchanged_proposal(self):
        proposal = shutil.copytree(self.directory, self.root / "proposal") / self.inventory.name
        proposal.write_bytes(proposal.read_bytes() + b"   ")
        output = StringIO()
        with redirect_stdout(output):
            capacity.main(["--proposal", str(proposal), "--json"])
        report = json.loads(output.getvalue())
        self.assertEqual(report["current"], {r["id"]: r["version"] for r in self.records})
        self.assertEqual(report["exhausted"], [])
        for key, used, limit in [("packages", 2, repository.MAX_RETAINED),
                                 ("inventory_bytes", proposal.stat().st_size, repository.MAX_INVENTORY),
                                 ("archive_bytes", self.size, repository.MAX_RETAINED_BYTES)]:
            self.assertEqual(report["usage"][key],
                             {"used": used, "limit": limit, "remaining": limit - used})

    def test_full_inventory_is_valid_and_reports_each_exhausted_limit(self):
        output = StringIO()
        with patch.multiple(repository, MAX_RETAINED=2, MAX_RETAINED_BYTES=self.size,
                            MAX_INVENTORY=self.inventory.stat().st_size), redirect_stdout(output):
            capacity.main([])
        self.assertIn("Exhausted limits: packages, archive_bytes, inventory_bytes", output.getvalue())
        self.assertEqual(output.getvalue().count("(0 remaining)"), 3)

    def test_over_limit_is_invalid(self):
        for key, limit in [("MAX_RETAINED", 1), ("MAX_RETAINED_BYTES", self.size - 1),
                           ("MAX_INVENTORY", self.inventory.stat().st_size - 1)]:
            with self.subTest(key=key), patch.object(repository, key, limit):
                with self.assertRaises(capacity.CapacityError):
                    capacity.audit()

    def test_prior_record_path_cannot_change_even_with_identical_bytes(self):
        proposal = shutil.copytree(self.directory, self.root / "proposal") / self.inventory.name
        record = self.records[0]
        archive = proposal.parent / record["path"]
        archive.rename(proposal.parent / archive.name)
        record["path"] = archive.name
        proposal.write_text(json.dumps({"schema": 1, "packages": self.records}))
        with self.assertRaises(capacity.CapacityError):
            capacity.audit(proposal)

    def test_modified_current_file_fails_even_with_updated_checksum(self):
        archive = self.directory / self.records[0]["path"]
        archive.write_bytes(archive.read_bytes() + b"changed")
        with self.assertRaises(capacity.CapacityError):
            capacity.audit()
        self.records[0]["sha256"] = hashlib.sha256(archive.read_bytes()).hexdigest()
        self.inventory.write_text(json.dumps({"schema": 1, "packages": self.records}))
        with self.assertRaises(capacity.CapacityError):
            capacity.audit()

    def test_bad_input_reports_only_fixed_error(self):
        self.inventory.write_bytes(b"PRIVATE malformed")
        for path in (self.inventory, self.root / "PRIVATE-missing"):
            stdout, stderr = StringIO(), StringIO()
            with redirect_stdout(stdout), redirect_stderr(stderr), self.assertRaises(SystemExit) as failure:
                capacity.main(["--json", "--proposal", str(path)])
            self.assertEqual(failure.exception.code, 1)
            self.assertEqual(stdout.getvalue(), "")
            self.assertEqual(stderr.getvalue(), "Local release history verification failed.\n")

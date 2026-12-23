"""Offline synthetic and staged retention rehearsals with small configured sites."""
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import rehearse_retention as rehearsal
import repository


class ProposalRehearsalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temporary = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temporary.cleanup)
        cls.site_repo = repository.build(Path(temporary.name) / "repository")
        older = rehearsal.package.ROOT / "releases/archives/plugin.video.homefx-0.8.0.zip"
        shutil.copyfile(older, cls.site_repo / rehearsal.VIDEO / older.name)
        repository._write_inventory(cls.site_repo)

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.enterContext(patch.object(tempfile, "tempdir", temporary.name))
        self.base = self.root / "checkout/inventory.json"
        self.proposal = self.root / "PRIVATE-stage/inventory.json"
        self.enterContext(patch.object(rehearsal.release_capacity, "INVENTORY", self.base))
        self.published = self.site_repo / "release-inventory.json"
        self.records = json.loads(self.published.read_bytes())["packages"]
        self.old, self.new, bootstrap = self.records
        for record in self.records:
            record["path"] = "archives/" + Path(record["path"]).name
        for inventory, records in [(self.base, [self.old, bootstrap]), (self.proposal, self.records)]:
            (inventory.parent / "archives").mkdir(parents=True)
            for record in records:
                target = inventory.parent / record["path"]
                shutil.copyfile(self.site_repo / record["id"] / target.name, target)
            inventory.write_text(json.dumps({"schema": 1, "packages": records}))

    def run_proposal(self, *, reject=False):
        before = repository._tree_bytes(self.root)
        output, error = io.StringIO(), io.StringIO()
        with redirect_stdout(output), redirect_stderr(error):
            args = ["--proposal", str(self.proposal), "--json"]
            if reject:
                with self.assertRaises(SystemExit) as failure:
                    rehearsal.main(args)
                self.assertEqual(failure.exception.code, 1)
                self.assertEqual(output.getvalue(), "")
                self.assertEqual(error.getvalue(), "Proposal retention rehearsal failed.\n")
            else:
                rehearsal.main(args)
                self.assertEqual(error.getvalue(), "")
        self.assertEqual(repository._tree_bytes(self.root), before)
        self.assertEqual(set(self.root.iterdir()), {self.base.parent, self.proposal.parent})
        if not reject:
            return json.loads(output.getvalue())

    def test_real_staged_archives_roundtrip_at_proposed_size_without_fillers(self):
        with patch.object(rehearsal, "_fill", side_effect=AssertionError):
            result = self.run_proposal()
        self.assertFalse(result["synthetic"])
        self.assertNotIn("overflow_rejected", result)
        self.assertEqual(result["original_packages"], 2)
        self.assertEqual(result["added_packages"], 1)
        counts = result["usage"]
        self.assertEqual(counts["packages"]["used"], 3)
        self.assertEqual(counts["packages"]["remaining"], repository.MAX_RETAINED - 3)
        size = sum((self.proposal.parent / record["path"]).stat().st_size for record in self.records)
        self.assertEqual(counts["archive_bytes"]["used"], size)
        self.assertNotEqual(self.published.stat().st_size, self.proposal.stat().st_size)
        self.assertEqual(counts["inventory_bytes"]["used"], self.published.stat().st_size)
        self.assertGreater(counts["artifact_members"]["used"], counts["site_files"]["used"])
        self.assertGreater(counts["artifact_bytes"]["used"], counts["site_bytes"]["used"])

    def test_lost_prior_or_missing_current_record_is_not_silently_rebuilt(self):
        for record in (self.old, self.new):
            with self.subTest(version=record["version"]):
                remaining = [item for item in self.records if item != record]
                self.proposal.write_text(json.dumps({"schema": 1, "packages": remaining}))
                self.run_proposal(reject=True)

    def test_repacked_history_or_current_build_fails_even_with_matching_digest(self):
        for record in (self.new, self.old):
            with self.subTest(version=record["version"]):
                archive = self.proposal.parent / record["path"]
                with ZipFile(archive, "a") as updated:
                    updated.comment = b"PRIVATE"
                changed = dict(record, sha256=hashlib.sha256(archive.read_bytes()).hexdigest())
                records = [changed if item == record else item for item in self.records]
                self.proposal.write_text(json.dumps({"schema": 1, "packages": records}))
                self.run_proposal(reject=True)
                shutil.copyfile(self.site_repo / record["id"] / archive.name, archive)

    def test_changed_unpacked_site_suppresses_report_and_removes_temporary_files(self):
        unpack = rehearsal.unpack_site.unpack

        def drift(archive, output):
            site = unpack(archive, output)
            (site / "index.html").write_bytes(b"PRIVATE")
            return site

        with patch.object(rehearsal.unpack_site, "unpack", side_effect=drift) as unpacked:
            self.run_proposal(reject=True)
        unpacked.assert_called_once()

    def test_input_drift_during_measurement_invalidates_counts(self):
        for path in (self.base, self.proposal, self.proposal.parent / self.new["path"]):
            with self.subTest(path=path):
                original = path.read_bytes()

                def drift(*args):
                    path.write_bytes(original + b" ")
                    return {}

                with patch.object(rehearsal, "_measure", side_effect=drift) as measured:
                    with self.assertRaisesRegex(rehearsal.RehearsalError, "Proposal retention rehearsal failed"):
                        rehearsal.rehearse(self.proposal)
                measured.assert_called_once()
                path.write_bytes(original)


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

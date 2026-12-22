"""Isolated release builds and deliberately inconsistent outputs; no network."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import check_reproducibility as checker


class ReproducibilityTests(unittest.TestCase):
    def test_real_builds_match_and_all_package_outputs_are_temporary(self):
        original = checker.package.build
        outputs = []

        def build(source=checker.package.ADDON, output=None):
            self.assertIsNotNone(output)
            output = Path(output)
            self.assertNotEqual(output, checker.package.ROOT / "dist")
            outputs.append(output)
            return original(source, output)

        with patch.object(checker.build_site, "build", side_effect=build), \
                patch.object(checker.repository.package, "build", side_effect=build), \
                patch.object(checker.verify_repository, "verify",
                             wraps=checker.verify_repository.verify) as verify:
            result = checker.check()
        # Each build also verifies the complete public topology and alias copies.
        self.assertEqual(verify.call_count, 8)
        self.assertGreater(result["site_files"], result["repository_files"])
        inventory = checker.package.ROOT / "releases" / "inventory.json"
        identities = {(row["id"], row["version"]) for row in
                      json.loads(inventory.read_text())["packages"]} if inventory.exists() else set()
        identities.add(("plugin.video.homefx", checker.package.validate()))
        identities.add(("repository.homefx", checker.repository._repository_manifest(checker.repository.REPOSITORY)[1]))
        self.assertEqual(result["packages"], len(identities))
        self.assertGreater(result["repository_files"], 4)
        self.assertEqual(len(outputs), 6)
        self.assertTrue(all(not path.exists() for path in outputs))

    def use_small_history(self):
        # Only the negative cases use this private input. Both builders still
        # package current sources and process one real historical video ZIP.
        source = checker.package.ROOT
        records = checker.repository._inventory(source / "releases/inventory.json")
        record, archive = min(
            (pair for pair in records if pair[0]["id"] == "plugin.video.homefx"),
            key=lambda pair: checker.repository._version(pair[0]["version"]))
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        shutil.copyfile(source / "LICENSE", root / "LICENSE")
        releases = root / "releases"
        target = releases / record["path"]
        target.parent.mkdir(parents=True)
        target.write_bytes(checker.repository._safe_file(
            archive.parent, archive.name, checker.repository.MAX_PACKAGE))
        (releases / "inventory.json").write_text(json.dumps({"schema": 1, "packages": [record]}))
        self.enterContext(patch.object(checker.package, "ROOT", root))
        return archive.name

    def test_nondeterministic_site_bytes_are_rejected_and_cleaned(self):
        historical = self.use_small_history()
        original = checker.build_site.build_site
        outputs, packages = [], []

        def build(output, package_output=None, retain_manifest=None):
            site = original(output, package_output=package_output, retain_manifest=retain_manifest)
            outputs.append(site)
            packages.append({path.name for path in site.glob("*.zip")})
            with (site / "index.html").open("ab") as stream:
                stream.write(str(len(outputs)).encode("ascii"))
            return site

        with patch.object(checker.build_site, "build_site", side_effect=build):
            with self.assertRaisesRegex(checker.ReproducibilityError, "^build outputs differ$"):
                checker.check()
        self.assertEqual(len(outputs), 2)
        for names in packages:
            self.assertEqual(len(names), 3)
            self.assertIn(historical, names)
        self.assertTrue(all(not path.exists() for path in outputs))

    def test_consistently_corrupt_candidate_is_verified_not_just_compared(self):
        self.use_small_history()
        original = checker.repository.build
        verify = checker.verify_repository.verify

        def verify_tree(path, channel="candidate"):
            try:
                return verify(path, channel=channel)
            except checker.verify_repository.VerificationError as error:
                rejected.append((channel, str(error)))
                raise

        def build(output, **kwargs):
            tree = original(output, **kwargs)
            if kwargs.get("channel", "candidate") == channel:
                (tree / "addons.xml.sha256").write_text("bad")
                corrupted.append(tree)
            return tree

        # Corrupt exactly one channel. If both are changed, the preview check
        # stops the build before the detached candidate verifier gets a turn.
        for channel in ("candidate", "preview"):
            corrupted, rejected = [], []
            with self.subTest(channel=channel), \
                    patch.object(checker.repository, "build", side_effect=build), \
                    patch.object(checker.verify_repository, "verify", side_effect=verify_tree):
                with self.assertRaisesRegex(checker.ReproducibilityError, "^build or verification failed$"):
                    checker.check()
                self.assertEqual(rejected, [(channel, "index checksum")])
                self.assertEqual(len(corrupted), 1)
                self.assertFalse(corrupted[0].exists())

    def test_extra_preview_files_are_rejected_even_if_repeated(self):
        self.use_small_history()
        original = checker.build_site.build_site

        def build(output, package_output=None, retain_manifest=None):
            site = original(output, package_output=package_output, retain_manifest=retain_manifest)
            (site / "unreviewed.txt").write_text("synthetic")
            return site

        with patch.object(checker.build_site, "build_site", side_effect=build):
            with self.assertRaisesRegex(checker.ReproducibilityError, "^invalid preview output$"):
                checker.check()

    def test_missing_required_guide_is_rejected_even_if_repeated(self):
        self.use_small_history()
        original = checker.build_site.build_site

        def build(output, **kwargs):
            site = original(output, **kwargs)
            (site / 'install.html').unlink()
            return site

        with patch.object(checker.build_site, 'build_site', side_effect=build):
            with self.assertRaisesRegex(checker.ReproducibilityError, '^invalid preview output$'):
                checker.check()

    def test_bootstrap_mismatch_is_rejected_even_if_repeated(self):
        self.use_small_history()
        original = checker.build_site.build_site

        def build(output, **kwargs):
            site = original(output, **kwargs)
            bootstrap = next(site.glob("repository.homefx-*.zip"))
            bootstrap.write_bytes(b"not the indexed package")
            return site

        with patch.object(checker.build_site, "build_site", side_effect=build):
            with self.assertRaisesRegex(checker.ReproducibilityError, "^inconsistent preview output$"):
                checker.check()

    def test_cli_failure_is_nonzero_and_redacted(self):
        output, error = io.StringIO(), io.StringIO()
        with patch.object(checker, "_build", side_effect=OSError("/private/path synthetic token")), \
                patch.object(sys, "argv", ["check_reproducibility.py"]), \
                redirect_stdout(output), redirect_stderr(error):
            with self.assertRaises(SystemExit) as failure:
                checker.main()
        self.assertEqual(failure.exception.code, 1)
        self.assertEqual(output.getvalue(), "")
        self.assertEqual(error.getvalue(), "Reproducibility check failed: build or verification failed\n")

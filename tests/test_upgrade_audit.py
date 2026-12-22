"""Synthetic retained packages exercise numeric order, reversals and redaction."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch
import warnings
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import package
import repository
import upgrade_audit as audit


class UpgradeAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.baseline = repository.build(Path(temp.name) / "history")
        current = package.validate()
        for version in ("0.0.2", "0.0.3", "0.0.10"):
            archive = cls.baseline / audit.VIDEO / f"{audit.VIDEO}-{version}.zip"
            with ZipFile(archive, "w") as output:
                for name in ("LICENSE", "resources/__init__.py", "resources/lib/__init__.py",
                             "resources/art/icon.png", "resources/art/poster.png", "resources/art/fanart.png"):
                    output.writestr(audit.VIDEO + "/" + name, (package.ADDON / name).read_bytes())
                manifest = (package.ADDON / "addon.xml").read_text().replace(
                    f'version="{current}"', f'version="{version}"', 1)
                output.writestr(audit.VIDEO + "/addon.xml", manifest)
                output.writestr(audit.VIDEO + "/default.py", "raise RuntimeError('PRIVATE')")
                names = "{'home', 'PRIVATE'}" if version == "0.0.3" else "{'home'}"
                output.writestr(audit.VIDEO + "/" + audit.ROUTES,
                                "ROUTES=" + names + "\nLIST_FILTERS={'all'}\nwarning='PRIVATE\\q'\n")
                fields = "{'ref'}" if version == "0.0.10" else "set()"
                values = [
                    "_FIELDS={'PRIVATE':" + fields + "}",
                    "MOVIE_FILTERS={'all':'PRIVATE " + version + "'}",
                    "SHOW_PROGRESS_VIEWS={'next':'Next'}",
                    "raise RuntimeError('PRIVATE')",
                ]
                if version != "0.0.2":
                    values.append("DASHBOARD_FEEDS={'PRIVATE':'PRIVATE', 'new':'New'}")
                if version == "0.0.3":
                    values.append("CALENDAR_FEEDS={'calendar_selected':'PRIVATE'}")
                    values.append("CONTINUE_FEEDS={'continue_movies':'PRIVATE','continue_episodes':'PRIVATE'}")
                    values.append("SELECTED_FEEDS={'recent':'Recent'}")
                shared = "shared" if version == "0.0.2" else "exclusive"
                values.append("CATALOGUE_FEEDS={'" + shared + "':'Same label'}")
                output.writestr(audit.VIDEO + "/" + audit.PRIVATE, "\n".join(values))
        repository._write_inventory(cls.baseline)

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = shutil.copytree(self.baseline, Path(temp.name) / "PRIVATE")
        self.inventory = self.root / "release-inventory.json"
        self.enterContext(patch.object(audit.compare_packages, "INVENTORY", self.inventory))

    def test_rollback_preserves_intermediate_changes_and_hides_literals(self):
        before = repository._tree_bytes(self.root)
        out, error = io.StringIO(), io.StringIO()
        with warnings.catch_warnings(), redirect_stdout(out), redirect_stderr(error):
            warnings.simplefilter("always")
            audit.main([audit.VIDEO, "0.0.10", "0.0.2", "--json"])
        self.assertEqual(error.getvalue(), "")
        self.assertNotIn("PRIVATE", out.getvalue())
        report = json.loads(out.getvalue())
        self.assertEqual([row["version"] for row in report["releases"]], ["0.0.10", "0.0.3", "0.0.2"])
        self.assertEqual(report["releases"][0]["contract"]["python_api"], "3.0.1")
        direct = report["direct"]["declarations"]
        self.assertEqual(direct["ROUTES"], {"lost": 0, "gained": 0})
        self.assertEqual(direct["_FIELDS"], {"lost": 1, "gained": 1})
        first, last = report["steps"]
        self.assertEqual(first["declarations"]["ROUTES"]["gained"], 1)
        self.assertEqual(last["declarations"]["ROUTES"]["lost"], 1)
        self.assertEqual(last["declarations"]["_FIELDS"], {"lost": 0, "gained": 0})
        self.assertEqual(last["declarations"]["DASHBOARD_FEEDS"], {"lost": 2, "gained": 0})
        self.assertEqual(last["declarations"]["CATALOGUE_FEEDS"], {"lost": 1, "gained": 1})
        self.assertEqual(last["declarations"]["CONTINUE_FEEDS"], {"lost": 2, "gained": 0})
        self.assertIn("calendar feed values lost: 1", last["review"])
        self.assertIn("Continue watching feed values lost: 2", last["review"])
        self.assertIn("dashboard feed values lost: 2", last["review"])
        self.assertIn("check saved widgets before moving to the target", last["review"])
        self.assertEqual(direct["MOVIE_FILTERS"], {"lost": 0, "gained": 0})
        self.assertEqual(direct["SELECTED_FEEDS"], {"lost": 0, "gained": 0})
        self.assertEqual(first["declarations"]["SELECTED_FEEDS"]["gained"], 1)
        self.assertEqual(last["declarations"]["SELECTED_FEEDS"]["lost"], 1)
        self.assertEqual(report["releases"][0]["counts"]["SHOW_PROGRESS_VIEWS"], 1)
        self.assertEqual(repository._tree_bytes(self.root), before)

    def test_forward_move_warns_about_reverse_loss_with_unchanged_signatures(self):
        out = io.StringIO()
        with redirect_stdout(out):
            audit.main([audit.VIDEO, "0.0.2", "0.0.3"])
        self.assertIn("dashboard feed values lost on reverse move: 2", out.getvalue())
        self.assertIn("check saved widgets before reversing this move", out.getvalue())
        self.assertNotIn("private widget signatures lost", out.getvalue())
        self.assertNotIn("PRIVATE", out.getvalue())

    def test_value_map_is_unknown_for_ambiguous_or_unbounded_source(self):
        for data in (b"compute()", b"{**other}", b"{'x': 'a', 'x': 'b'}", b"{1:'x'}",
                     b"{'x':call()}", b"{'x':'" + b"a" * 129 + b"'}",
                     repr({str(i): 'x' for i in range(257)}).encode(),
                     b"{}\nMOVIE_FILTERS={}", b"{}\nMOVIE_FILTERS.update(other)",
                     b"{}\nMOVIE_FILTERS['y']='value'", b"{}\nMOVIE_FILTERS |= other"):
            with self.subTest(data=data[:40]):
                names = audit._declarations(b"MOVIE_FILTERS=" + data, audit.PRIVATE_NAMES)
                self.assertIsNone(names["MOVIE_FILTERS"])
        for data in (b"from somewhere import MOVIE_FILTERS", b"if condition: MOVIE_FILTERS = {}",
                     b"filters = MOVIE_FILTERS", b" " * 131073):
            self.assertIsNone(audit._declarations(data, audit.PRIVATE_NAMES)["MOVIE_FILTERS"])

    def test_selected_archive_mutation_blocks_value_report(self):
        path = self.root / audit.VIDEO / (audit.VIDEO + "-0.0.2.zip")
        path.write_bytes(path.read_bytes() + b"PRIVATE")
        with self.assertRaisesRegex(audit.AuditError, "^Upgrade audit failed"):
            audit.audit(audit.VIDEO, "0.0.2", "0.0.3")

    def test_forward_path_marks_profile_changes_and_unknown_routes_for_review(self):
        old = {"version": "0.0.1", "contract": {"platform": "all", "syntax_policy": "3.8"},
               "names": {"ROUTES": {"home"}}, "files": {}}
        new = {"version": "0.0.2", "contract": {"platform": "review", "syntax_policy": "3.11"},
               "names": {"ROUTES": {"home", "extra"}}, "files": {"resources/lib/state.py": b"digest"}}
        move = audit._transition(old, new, audit.VIDEO)
        self.assertEqual(move["declarations"]["ROUTES"], {"lost": 0, "gained": 1})
        self.assertIsNone(move["declarations"]["LIST_FILTERS"])
        self.assertIn("syntax_policy changed", move["review"])
        self.assertIn("demo profile storage changed", move["review"])
        self.assertIn("check platform support", move["review"])

    def test_repository_singleton_without_inventing_a_transition(self):
        out = io.StringIO()
        with redirect_stdout(out):
            audit.main(["repository.homefx"])
        self.assertIn("kodi_minimum=21.0.0", out.getvalue())
        self.assertIn("No transition", out.getvalue())

    def test_incomplete_or_dynamic_declarations_stay_unknown(self):
        for data in (None, b"ROUTES=compute()", b"ROUTES={'x'}\nROUTES={'y'}",
                     b"ROUTES={'x'}" + b" " * 131072):
            self.assertIsNone(audit._declarations(data, ("ROUTES",))["ROUTES"])
        for data in (b"_FIELDS={'x':compute()}", b"_FIELDS={'x':set(),'x':{'id'}}", b"_FIELDS={**other}"):
            self.assertIsNone(audit._declarations(data, ("_FIELDS",))["_FIELDS"])

    def test_selection_and_unrelated_history_fail_closed(self):
        other = next((self.root / "repository.homefx").glob("*.zip"))
        other.write_bytes(b"PRIVATE")
        for args in (["--PRIVATE"], [audit.VIDEO, "0.0.2"], [audit.VIDEO, "0.0.2", "0.0.2"],
                     [audit.VIDEO, "0.0.2", "PRIVATE"], [audit.VIDEO, "0.0.2", "0.0.10"]):
            out, error = io.StringIO(), io.StringIO()
            with self.subTest(args=args), redirect_stdout(out), redirect_stderr(error), self.assertRaises(SystemExit):
                audit.main(args)
            self.assertEqual(out.getvalue(), "")
            self.assertNotIn("PRIVATE", error.getvalue())

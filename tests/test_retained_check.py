"""Scoped release checks use temporary archives and injected HTTP responses."""
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import check_published as published
import check_retained as retained
import package
import repository


class RetainedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temporary = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temporary.cleanup)
        root = Path(temporary.name)
        cls.releases = repository.build(root / "releases")
        records = json.loads((cls.releases / "release-inventory.json").read_bytes())
        source = root / "previous"
        shutil.copytree(package.ADDON, source)
        manifest = source / "addon.xml"
        manifest.write_text(manifest.read_text().replace('version="' + package.validate() + '"',
                                                         'version="0.0.1"', 1))
        old = package.build(source, cls.releases / "plugin.video.homefx")
        cls.alias = old.name
        records["packages"].append({"id": "plugin.video.homefx", "version": "0.0.1",
                                    "path": old.relative_to(cls.releases).as_posix(),
                                    "sha256": hashlib.sha256(old.read_bytes()).hexdigest()})
        inventory = cls.releases / "inventory.json"
        inventory.write_text(json.dumps(records))
        repo = repository.build(root / "preview", retain_manifest=inventory, channel="preview")
        cls.hosted = {"repository/" + path.relative_to(repo).as_posix(): path.read_bytes()
                      for path in repo.rglob("*") if path.is_file()}
        for record in records["packages"]:
            for suffix in ("", ".sha256"):
                name = Path(record["path"]).name + suffix
                cls.hosted[name] = cls.hosted["repository/" + record["id"] + "/" + name]

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        releases = shutil.copytree(self.releases, Path(temporary.name) / "releases")
        self.inventory = releases / "inventory.json"
        self.enterContext(patch.object(retained, "INVENTORY", self.inventory))
        self.requests = []

    def fetch(self, url, limit, timeout):
        self.assertTrue(url.startswith(published.BASE_URL))
        name = url[len(published.BASE_URL):]
        self.requests.append(name)
        data = self.hosted[name]
        self.assertEqual(limit, len(data) + 1)
        self.assertGreater(timeout, 0)
        self.assertLessEqual(timeout, published.REQUEST_TIMEOUT)
        return data

    def test_preview_and_all_current_and_previous_aliases_exactly_once(self):
        result = retained.check(self.fetch)
        self.assertCountEqual(self.requests, self.hosted.keys())
        self.assertEqual(result, {"files": len(self.hosted), "bytes": sum(map(len, self.hosted.values())),
                                  "packages": 3, "aliases": 6, "repository_files": len(self.hosted) - 6})

    def test_tampered_repository_or_alias_fails_even_when_other_copy_matches(self):
        for target in ("repository/addons.xml", "repository/plugin.video.homefx/" + self.alias,
                       self.alias, self.alias + ".sha256"):
            with self.subTest(target=target):
                def fetch(url, limit, timeout):
                    data = self.fetch(url, limit, timeout)
                    return bytes([data[0] ^ 1]) + data[1:] if url == published.BASE_URL + target else data
                with self.assertRaises(published.PublishedCheckError) as failed:
                    retained.check(fetch)
                self.assertEqual(str(failed.exception), "published content mismatch; file: " + target)

    def test_transient_failure_stops_without_retry_or_error_body(self):
        def fetch(url, limit, timeout):
            data = self.fetch(url, limit, timeout)
            if url == published.BASE_URL + self.alias:
                raise HTTPError(url, 503, "PRIVATE", {}, None)
            return data
        with self.assertRaises(published.PublishedCheckError) as failed:
            retained.check(fetch)
        self.assertEqual(str(failed.exception), "published request failed; file: " + self.alias
                         + "; category: http_status; HTTP status: 503")
        self.assertEqual(self.requests.count(self.alias), 1)
        self.assertEqual(self.requests[-1], self.alias)

    def test_missing_current_record_and_tampered_archive_fail_before_network(self):
        original = self.inventory.read_bytes()
        records = json.loads(original)
        records["packages"].pop(0)
        self.inventory.write_text(json.dumps(records))
        fetch = Mock()
        with self.assertRaisesRegex(published.PublishedCheckError, "local retained release verification failed"):
            retained.check(fetch)
        self.inventory.write_bytes(original)
        (self.inventory.parent / "plugin.video.homefx" / self.alias).write_bytes(b"PRIVATE")
        with self.assertRaisesRegex(published.PublishedCheckError, "local retained release verification failed"):
            retained.check(fetch)
        fetch.assert_not_called()


if __name__ == "__main__":
    unittest.main()

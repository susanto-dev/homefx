"""Detached copies of a real default preview for tests that consume site output."""
from pathlib import Path
import shutil
import tempfile
import unittest

import build_site


class PreviewSiteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Build lazily so a focused run of unrelated failure cases stays cheap.
        cls._preview = None

    def copy_site(self, destination):
        cls = type(self)
        if cls._preview is None:
            temporary = tempfile.TemporaryDirectory()
            cls.addClassCleanup(temporary.cleanup)
            preview = build_site.build_site(Path(temporary.name) / 'site')
            cls._preview = preview
        before = build_site._tree_bytes(cls._preview)
        self.addCleanup(self._assert_unchanged, cls._preview, before)
        # Use ordinary files, never links into another test's fixture.
        site = shutil.copytree(cls._preview, destination)
        self.assertEqual(build_site._tree_bytes(site), before)
        return site

    def _assert_unchanged(self, preview, before):
        self.assertEqual(build_site._tree_bytes(preview), before)

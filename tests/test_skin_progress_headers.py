"""One saved progress request needs the selected header, even at the end of Home."""
from unittest import TestCase
from unittest.mock import patch

import test_skin_saved_pin_filter as pins
from test_skin_local_progress import video


class ProgressHeadersTests(TestCase):
    def setUp(self):
        self.fixture = pins.SavedPinFilterTests()
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.open()

    def refresh(self):
        fixture = self.fixture
        case = fixture.case
        return fixture.remote.saved_details(fixture.panel, case.home, case.restart, list_id=1,
                                            home_scope=lambda: case.scope,
                                            snapshot=case.video.preferences.widget_snapshot,
                                            read_list=case.read, grant=case.grant, edition=video.CUT,
                                            duration=7200, as_of=video.NOW)

    def test_last_saved_pin_projects_one_header_and_keeps_focus(self):
        catalogue = self.fixture.catalogue
        windows = []
        original = catalogue._home_headers

        def observe(*args):
            headers, missing = original(*args)
            windows.append(tuple(row.id for row in headers))
            return headers, missing

        with patch.object(catalogue, '_home_headers', side_effect=observe):
            self.assertEqual(self.refresh().panel.progress, 'Resume at 2:07 · Local')
        self.assertEqual(windows, [(1,)])
        case = self.fixture.case
        case.read.assert_called_once_with(case.video.ref)
        self.assertEqual(self.fixture.tabs.press('back'), self.fixture.card)

    def test_unrelated_withdrawal_at_header_read_prevents_video_access(self):
        catalogue = self.fixture.catalogue
        original = catalogue._home_headers

        def withdraw(*args):
            catalogue.revoke(80)
            return original(*args)

        with patch.object(catalogue, '_home_headers', side_effect=withdraw) as check:
            self.assertIsNone(self.refresh().panel)
        check.assert_called_once()
        self.fixture.case.read.assert_not_called()

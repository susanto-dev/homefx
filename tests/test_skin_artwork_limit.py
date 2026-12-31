"""Bound optional swatch reads independently of strip width and focus."""
from unittest import TestCase
from unittest.mock import Mock

import test_skin_visible_artwork as visible
from tools.skin_artwork import Artwork
from tools.skin_tabs import SkinTabs


class ArtworkLimitTests(TestCase):
    def setUp(self):
        self.case = visible.VisibleArtworkTests()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.tabs = self.case.tabs
        self.press = self.tabs.press

    def configure(self, limit):
        self.press('left')
        self.press('down')
        self.assertTrue(self.tabs.set_artwork_limit(limit))
        self.press('back')
        self.press('right')

    def show(self, view, read):
        ticket = self.tabs.queue_artwork(view, first=0, count=5)
        self.case.probe.reset_mock()
        return self.tabs.flush_artwork(ticket, read=read, cancelled=self.case.cancelled, featured=True)

    def test_zero_preserves_home_and_search_titles_and_all_five_slots(self):
        self.configure(0)
        view = self.press('down')
        for _ in range(2):
            view = self.press('right')
        home = self.show(view, self.case.read)
        self.assertEqual((home.row.featured, len(home.row.posters)), (('Night 3', 'Movie', None), 5))
        self.assertEqual(self.case.probe.call_count, 4)
        self.press('back')
        search = self.show(self.case.search(), self.case.read)
        self.assertEqual((search.row.featured, len(search.row.posters)), (('Night 1', 'Movie', None), 5))
        self.assertEqual(self.case.probe.call_count, 4)
        self.case.read.assert_not_called()
        self.assertEqual(self.press('select').panel.title, 'Night 1')

    def test_one_decorates_focus_only_and_a_miss_does_not_trigger_neighbours(self):
        self.configure(1)
        self.press('down')
        self.press('right')
        view = self.press('right')
        image = self.show(view, self.case.read)
        self.case.read.assert_called_once_with('movie', 3)
        self.assertEqual(self.case.probe.call_count, 8)
        self.assertEqual(image.slots[:5], (None, None, 3, None, None))
        miss = Mock(side_effect=OSError('private'))
        self.assertEqual(self.show(view, miss).row.featured, ('Night 3', 'Movie', None))
        miss.assert_called_once_with('movie', 3)

    def test_only_display_changes_limit_and_reopening_uses_original_defaults(self):
        self.assertFalse(self.tabs.set_artwork_limit(0))
        self.press('left')
        self.press('down')
        for invalid in (None, True, -1, 21, '2'):
            self.assertFalse(self.tabs.set_artwork_limit(invalid))
        self.assertTrue(self.tabs.set_artwork_limit(2))
        self.press('back')
        self.press('right')
        view = self.press('down')
        self.assertFalse(self.tabs.set_artwork_limit(0))
        self.assertEqual(self.show(view, self.case.read).slots[:5], (1, 2, None, None, None))
        fresh = SkinTabs(self.tabs._editor)
        self.assertEqual(fresh.artwork(fresh.press('down'), first=0, count=5, read=self.case.read,
                                       cancelled=self.case.cancelled).slots[:5], (1, 2, 3, 4, 5))

    def test_final_check_still_withholds_captions_in_text_mode(self):
        self.configure(0)
        view = self.press('down')

        def revoke():
            self.case.catalogue.revoke(1)
            return False

        self.case.cancelled.side_effect = revoke
        self.assertEqual(self.show(view, self.case.read), Artwork('stale'))
        self.case.read.assert_not_called()

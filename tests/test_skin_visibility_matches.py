"""Bulk visibility edits through the offline Settings dialog."""
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_restart import SavedHome
from tools.skin_tabs import SkinTabs


class MatchTests(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = folder.name
        self.scope = ('viewer', 1)
        self.lists = tuple(Playlist(i, f'Row [{i}]', 'Mira' if i % 2 == 0 else 'viewer',
                                    i % 2 == 1, (Title('movie', i, 'Example'),))
                           for i in range(1, 101))
        self.editor = self.reopen()
        for key in range(100, 0, -1):
            self.editor.rows.pin(key)
        self.editor.rows.hide(1)
        self.editor.rows.hide(2)
        self.editor.save()
        self.tabs = SkinTabs(self.editor)
        self.tabs.press('left')
        self.tabs.press('down')

    def reopen(self):
        return SavedHome(self.path, PlaylistCatalogue('viewer', 1, self.lists, lambda: self.scope))

    def dialog(self, *actions):
        replies = iter(actions)
        self.pages = []

        def prompt(page):
            self.pages.append(page)
            return next(replies)

        return self.tabs.press('select', prompt=prompt).state

    def test_only_matches_rechecks_hidden_pins_in_home_order_and_waits_for_save(self):
        with patch.object(self.editor.rows._snapshot(), 'preview') as preview:
            self.assertEqual(self.dialog(('filter', ' MIRA '), 'only_matches', 'apply'), 'changed')
            self.assertEqual(len(self.pages), 3)
            self.assertFalse(self.pages[0].can_edit_matches)
            self.assertTrue(self.pages[1].can_edit_matches)
            self.assertEqual((self.pages[1].matches, self.pages[1].selected), (50, 98))
            self.assertEqual(self.pages[2].selected, 50)
            expected = list(range(100, 0, -2))
            self.assertEqual([row.id for row in self.editor.rows.home()], expected)
            self.assertEqual(len(self.reopen().rows.home()), 98)
            self.assertTrue(self.tabs.save())
            preview.assert_not_called()
        saved = self.reopen()
        self.assertEqual([row.id for row in saved.rows.home()], expected)
        self.assertEqual(len(saved.rows.settings()), 100)

    def test_hide_from_second_page_keeps_other_checks_and_allows_individual_exceptions(self):
        self.assertEqual(self.dialog(('filter', 'Mira'), 'next', 'hide_matches', 80,
                                     ('filter', '[3]'), 3, 'apply'), 'changed')
        review = self.pages[3]
        self.assertEqual((review.page, review.selected), (2, 49))
        self.assertFalse(any(checked for _, _, checked in review.items))
        self.assertTrue(self.pages[4].items[0][2])
        expected = [key for key in range(100, 3, -1) if key % 2 or key == 80]
        self.assertEqual([row.id for row in self.editor.rows.home()], expected)

    def test_disable_bulk_actions_without_a_nonblank_filter_and_matches(self):
        before = self.editor.rows.revision
        for action in ('only_matches', 'hide_matches'):
            for steps in ((), (('filter', 'Mira'), ('filter', '')), (('filter', '   '),),
                          (('filter', 'missing'),)):
                with self.subTest(action=action, steps=steps):
                    self.assertEqual(self.dialog('clear', *steps, action, 'apply'), 'cancelled')
                    self.assertEqual(len(self.pages), 2 + len(steps))
                    self.assertFalse(self.pages[-1].can_edit_matches)
                    self.assertIs(self.editor.rows.revision, before)

    def test_back_discards_bulk_changes_and_profile_change_stops_review(self):
        before = self.editor.rows.revision
        self.assertEqual(self.dialog(('filter', 'Mira'), 'only_matches', 'back'), 'cancelled')
        self.assertIs(self.editor.rows.revision, before)
        pages = []

        def prompt(page):
            pages.append(page)
            if len(pages) == 1:
                return ('filter', 'Mira')
            self.scope = ('other', 2)
            return 'hide_matches'

        self.assertEqual(self.tabs.press('select', prompt=prompt).state, 'stale')
        self.assertEqual(len(pages), 2)
        self.scope = ('viewer', 1)
        self.assertEqual(len(self.reopen().rows.home()), 98)

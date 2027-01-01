"""Choose the last checked Home row without loading or deleting the rest."""
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_restart import SavedHome
from tools.skin_tabs import SkinTabs


class TrimTests(TestCase):
    def setUp(self):
        self.path = self.enterContext(TemporaryDirectory())
        self.scope = ('viewer', 1)
        self.pins = [Playlist(i, f'Queue {i}', 'viewer', True, (Title('movie', i, 'Night'),))
                     for i in range(1, 101)]
        self.editor = self.reopen()
        self.rows = self.editor.rows
        for key in range(100, 0, -1):
            self.rows.pin(key)
        self.rows.hide(99)
        self.rows.move(1, 0)
        self.editor.save()
        self.tabs = SkinTabs(self.editor)
        self.tabs.press('left')
        self.tabs.press('down')

    def reopen(self):
        return SavedHome(self.path, PlaylistCatalogue('viewer', 1, self.pins, lambda: self.scope))

    def dialog(self, *replies):
        self.pages = []
        answers = iter(replies)

        def prompt(view):
            self.pages.append(view)
            return next(answers)

        return self.tabs.press('select', prompt=prompt).state

    def test_two_replies_limit_home_in_pin_order_and_keep_hidden_rows_across_restart(self):
        catalogue = self.rows._snapshot()
        with (patch.object(catalogue, 'preview') as preview,
              patch.object(catalogue, '_pin_headers', wraps=catalogue._pin_headers) as headers):
            self.assertEqual(self.dialog(('keep_through', 98), 'apply'), 'changed')
            self.assertEqual([page.selected for page in self.pages], [99, 3])
            self.assertEqual(headers.call_count, 2)
            self.assertEqual(len(self.reopen().rows.home()), 99)
            self.assertTrue(self.tabs.save())
            preview.assert_not_called()
        saved = self.reopen()
        self.assertEqual([row.id for row in saved.rows.home()], [1, 100, 98])
        self.assertEqual(len(saved.rows.settings()), 100)
        self.assertEqual(SkinTabs(saved).press('down').window.rows[0].list_id, 1)

    def test_keep_through_on_page_two_retains_earlier_edits_and_allows_exceptions(self):
        self.assertEqual(self.dialog(100, 'next', ('keep_through', 90), 87, 'apply'), 'changed')
        self.assertEqual([page.selected for page in self.pages], [99, 98, 98, 10, 11])
        self.assertEqual([row.id for row in self.rows.home()], [1, *range(98, 89, -1), 87])

    def test_filtered_hidden_offpage_and_cancel_leave_original_checks(self):
        before = self.rows.settings()
        for actions in [(('filter', 'Queue 100'), ('keep_through', 100)),
                        (('keep_through', 99),), (('keep_through', 80),),
                        (('keep_through', True),), (('keep_through', 98), 'back')]:
            with self.subTest(actions=actions):
                self.assertEqual(self.dialog(*actions), 'cancelled')
                self.assertEqual(self.rows.settings(), before)
        self.dialog(('filter', 'Queue'), 'back')
        self.assertFalse(self.pages[-1].can_trim)

    def test_access_change_during_review_cannot_apply_remaining_checks(self):
        def prompt(view):
            if view.selected == 99:
                return ('keep_through', 98)
            self.scope = ('other', 2)
            return 'apply'

        self.assertEqual(self.tabs.press('select', prompt=prompt).state, 'stale')
        self.scope = ('viewer', 1)
        self.assertEqual(len(self.reopen().rows.home()), 99)

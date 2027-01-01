"""Check sparse Home Settings against a large synthetic catalogue."""
from unittest import TestCase
from unittest.mock import Mock, patch

from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, PlaylistError, Title


class PinBudgetTests(TestCase):
    def setUp(self):
        self.scope = ('viewer', 1)
        self.probe = Mock(return_value=self.scope)
        lists = [Playlist(i, f'List {i}', 'viewer', True, (Title('movie', i, 'Movie'),))
                 for i in range(1, 101)]
        self.source = PlaylistCatalogue(*self.scope, lists, self.probe)
        self.rows = HomeRows(self.source)

    def test_edit_and_reopen_without_listing_unpinned_headers_or_cards(self):
        with patch.object(self.source, 'find') as scan, patch.object(self.source, 'preview') as cards:
            for key in (97, 4, 8, 6, 100):
                self.rows.pin(key)
            self.rows.hide(8)
            self.rows.move(100, 0)
            self.probe.reset_mock()
            self.assertEqual([(row.id, visible) for row, visible in self.rows.settings()],
                             [(100, True), (97, True), (4, True), (8, False), (6, True)])
            self.assertEqual(self.probe.call_count, 2)
            self.rows.unpin(4)
            self.assertEqual([row.id for row in self.rows.home()], [100, 97, 6])
            scan.assert_not_called()
            cards.assert_not_called()

    def test_last_probe_withdraws_candidate_and_hidden_pin_together(self):
        self.rows.pin(2)
        self.rows.hide(2)
        self.rows.pin(4)
        revision = self.rows.revision

        def withdraw():
            if self.probe.call_count == 2:
                self.source.revoke(2)
                self.source.revoke(99)
            return self.scope

        self.probe.reset_mock()
        self.probe.side_effect = withdraw
        with self.assertRaisesRegex(PlaylistError, 'unavailable'):
            self.rows.pin(99)
        self.assertIsNot(self.rows.revision, revision)
        self.assertEqual([row.id for row, _ in self.rows.settings()], [4])

    def test_empty_settings_still_retire_on_account_change(self):
        self.probe.side_effect = [self.scope, ('viewer', 2)]
        with self.assertRaisesRegex(PlaylistError, 'stale'):
            self.rows.settings()
        with self.assertRaisesRegex(PlaylistError, 'unavailable'):
            self.rows.pin(1)

"""Explicit synthetic artwork for the currently focused Search title page."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import Mock, call, patch

from tools import skin_unified_search as search
from tools.skin_artwork import Artwork
from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_search_remote import SearchRemote, SearchView


class SearchArtworkTests(TestCase):
    def setUp(self):
        self.probe = Mock(return_value=('viewer', 1))
        titles = tuple(Title('movie', i, f'Night {i}') for i in range(1, 42))
        listing = Playlist(5, 'Night', 'viewer', True, titles)
        self.catalogue = PlaylistCatalogue('viewer', 1, [listing], self.probe)
        self.rows = HomeRows(self.catalogue)
        self.remote = SearchRemote(self.rows)
        self.remote.edit(401, 'Night')
        self.first = self.remote.flush()
        self.read = Mock(side_effect=lambda kind, number: number)
        self.cancelled = Mock(return_value=False)

    def decorate(self, view):
        return self.remote.artwork(view, read=self.read, cancelled=self.cancelled)

    def test_only_visible_page_focus_first_without_search_or_focus_change(self):
        self.remote.jump(2)
        view = self.remote.press('right')
        with (patch.object(self.catalogue, 'search_titles') as local,
              patch.object(search, '_trakt_page') as scan):
            self.assertEqual(self.decorate(view), Artwork('ready', tuple(range(21, 41))))
            self.assertEqual(self.read.call_args_list[0], call('movie', 22))
            self.assertCountEqual(self.read.call_args_list, [call('movie', i) for i in range(21, 41)])
            self.assertEqual(self.remote.flush(), view)
            local.assert_not_called()
            scan.assert_not_called()

    def test_explicit_response_preserves_kind_and_placeholders_without_rescan(self):
        self.remote.press('down')
        fixture = (Title('show', 1, 'Night'), Title('movie', 1, 'Night'))
        self.remote.press('select', fixture=fixture)
        view = self.remote.press('right')
        self.read.side_effect = [None, 17]
        with patch.object(search, '_trakt_page') as scan:
            self.assertEqual(self.decorate(view), Artwork('ready', (17, None)))
            self.assertEqual(self.read.call_args_list, [call('movie', 1), call('show', 1)])
            scan.assert_not_called()

    def test_equal_views_details_lists_filter_and_edits_cannot_authorize_reads(self):
        for stale in (None, replace(self.first)):
            self.assertEqual(self.decorate(stale), Artwork('stale'))
        view = self.remote.flush()
        self.assertEqual(self.decorate(self.first), Artwork('stale'))
        self.remote.press('select')
        self.assertEqual(self.decorate(view), Artwork('stale'))
        view = self.remote.press('back')
        self.remote.matching_lists()
        self.assertEqual(self.decorate(view), Artwork('stale'))
        self.remote.press('back')
        self.assertEqual(self.decorate(self.remote.press('up')), Artwork('stale'))
        view = self.remote.press('down')
        self.remote.edit(401, 'Day')
        self.assertEqual(self.decorate(view), Artwork('stale'))
        self.remote.close()
        self.assertEqual(self.decorate(view), Artwork('closed'))
        self.cancelled.assert_not_called()
        self.read.assert_not_called()

    def test_nested_input_blocked_and_cancellation_allows_retry(self):
        view = self.remote.jump(3)
        nested = []

        def read(*args):
            nested.append((self.decorate(view), self.remote.press('back'),
                           self.remote.edit(401, 'Day'), self.remote.close()))
            return 7

        self.read.side_effect = read
        self.cancelled.side_effect = [False, True]
        self.assertEqual(self.decorate(view), Artwork('cancelled'))
        self.assertEqual(nested, [(Artwork('busy'), SearchView('busy'), False, False)])
        self.cancelled.side_effect = None
        self.assertEqual(self.decorate(view), Artwork('ready', (7,)))

    def test_profile_change_before_work_skips_both_callbacks(self):
        self.probe.return_value = ('viewer', 2)
        self.assertEqual(self.decorate(self.first), Artwork('stale'))
        self.cancelled.assert_not_called()
        self.read.assert_not_called()

    def test_shared_rows_block_nested_work_and_release_after_cancellation(self):
        other = SearchRemote(self.rows)
        other.edit(401, 'Night 41')
        view = other.flush()
        nested = []

        def stop():
            nested.append(other.artwork(view, read=self.read, cancelled=self.cancelled))
            return True

        self.assertEqual(self.remote.artwork(self.first, read=self.read, cancelled=stop), Artwork('cancelled'))
        self.assertEqual(nested, [Artwork('busy')])
        self.read.assert_not_called()
        self.assertEqual(other.artwork(view, read=self.read, cancelled=self.cancelled), Artwork('ready', (41,)))

    def test_final_probe_profile_loss_discards_prepared_slots(self):
        view = self.remote.jump(3)

        def check():
            if self.read.called:
                self.probe.return_value = ('viewer', 2)
            return False

        self.cancelled.side_effect = check
        self.assertEqual(self.decorate(view), Artwork('stale'))
        self.read.assert_called_once_with('movie', 41)

    def test_revision_changed_by_cancel_probe_prevents_read(self):
        self.cancelled.side_effect = lambda: self.rows.pin(5) or False
        self.assertEqual(self.decorate(self.first), Artwork('stale'))
        self.read.assert_not_called()

    def test_withdrawal_in_reader_discards_response_and_stops(self):
        self.remote.press('down')
        fixture = tuple(Title('show', i, 'Night') for i in (1, 2))
        view = self.remote.press('select', fixture=fixture)
        self.read.side_effect = lambda *_: self.catalogue.revoke(5) or 7
        self.assertEqual(self.decorate(view), Artwork('stale'))
        self.read.assert_called_once_with('show', 1)
        self.cancelled.assert_called_once_with()

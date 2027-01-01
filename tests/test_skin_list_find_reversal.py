"""Reverse a My List Find without rescanning the gap between distant hits."""
from unittest import TestCase
from unittest.mock import Mock, patch

from tools.skin_home import HomeRows
from tools.skin_list_remote import ListRemote
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title


class ListFindReversalTests(TestCase):
    def open_list(self, items, *, movies=False):
        self.scope = ('viewer', 1)
        self.probe = Mock(return_value=self.scope)
        row = Playlist(1, 'List', 'viewer', True, items)
        self.source = PlaylistCatalogue(*self.scope, [row], self.probe)
        self.rows = HomeRows(self.source)
        self.remote = ListRemote(self.rows)
        self.remote.press('down')
        if movies:
            self.remote.press('right')
        self.remote.press('down')
        self.remote.press('select')

    def test_ten_round_trips_recheck_access_and_reopen_only_the_destination(self):
        self.open_list(tuple(Title('movie', i, 'Straße' if i in (1, 2000) else 'Cove')
                             for i in range(1, 2001)))
        first = self.remote.find_title('STRASSE')
        last = self.remote.find_next()
        self.assertEqual((first.page, first.focus, last.page, last.focus), (1, 0, 100, 19))
        self.probe.reset_mock()
        with (patch.object(self.source, '_preview_previous', side_effect=AssertionError),
              patch.object(self.source, '_preview_match', side_effect=AssertionError),
              patch.object(self.source, 'preview', wraps=self.source.preview) as read):
            for _ in range(10):
                self.assertEqual(self.remote.find_previous(), first)
                self.assertEqual(self.remote.find_next(), last)
            self.assertEqual([call.kwargs['page'] for call in read.call_args_list], [1, 100] * 10)
            self.assertEqual(self.probe.call_count, 120)
        self.assertEqual(self.remote.pin(last.preview).state, 'invalid')
        self.assertEqual(self.rows.settings(), ())

    def test_reversing_a_wrap_preserves_both_filtered_and_mixed_positions(self):
        self.open_list(tuple(Title(kind, i, 'Bay' if i in (3, 20, 41) else 'Cove')
                             for i in range(1, 42) for kind in ('show', 'movie')), movies=True)
        first = self.remote.find_title('Bay')
        last = self.remote.find_previous()
        self.assertEqual(self.remote.find_title(' BAY '), first)
        middle = self.remote.find_next()
        self.assertEqual((middle.page, middle.focus), (1, 19))
        self.assertEqual(self.remote.find_next(), last)
        self.assertEqual(self.remote.find_next(), first)
        self.assertEqual(self.remote.find_previous(), last)
        mixed = self.remote.filter_preview(301)
        self.assertEqual((mixed.page, mixed.focus), (5, 1))
        self.assertEqual(mixed.preview.cards[mixed.focus][:2], ('movie', 41))
        self.assertEqual(self.remote.find_next().state, 'invalid')

    def test_only_match_stays_put_until_query_changes(self):
        self.open_list(tuple(Title('movie', i, f'Row {i}') for i in range(1, 101)))
        only = self.remote.find_title('Row 100')
        self.assertEqual(self.remote.find_next(), only)
        self.probe.reset_mock()
        with (patch.object(self.source, '_preview_previous', side_effect=AssertionError),
              patch.object(self.source, '_preview_match', side_effect=AssertionError)):
            self.assertEqual(self.remote.find_next(), only)
            self.assertEqual(self.remote.find_previous(), only)
            self.assertEqual(self.probe.call_count, 4)
        self.assertEqual(self.remote.find_title('Row 2').focus, 1)
        wrapped = self.remote.find_previous()
        self.assertEqual((wrapped.page, wrapped.focus, wrapped.preview.cards[wrapped.focus][1]), (2, 8, 29))
        self.assertFalse(self.remote.find_title('Missing').matched)
        self.assertEqual(self.remote.find_previous().state, 'invalid')

    def test_revoke_during_reverse_discards_both_positions(self):
        for stage in (2, 6):
            with self.subTest(stage=stage):
                self.open_list(tuple(Title('movie', i, 'Bay' if i != 1 else 'Cove') for i in range(1, 22)))
                first = self.remote.find_title('Bay')
                self.remote.find_previous()
                self.probe.reset_mock()

                def withdraw():
                    if self.probe.call_count == stage:
                        self.source.revoke(1)
                    return self.scope

                self.probe.side_effect = withdraw
                self.assertEqual(self.remote.find_next().state, 'selection_lost')
                self.assertEqual(self.remote.find_previous().state, 'invalid')
                self.assertEqual(self.remote.pin(first.preview).state, 'invalid')

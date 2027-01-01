"""Find titles inside a single synthetic My List or Search preview."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import Mock, patch

from test_skin_reference import REFERENCE, SCOPE
from tools import skin_unified_search
from tools.skin_home import HomeRows
from tools.skin_list_remote import ListRemote, ListView
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_search_remote import SearchRemote, SearchView


class PreviewFindTests(TestCase):
    def setUp(self):
        self.probe = Mock(return_value=SCOPE)
        entries = tuple(Title('show' if i % 2 else 'movie', i, f'Night {i}') for i in range(1, 1984))
        self.listing = Playlist(21, 'Night', 'Guest_1-a', False, entries)
        other = Playlist(22, 'Other', 'viewer', True, (Title('movie', 1, 'Night 1983'),))
        self.source = PlaylistCatalogue(*SCOPE, [self.listing, other], self.probe)
        self.rows = HomeRows(self.source)
        self.remote = ListRemote(self.rows)
        self.read = self.enterContext(patch.object(self.source, 'preview', wraps=self.source.preview))

    def open(self):
        self.remote.press('down')
        self.header = self.remote.press('down')
        first = self.remote.press('select')
        self.probe.reset_mock()
        self.read.reset_mock()
        return first

    def test_distant_title_scans_only_its_list_and_projects_only_the_destination(self):
        first = self.open()
        with patch.object(self.source, '_preview_match', wraps=self.source._preview_match) as scan, \
                patch.object(self.source, 'search_titles', side_effect=AssertionError):
            found = self.remote.find_title('  nIGht 1983 ')
            self.assertEqual((found.page, found.focus, found.matched), (100, 2, True))
            self.assertEqual(found.preview.cards[found.focus], ('show', 1983, 'Night 1983'))
            self.assertEqual(self.probe.call_count, 6)
            self.read.assert_called_once_with(21, 'all', page=100)
            scan.assert_called_once()
        self.assertEqual(self.remote.pin(first.preview).state, 'invalid')
        self.assertEqual(self.remote.press('back'), self.header)
        self.assertEqual(self.rows.settings(), ())

        # Return to the filter for a fresh sequential run. Selecting the
        # same header immediately would restore page 100.
        self.assertEqual(self.remote.press('back'), ListView('filter', 301))
        self.assertEqual(self.remote.press('down'), self.header)
        self.assertEqual(self.remote.press('select'), first)
        self.probe.reset_mock()
        self.read.reset_mock()
        for _ in range(99):
            sequential = self.remote.press('right')
        self.assertEqual(sequential.preview, found.preview)
        self.assertEqual((self.read.call_count, self.probe.call_count), (99, 396))

    def test_repeating_query_advances_and_wraps_without_losing_page_on_miss_or_cancel(self):
        self.open()
        first = self.remote.find_title('Night 198')
        self.assertEqual((first.page, first.focus), (10, 17))
        second = self.remote.find_title(' NIGHT 198 ')
        self.assertEqual((second.page, second.focus), (99, 19))
        third = self.remote.find_title('night 198')
        self.assertEqual((third.page, third.focus), (100, 0))
        self.read.reset_mock()
        last = self.remote.find_title('night 1983')
        self.assertEqual(self.remote.pick_page(lambda *_: None), last)
        self.assertEqual(self.remote.find_title('not here'), replace(last, matched=False))
        self.assertEqual(self.remote.find_title('Night 1983'), last)
        self.read.assert_not_called()
        self.assertEqual(self.remote.find_title('Night 198'), first)
        for _ in range(4):
            self.remote.find_title('Night 198')
        self.assertEqual(self.remote.find_title('Night 198'), first)
        self.assertEqual(self.remote.press('right').focus, None)

    def test_search_filters_before_matching_and_back_restores_original_query_and_card(self):
        search = SearchRemote(self.rows)
        with patch.object(skin_unified_search, '_trakt_page') as lookup:
            search.edit(402, 'Night')
            search.flush()
            search.jump(3)
            card = search.press('right')
            self.assertEqual(search.find_title('Night 84'), replace(card, matched=True))
            header = search.matching_lists()
            self.assertEqual(search.find_title('Night 1982'), SearchView('invalid'))
            first = search.press('select')
            self.read.reset_mock()
            self.assertEqual(search.find_title('Night 1983'), replace(first, matched=False))
            result = search.find_title('Night 1982')
            self.assertEqual((result.page, result.focus, result.matched), (50, 10, True))
            self.assertEqual(result.preview.cards[10][:2], ('movie', 1982))
            self.read.assert_called_once_with(21, 'movie', page=50)
            self.assertEqual(search.press('back'), header)
            self.assertEqual(search.press('back'), card)
            lookup.assert_not_called()
        self.assertEqual(self.rows.settings(), ())

    def test_reference_keeps_public_binding_until_explicit_pin(self):
        for key in ('down', 'left', 'left'):
            self.remote.press(key)
        self.remote.open_reference(REFERENCE)
        found = self.remote.find_title('Night 1983')
        self.assertEqual((found.focus, found.preview.owned), (2, False))
        self.assertEqual(self.rows.settings(), ())
        self.assertEqual(self.remote.pin(found.preview).state, 'pinned')
        self.assertEqual(self.remote.press('back'), ListView('filter', 304))
        self.assertEqual([row.id for row in self.rows.home()], [21])

    def test_missing_or_malformed_input_does_not_scan_or_move(self):
        self.open()
        for query in ('', '  ', 'a' * 129, None, 'a\nb', 1):
            self.assertEqual(self.remote.find_title(query).state, 'invalid')
        self.probe.assert_not_called()
        self.read.assert_not_called()
        self.assertEqual(self.remote.press('back'), self.header)

    def test_loss_during_match_or_destination_clears_preview_and_search(self):
        for stage in (2, 6):
            with self.subTest(stage=stage):
                source = PlaylistCatalogue(*SCOPE, [self.listing], self.probe)
                search = SearchRemote(HomeRows(source))
                search.edit(401, 'Night')
                search.flush()
                search.matching_lists()
                search.press('select')
                self.probe.reset_mock()

                def withdraw():
                    if self.probe.call_count == stage:
                        source.revoke(21)
                    return SCOPE

                self.probe.side_effect = withdraw
                self.assertEqual(search.find_title('Night 1983'), SearchView('selection_lost'))
                self.assertEqual(search.flush(), SearchView('input'))
                self.probe.side_effect = None

    def test_refresh_during_scan_cannot_redirect_the_found_slot(self):
        self.open()
        replacement = PlaylistCatalogue(*SCOPE, [replace(self.listing, creator='other')], lambda: SCOPE)

        def refresh():
            self.probe.side_effect = None
            self.rows.refresh(replacement)
            return SCOPE

        self.probe.side_effect = refresh
        self.assertEqual(self.remote.find_title('Night 1983'), ListView('selection_lost', 301))
        self.read.assert_not_called()

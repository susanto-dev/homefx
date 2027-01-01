"""Only the chosen local title needs a label while the results page is hidden."""
from unittest import TestCase
from unittest.mock import Mock, patch

from tools import skin_unified_search as search
from tools.skin_home import HomeRows
from tools.skin_playlists import ListingInfo, Playlist, PlaylistCatalogue, PlaylistError, Title
from tools.skin_search_details import SearchPanel, search_panel


class LocalDetailTests(TestCase):
    def setUp(self):
        self.profile = ('viewer', 4)
        self.probe = Mock(return_value=self.profile)
        first = tuple(Title('movie', i, f'Night {i}') for i in range(1, 21))
        shows = tuple(Title('show', i, f'Night {i}') for i in range(1, 20))
        self.movie = Title('movie', 31, 'Night [Alias] $', ListingInfo('Selected [movie]'))
        lists = [
            Playlist(1, 'Opening', 'viewer', True, first),
            Playlist(2, 'Mixed', 'viewer', True, shows + (Title('movie', 31, 'Other'),)),
            Playlist(3, 'Later', 'viewer', True, (self.movie, Title('show', 31, 'Night series'))),
        ]
        self.catalogue = PlaylistCatalogue(*self.profile, lists, self.probe)
        self.rows = HomeRows(self.catalogue)
        self.page = search.local_search(self.rows, 401, 'night', page=2)
        self.details = self.page.select(self.rows, 'movie', 31)
        self.probe.reset_mock()

    def test_panel_and_card_use_matching_alias_then_back_formats_entire_page(self):
        with patch.object(search, '_plain', wraps=search._plain) as labels:
            panel = search_panel(self.rows, self.details)
            self.assertEqual((panel.title, panel.description), ('Night (Alias) ＄', 'Selected (movie)'))
            self.assertEqual(self.details.card(self.rows), ('movie', 31, panel.title))
            self.assertEqual([call.args[0] for call in labels.call_args_list], [self.movie.title] * 2)
            labels.reset_mock()
            self.assertEqual(self.details.return_focus(self.rows), (self.page, 19))
            self.assertEqual(labels.call_count, 20)

    def test_last_probe_withdrawal_moves_movie_off_page_even_though_title_still_matches(self):
        def withdraw():
            if self.probe.call_count == 2:
                self.catalogue.revoke(1)
            return self.profile

        self.probe.side_effect = withdraw
        with self.assertRaisesRegex(PlaylistError, '^selection_lost$'):
            self.details.card(self.rows)
        self.assertEqual(search_panel(self.rows, self.details), SearchPanel('unavailable'))
        fresh = search.local_search(self.rows, 401, 'night')
        self.assertEqual(fresh.cards[19], self.page.cards[19])

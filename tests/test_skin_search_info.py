"""Show existing synthetic metadata only after the viewer opens a result."""
from unittest import TestCase
from unittest.mock import Mock, patch

from tools import skin_search_details as panels
from tools.skin_home import HomeRows
from tools.skin_playlists import ListingInfo, Playlist, PlaylistCatalogue, Title
from tools.skin_typing import TypingSearch


class SearchInfoTests(TestCase):
    def setUp(self):
        self.profile = Mock(return_value=('viewer', 4))
        self.movie = Title('movie', 3, 'Star', ListingInfo('[B] $INFO[x]\nMoon', 7.2, 11))
        self.show = Title('show', 3, 'Star', ListingInfo('Series'))
        listing = Playlist(1, 'Row', 'viewer', True, (self.movie, self.show))
        self.catalogue = PlaylistCatalogue('viewer', 4, [listing], self.profile)
        self.rows = HomeRows(self.catalogue)
        self.tab = TypingSearch(self.rows)
        self.tab.edit(401, 'star')

    def test_format_only_selected_identity_without_more_catalogue_reads(self):
        with patch.object(panels, '_description', wraps=panels._description) as render:
            page = self.tab.flush()
            movie = page.select(self.rows, 'movie', 3)
            render.assert_not_called()
            with patch.object(self.catalogue, 'search_titles', wraps=self.catalogue.search_titles) as read:
                panel = panels.search_panel(self.rows, movie)
                self.assertEqual(read.call_count, 1)
            self.assertEqual(panel.description, '(B) ＄INFO(x) Moon\n\nTrakt rating: 7.2/10 (11 votes).')
            self.assertNotIn('Moon', repr(panel))
            render.assert_called_once()
            show = page.select(self.rows, 'show', 3)
            panel = panels.search_panel(self.rows, show)
            self.assertEqual(panel.description, 'Series')
            self.assertEqual(panel.actions, ('Choose episode',))
            self.assertEqual(panels.search_panel(self.rows, movie).state, 'unavailable')

    def test_explicit_response_cannot_inherit_local_description_and_back_restores_it(self):
        self.tab.flush()
        page = self.tab.search_trakt((Title('movie', 3, 'Star', ListingInfo('x' * 4097, 8, 0)),))
        result = page.select(self.rows, 'movie', 3)
        self.assertEqual(panels.search_panel(self.rows, result).description, '')
        local = page.back(self.rows).select(self.rows, 'movie', 3)
        self.assertIn('Moon', panels.search_panel(self.rows, local).description)
        self.assertEqual(panels.search_panel(self.rows, result).description, '')

    def test_profile_loss_removes_description(self):
        movie = self.tab.flush().select(self.rows, 'movie', 3)
        self.profile.return_value = ('other', 5)
        self.assertEqual(panels.search_panel(self.rows, movie), panels.SearchPanel('unavailable'))

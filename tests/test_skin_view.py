"""Follow the real prototype's navigation IDs into fabricated catalogue rows."""
from pathlib import Path
import unittest
from xml.etree import ElementTree

from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_view import playlist_view


class PlaylistFocusTests(unittest.TestCase):
    def setUp(self):
        layout = Path(__file__).resolve().parents[1] / 'skin/1080i/Home.xml'
        self.controls = {int(node.get('id')): node for node in
                         ElementTree.parse(layout).findall(".//control[@type='button']")}
        self.owner = ('owner', 1)
        movie = Title('movie', 1, 'Paper Aurora')
        show = Title('show', 1, 'Harbor Lights West')
        self.catalogue = PlaylistCatalogue('owner', 1, [
            Playlist(1, 'Harbor [B]$INFO[test]', 'other', False, (movie, show)),
            Playlist(2, 'Sunday picks', 'owner', True, (show,)),
        ], lambda: self.owner)
        self.rows = HomeRows(self.catalogue)

    def down(self, tab):
        return int(self.controls[tab].findtext('ondown'))

    def test_private_and_public_controls_match_the_my_list_rail(self):
        control = self.down(102)
        for _ in range(3):
            control = int(self.controls[control].findtext('onright'))
        self.assertEqual(self.controls[control].findtext('label'), 'Public playlists')
        public = playlist_view(self.rows, control)
        self.assertEqual(public.selected_id, 1)
        self.assertIn('other · Public', public.labels[0])
        self.assertNotRegex(public.labels[0], r'[$\[\]]')
        private = playlist_view(self.rows, int(self.controls[control].findtext('onright')))
        self.assertEqual(private.selected_id, 2)
        self.assertIn('owner · Private', private.labels[0])

    def test_return_to_home_after_reorder_and_revocation(self):
        home = self.down(101)
        self.assertEqual(playlist_view(self.rows, home).state, 'empty')
        self.rows.pin(1)
        self.rows.pin(2)
        previous = playlist_view(self.rows, home).selected_id
        self.rows.move(1, 1)
        self.assertEqual(playlist_view(self.rows, home, previous=previous).focus, 1)
        self.catalogue.revoke(1)
        lost = playlist_view(self.rows, home, previous=previous)
        self.assertEqual((lost.state, lost.focus, lost.selected_id), ('selection_lost', None, None))
        self.assertNotIn('Harbor', repr(lost.labels))

    def test_search_filters_and_disconnect_replace_private_labels(self):
        search = self.down(103)
        self.assertEqual(playlist_view(self.rows, search, query='Sunday').selected_id, 2)
        movies = int(self.controls[search].findtext('onright'))
        self.assertEqual(playlist_view(self.rows, movies, query='Sunday').state, 'empty')
        self.owner = ('replacement', 1)
        stale = playlist_view(self.rows, search, query='Sunday')
        self.assertEqual((stale.state, stale.labels, stale.focus), ('unavailable', (), None))
        self.assertEqual(playlist_view(self.rows, 104).state, 'invalid')

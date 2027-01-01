"""A public preview still checks access around every swatch on a settled strip."""
from unittest import TestCase
from unittest.mock import Mock, patch

from tools.skin_artwork import Artwork
from tools.skin_home import HomeRows
from tools.skin_list_remote import ListRemote
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_view import _plain


class ReferenceArtworkCostTests(TestCase):
    def setUp(self):
        self.probe = Mock(return_value=('viewer', 2))
        movies = tuple(Title('movie', n, f'Film {n}') for n in range(1, 21))
        row = Playlist(7, '[Public] $', 'creator', False, movies)
        self.catalogue = PlaylistCatalogue('viewer', 2, [row], self.probe)
        self.remote = ListRemote(HomeRows(self.catalogue))
        for key in ('down', 'left', 'left'):
            self.remote.press(key)
        self.remote.open_reference('https://trakt.tv/users/creator/lists/7')
        self.hit = self.remote.find_title('Film 11')
        self.probe.reset_mock()

    def show(self, read, cancelled=lambda: False):
        return self.remote.artwork(self.hit, read=read, cancelled=cancelled, featured=True)

    def test_one_heading_check_across_twenty_posters_keeps_every_access_probe(self):
        read = Mock(side_effect=lambda _, key: key)
        with patch('tools.skin_list_remote._plain', wraps=_plain) as render:
            result = self.show(read)
        self.assertEqual(result.row.featured, ('Film 11', 'Movie', 11))
        self.assertEqual(result.slots, tuple(range(1, 21)))
        self.assertEqual([c.args[1] for c in read.call_args_list[:3]], [11, 10, 12])
        self.assertEqual(self.probe.call_count, 84)
        self.assertLessEqual(render.call_count, 1)

    def test_last_read_can_revoke_the_whole_strip(self):
        def withdraw(_, key):
            if key == 1:
                self.catalogue.revoke(7)
            return key

        self.assertEqual(self.show(withdraw), Artwork('stale'))
        read = Mock()
        self.assertEqual(self.show(read), Artwork('stale'))
        read.assert_not_called()

    def test_cancel_after_first_read_drops_partial_strip_and_keeps_focus(self):
        read = Mock(return_value=11)
        self.assertEqual(self.show(read, lambda: read.called), Artwork('cancelled'))
        read.assert_called_once_with('movie', 11)
        self.assertEqual(self.show(read).row.focus, 10)

"""Preserve text and selection while formatting a full four-row Home window."""
from unittest import TestCase
from unittest.mock import Mock, patch

from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_view import HomeWindow, home_window


class WindowLabelTests(TestCase):
    def setUp(self):
        self.scope = 'viewer', 4
        self.profile = Mock(return_value=self.scope)
        raw = '天の川 · Écho [B] $INFO[title] 🌙'
        self.display = '天の川 · Écho (B) ＄INFO(title) 🌙'
        movies = (Title('movie', 1, raw), Title('movie', 2, self.display),
                  Title('movie', 3, '[[$$]]' + '🌙' * 250))
        movies += tuple(Title('movie', i, f'Film {i}') for i in range(4, 101))
        pins = tuple(Playlist(i, f'{raw} {i}', 'viewer', True, movies) for i in range(1, 101))
        self.catalogue = PlaylistCatalogue(*self.scope, pins, self.profile)
        self.rows = HomeRows(self.catalogue)
        for pin in pins:
            self.rows.pin(pin.id)
        self.profile.reset_mock()

    def show(self):
        return home_window(self.rows, 202, first=97, count=4)

    def test_identical_display_labels_keep_distinct_ids_and_unchanged_source_text(self):
        with patch.object(self.catalogue, 'preview', wraps=self.catalogue.preview) as read:
            result = self.show()
        self.assertEqual([call.args[0] for call in read.call_args_list], [97, 98, 99, 100])
        self.assertEqual(self.profile.call_count, 12)
        for number, row in enumerate(result.rows, 97):
            self.assertEqual(row.heading, f'{self.display} {number} · viewer · Private')
            self.assertEqual(len(row.cards), 20)
            self.assertEqual(row.cards[:3], (('movie', 1, self.display), ('movie', 2, self.display),
                                             ('movie', 3, '((＄＄))' + '🌙' * 250)))
            self.assertEqual(row.cards[-1], ('movie', 20, 'Film 20'))
        self.assertIn('$INFO[title]', self.rows.open_row(100)[0].title)

    def test_final_account_check_discards_the_entire_formatted_window(self):
        self.profile.side_effect = [self.scope] * 11 + [('other', 4)]
        self.assertEqual(self.show(), HomeWindow('unavailable'))

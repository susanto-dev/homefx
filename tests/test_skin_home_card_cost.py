"""Only the selected Home title needs display text during recording checks."""
from unittest import TestCase
from unittest.mock import Mock, patch

from test_skin_resume import NOW
from test_skin_seasons import aired
from test_skin_source import EPISODE, local
from tools import skin_view
from tools.skin_episodes import SeriesSnapshot
from tools.skin_home import HomeRows
from tools.skin_playlists import ListingInfo, Playlist, PlaylistCatalogue, Title
from tools.skin_remote import HomeRemote
from tools.skin_source import SkinSource
from tools.skin_subtitles import select_subtitle


class HomeCardCostTests(TestCase):
    def setUp(self):
        self.probe = Mock(return_value=('viewer', 4))
        movies = tuple(Title('movie', n, f'Film {n} ' + 'É [clip] $' * 21) for n in range(100, 2098))
        items = movies + (Title('movie', 8, 'Film 8'), Title('show', 8, 'Orbit [$]', ListingInfo('A [show]')))
        lists = [Playlist(1, 'Library', 'viewer', True, items), Playlist(2, 'Hidden', 'viewer', True, ())]
        self.catalogue = PlaylistCatalogue('viewer', 4, lists, self.probe)
        rows = HomeRows(self.catalogue)
        rows.pin(1)
        rows.pin(2)
        rows.hide(2)
        self.remote = HomeRemote(rows)
        self.remote.press('down')
        self.target = self.remote.find_title('Orbit')
        self.assertEqual((self.target.window.page, self.target.card), (100, 19))
        self.source = SkinSource(rows, lambda: False, tracks=('en', 'fr'))
        self.probe.reset_mock()

    def test_episode_and_subtitle_checks_skip_neighbour_labels_until_full_return(self):
        series = Mock(return_value=SeriesSnapshot('viewer', 4, NOW, [aired(2, 3)]))
        reader = Mock(side_effect=lambda title: [local(title)])
        with patch.object(skin_view, '_plain', wraps=skin_view._plain) as labels:
            panel = self.remote.press('select').panel
            self.assertEqual(panel.title, 'Orbit (＄)')
            self.assertIn('A (show)', panel.description)
            self.assertTrue(self.remote.choose_episode(panel, series, lambda _: 0, episode_key=(2, 3)))
            self.assertEqual(self.remote.request_sources(panel, self.source, requested=True, scope='local',
                                                         local=reader, picker=lambda *_: 0), 'accepted')
            reader.assert_called_once_with(EPISODE)
            handle = self.source.local_callbacks
            handle.callback('onAVStarted')()
            self.assertEqual(select_subtitle(self.source, handle, lambda _: 1, requested=True).state, 'selected')
            self.assertEqual(self.source.selected_tracks, (1,))
            self.assertEqual((labels.call_count, self.probe.call_count, series.call_count), (63, 454, 7))
            self.assertTrue(all(call.args == ('Orbit [$]',) for call in labels.call_args_list))
            labels.reset_mock()
            handle.callback('onPlayBackStopped')()
            self.assertEqual(self.remote.take_focus(handle), self.target)
            self.assertEqual(labels.call_count, 22)

    def test_hidden_pin_loss_on_final_card_probe_prevents_details(self):
        def withdraw():
            if self.probe.call_count == 6:
                self.catalogue.revoke(2)
            return 'viewer', 4

        self.probe.side_effect = withdraw
        self.assertEqual(self.remote.press('select').state, 'selection_lost')
        self.assertIsNone(self.remote.panel)

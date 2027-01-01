"""A standalone Search show remains checked through source choice and resume."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import Mock, patch

from test_skin_resume import NOW, REMOTE
from test_skin_seasons import aired
from test_skin_source import EPISODE, local
from tools.skin_episodes import SeriesSnapshot, choose_episode
from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_progress import ProgressSnapshot
from tools.skin_resume import observe_landing, resume_local
from tools.skin_search_details import request_sources, search_panel
from tools.skin_source import SkinSource
from tools.skin_unified_search import local_search


class LocalEpisodeProjectionTests(TestCase):
    def setUp(self):
        self.probe = Mock(return_value=('viewer', 4))
        lists = [Playlist(i, f'List {i}', 'viewer', True,
                          tuple(Title('show', j, f'Show {j}') for j in range(i * 2000 - 1999, i * 2000 + 1)))
                 for i in range(1, 6)]
        self.catalogue = PlaylistCatalogue('viewer', 4, lists, self.probe)
        self.rows = HomeRows(self.catalogue)
        self.page = local_search(self.rows, 403, 'Show', page=500)
        self.show = self.page.select(self.rows, 'show', 10000)
        self.series = [dict(aired(2, 3), show_id=10000, title='Orbit')]
        self.read = Mock(return_value=SeriesSnapshot('viewer', 4, NOW, self.series))
        self.probe.reset_mock()

    def choose(self, picker=lambda _: 0):
        return choose_episode(self.rows, self.show, self.read, picker, episode_key=(2, 3), show_titles=True)

    def test_named_episode_to_resume_landing_and_return_on_page_500(self):
        source = SkinSource(self.rows, lambda: False)
        identity = dict(EPISODE, show_trakt_id=10000)
        reader = Mock(side_effect=lambda title: [local(title)])
        view = ProgressSnapshot('viewer', 4, identity, 'cut', 7200, NOW, trakt=replace(REMOTE, identity=identity))
        progress = Mock(return_value=view)
        with patch.object(self.catalogue, '_title_matches', wraps=self.catalogue._title_matches) as scan:
            choice = self.choose()
            panel = search_panel(self.rows, self.show, view, episode=choice)
            self.assertEqual((panel.episode, panel.episode_title), ('S2E3', 'Orbit'))
            self.assertEqual(request_sources(source, self.show, requested=True, episode=choice, local=reader,
                                             supplied=None, cloud=None, scope='local', picker=lambda *_: 0), 'accepted')
            reader.assert_called_once_with(identity)
            handle = source.local_callbacks
            handle.callback('onAVStarted')()
            self.assertEqual(resume_local(source, handle, started_ns=0, as_of=NOW, read=progress, prompt=lambda *_: 0),
                             ('resume', 2400))
            handle.sample(2400, 7200)()
            self.assertTrue(observe_landing(source, handle, 1))
            handle.callback('onPlayBackStopped')()
            self.assertEqual(source.take_focus(handle), (self.page, 19))
            self.assertEqual((scan.call_count, self.probe.call_count, self.read.call_count, progress.call_count),
                             (4, 210, 11, 3))

    def test_withdrawal_in_episode_picker_blocks_the_following_series_read(self):
        def withdraw(_):
            self.catalogue.revoke(1)
            return 0

        self.assertIsNone(self.choose(withdraw))
        self.read.assert_called_once_with()

    def test_incorrect_initial_label_never_reaches_the_series_reader(self):
        self.show = replace(self.show, _label='Other')
        self.assertIsNone(self.choose())
        self.read.assert_not_called()

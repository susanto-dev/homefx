"""Follow a named episode from an explicit result through resume and a manual track choice."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import Mock

import test_skin_track_fixtures as tracks
from test_skin_resume import NOW, REMOTE
from test_skin_seasons import aired
from test_skin_source import EPISODE, FILE, local
from tools.native_playback import EventResult
from tools.skin_episodes import SeriesSnapshot
from tools.skin_playlists import Title
from tools.skin_progress import ProgressSnapshot
from tools.skin_tabs import SkinTabs
from tools.skin_tracks import LocalTracks


class EpisodeTrackReturnTests(TestCase):
    def test_confirm_name_resume_choose_second_language_match_then_restore_both_cards(self):
        flow = tracks.TrackFixtureTests()
        self.addCleanup(flow.doCleanups)
        flow.setUp()
        streams = ['en'] * 62 + ['ID', 'id']
        fixture = LocalTracks(EPISODE.copy(), FILE, streams)
        tabs = SkinTabs(flow.editor, cancelled=lambda: False, track_fixtures=(fixture,))
        for key in ('right', 'right', 'down'):
            tabs.press(key)
        search, video = tabs.active, tabs.video
        search.edit(403, 'Series')
        original = search.flush()
        action = tabs.press('down')
        lookup = Mock(return_value=(Title('show', 9, 'Series one'), Title('show', 8, 'Series two')))
        search.search_trakt(read=lookup, cancelled=lambda: False)
        card = tabs.press('right')
        panel = tabs.press('select').panel
        series = Mock(return_value=SeriesSnapshot('viewer', 4, NOW, [dict(aired(2, 3), title='Orbit')]))
        self.assertTrue(search.choose_episode(panel, series, lambda _: 0, episode_key=(2, 3), show_titles=True))
        detail = search.refresh_details(search.panel).panel
        self.assertEqual((detail.episode, detail.episode_title), ('S2E3', 'Orbit'))
        self.assertEqual(video._source.recorded, ())
        reader = Mock(side_effect=lambda identity: [local(identity)])
        state, handle = video.request(detail, requested=True, scope='local', local=reader, prompt=lambda _: 0)
        self.assertEqual(state, 'accepted')
        reader.assert_called_once_with(EPISODE)
        self.assertEqual(handle.callback('onAVStarted')(), EventResult.ACCEPTED)
        resume = ProgressSnapshot('viewer', 4, EPISODE, 'cut', 7200, NOW, trakt=replace(REMOTE, identity=EPISODE))
        self.assertEqual(video.startup(handle, started_ns=0, as_of=NOW, read=lambda: resume,
                                      picker=lambda _: 0), ('resume', 2400))
        self.assertEqual(handle.sample(2400, 7200)(), EventResult.ACCEPTED)
        self.assertTrue(video.landing(handle, 1))
        self.assertEqual(handle.callback('onPlayBackPaused')(), EventResult.ACCEPTED)
        picker = Mock(return_value=1)
        self.assertEqual(video.track(handle, picker, requested=True, compact=True, language='id').state, 'selected')
        picker.assert_called_once_with(('63. id', '64. id'), 0)
        self.assertEqual(video._source.selected_tracks, (63,))
        self.assertEqual(handle._selection.snapshot().state, 'paused')
        handle.callback('onPlayBackStopped')()
        self.assertEqual(video.take_focus(handle), card)
        self.assertEqual(tabs.press('back'), action)
        self.assertEqual(tabs.press('up'), original)
        lookup.assert_called_once_with('Series', 403)

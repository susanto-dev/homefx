"""Same local file and season number do not imply the same embedded streams."""
from unittest import TestCase
from unittest.mock import Mock

import test_skin_track_fixtures as tracks
from test_native_series import row
from test_skin_resume import NOW
from test_skin_source import EPISODE, FILE
from tools.skin_details import open_details
from tools.skin_episodes import SeriesSnapshot, choose_episode
from tools.skin_resume import resume_local
from tools.skin_source import SkinSource
from tools.skin_tracks import LocalTracks


class ReplacementTracksTests(TestCase):
    def test_corrected_episode_cannot_reuse_original_tracks_even_after_an_intervening_episode(self):
        other = dict(EPISODE, episode=4)
        for catalogue in (False, True):
            with self.subTest(catalogue=catalogue):
                flow = tracks.TrackFixtureTests()
                self.addCleanup(flow.doCleanups)
                flow.setUp()
                show = open_details(flow.rows, flow.window, 5, 'show', 8)
                if catalogue:
                    fixtures = flow.fixtures + (LocalTracks(other, FILE, ('fr',)),)
                    flow.source = SkinSource(flow.rows, lambda: False, track_fixtures=fixtures)
                else:
                    flow.source = SkinSource(flow.rows, lambda: False, tracks=['it'])

                for title, episode_id, language in ((EPISODE, 44, 'it'), (other, 45, 'fr' if catalogue else None),
                                                    (EPISODE, 46, None), (EPISODE, 44, 'it')):
                    read = Mock(return_value=SeriesSnapshot('viewer', 4, NOW, [row(title, False, episode_id)]))
                    choice = choose_episode(flow.rows, show, read, lambda _: 0)
                    handle = flow.start(title, details=show, choice=choice)
                    read.reset_mock()
                    picker = Mock(return_value=0)
                    result = flow.track(handle, picker)
                    if language:
                        self.assertEqual(result, 'selected')
                        picker.assert_called_once_with((f'1. {language}',))
                    else:
                        self.assertEqual(result, 'unavailable')
                        picker.assert_not_called()
                        progress = Mock()
                        self.assertEqual(resume_local(flow.source, handle, started_ns=0, as_of=NOW,
                                                      read=progress, prompt=picker), ('stale', None))
                        progress.assert_not_called()
                        picker.assert_not_called()
                    read.assert_not_called()
                    handle.callback('onPlayBackStopped')()
                    self.assertIsNotNone(flow.source.take_focus(handle))
                self.assertEqual(flow.source.selected_tracks, (0, 0, 0) if catalogue else (0, 0))

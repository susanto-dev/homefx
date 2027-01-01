"""An unavailable manual subtitle action still ends the startup window."""
from unittest import TestCase
from unittest.mock import Mock

import test_skin_saved_startup as saved
import test_skin_tracks as tracks
from test_skin_resume import NOW, REMOTE
from test_skin_source import MOVIE, SECOND, local
from tools.native_playback import EventResult
from tools.skin_progress import ProgressSnapshot
from tools.skin_resume import resume_local


class UnavailableStartupTests(TestCase):
    def open(self, search=False):
        flow = saved.SavedStartupTests()
        self.addCleanup(flow.doCleanups)
        flow.open(search=search)
        return flow

    def test_unavailable_manual_action_blocks_late_saved_resume_and_preserves_return(self):
        for search in (False, True):
            for action in ('track', 'subtitles'):
                with self.subTest(search=search, action=action):
                    flow = self.open(search)
                    flow.start()
                    picker = Mock()
                    control = getattr(flow.video, action)
                    result = control(flow.handle, picker if action == 'track' else None, requested=True)
                    self.assertEqual(result.state, 'unavailable')
                    if action == 'subtitles':
                        self.assertIn('Kodi', result.message)
                    picker.assert_not_called()
                    self.assertEqual(flow.decide(), saved.STALE)
                    flow.case.read.assert_not_called()
                    flow.picker.assert_not_called()
                    self.assertEqual(flow.handle.sequence, 1)
                    flow.stop()

    def test_unrequested_or_premature_action_leaves_resume_available(self):
        flow = self.open()
        flow.request()
        picker = Mock()
        self.assertEqual(flow.video.track(flow.handle, picker, requested=True).state, 'stale')
        self.assertEqual(flow.handle.callback('onAVStarted')(), EventResult.ACCEPTED)
        self.assertEqual(flow.video.track(flow.handle, picker, requested=False).state, 'ignored')
        self.assertEqual(flow.video.subtitles(flow.handle, None, requested=False).state, 'ignored')
        self.assertEqual(flow.decide(), ('resume', 127))
        picker.assert_not_called()
        flow.land(127)
        flow.stop()

    def test_different_file_without_its_own_tracks_cannot_reopen_independent_progress(self):
        flow = tracks.SkinTrackTests()
        flow.setUp()
        first = flow.start()
        self.assertEqual(first.callback('onPlayBackStopped')(), EventResult.ACCEPTED)
        self.assertEqual(flow.source.choose(flow.details, MOVIE, requested=True, local=[local(MOVIE, SECOND)],
                                            picker=lambda *_: 0), 'accepted')
        handle = flow.source.local_callbacks
        self.assertEqual(handle.callback('onAVStarted')(), EventResult.ACCEPTED)
        picker = Mock()
        self.assertEqual(flow.select(handle, picker).state, 'unavailable')
        picker.assert_not_called()
        read = Mock(return_value=ProgressSnapshot('viewer', 4, MOVIE, 'cut', 7200, NOW, trakt=REMOTE))
        prompt = Mock(return_value=0)
        self.assertEqual(resume_local(flow.source, handle, started_ns=0, as_of=NOW, read=read,
                                      prompt=prompt), saved.STALE)
        read.assert_not_called()
        prompt.assert_not_called()
        self.assertEqual(flow.source.selected_tracks, ())

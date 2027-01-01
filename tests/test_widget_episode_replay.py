"""A corrected episode at the same coordinates cannot inherit an old local pause."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import Mock

import test_native_episode_return as native
import test_widget_resume as video
from tools.episode_origin import EpisodeOrigin
from tools.native_playback import EventResult, PlaybackResult


class EpisodeReplayTests(TestCase):
    def setUp(self):
        self.flow = native.EpisodeReturnTests()
        self.addCleanup(self.flow.doCleanups)
        self.flow.setUp()

    def reopen(self, episode_id):
        view = self.flow.read()
        view['items'][0].update(trakt_id=episode_id, id=f'trakt:episode:{episode_id}')
        origin = EpisodeOrigin(self.flow.route, view, 0)
        self.assertEqual(origin.identity, self.flow.origin.identity)
        return origin

    def replay(self, episode_id):
        case = video.WidgetResumeTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        case.origin = self.flow.origin
        case.start(account='synthetic-account')
        case.sample(3900)
        self.assertEqual(case.handle.callback('onPlayBackStopped')(), EventResult.ACCEPTED)
        case.origin = self.reopen(episode_id)
        case.start(account='synthetic-account', replay=True)
        return case

    def test_saved_video_rejects_old_stop_after_id_correction(self):
        case = self.replay(501)
        case.view = replace(case.view, local=replace(case.view.trakt, position=3900), trakt=None)
        self.assertEqual(case.decide(), video.STALE)
        case.prompt.assert_not_called()

    def test_corrected_episode_can_still_use_independently_verified_progress(self):
        case = self.replay(501)
        self.assertEqual(case.decide(), ('resume', 2400))
        case.prompt.assert_called_once()

    def test_fresh_view_of_same_episode_keeps_exact_local_stop(self):
        case = self.replay(103)
        case.view = replace(case.view, local=replace(case.view.trakt, position=3900), trakt=None)
        self.assertEqual(case.decide(), ('resume', 3900))
        case.prompt.assert_called_once()

    def native_replay(self, episode_id):
        flow = self.flow
        session = flow.session
        self.assertEqual(flow.choose(), PlaybackResult.ACCEPTED)
        previous = session.current
        self.assertEqual(session.callbacks.callback('onAVStarted')(), EventResult.ACCEPTED)
        self.assertEqual(session.callbacks.sample(3900, 7200)(), EventResult.ACCEPTED)
        self.assertEqual(session.callbacks.callback('onPlayBackStopped')(), EventResult.ACCEPTED)
        self.assertEqual(session.return_index(previous, flow.route, flow.read()), 0)
        flow.origin = self.reopen(episode_id)
        self.assertEqual(flow.choose(), PlaybackResult.ACCEPTED)
        self.assertEqual(session.callbacks.callback('onAVStarted')(), EventResult.ACCEPTED)
        return previous

    def test_native_controls_must_not_seek_after_id_correction(self):
        previous = self.native_replay(501)
        prompt, seek = Mock(return_value=True), Mock(return_value=None)
        self.assertFalse(self.flow.session.controls.resume(previous, prompt, seek))
        prompt.assert_not_called()
        seek.assert_not_called()

    def test_native_controls_keep_episode_binding_after_spending_return(self):
        previous = self.native_replay(103)
        prompt, seek = Mock(return_value=True), Mock(return_value=None)
        self.assertTrue(self.flow.session.controls.resume(previous, prompt, seek))
        prompt.assert_called_once_with(3900)
        seek.assert_called_once_with(3900)

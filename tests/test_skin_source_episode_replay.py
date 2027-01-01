"""A measured local offset belongs to the preceding dispatch's exact episode."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import Mock

import test_skin_resume_episode_identity as episodes
from test_skin_resume import LOCAL
from test_skin_source import EPISODE, FILE
from tools.native_playback import EventResult
from tools.skin_resume import observe_landing


class EpisodeReplayTests(TestCase):
    def setUp(self):
        flow = self.flow = episodes.EpisodeResumeTests()
        flow.setUp()
        self.case = flow.case
        self.first = flow.handle
        self.assertEqual(self.first.sample(3900, 7200)(), EventResult.ACCEPTED)
        flow.finish()
        self.old = replace(flow.activity, local=replace(LOCAL, identity=EPISODE), trakt=None)

    def replay(self, *, episode_id=333, title='Orbit', cancel_first=False):
        flow = self.flow
        case = self.case
        flow.view.series[0].update(trakt_id=episode_id, id=f'trakt:episode:{episode_id}', title=title)
        self.assertTrue(flow.index.publish(flow.view))
        case.panel = case.remote.press('select').panel
        self.assertTrue(case.choose(None, episode_key=(2, 3), show_titles=True))
        if cancel_first:
            self.assertEqual(case.request(lambda *_: -1), 'cancelled')
        self.assertEqual(case.request(), 'accepted')
        flow.handle = case.source.local_callbacks
        self.assertIsNot(flow.handle, self.first)
        self.assertEqual(flow.handle.callback('onAVStarted')(), EventResult.ACCEPTED)
        flow.read.reset_mock()
        flow.prompt.reset_mock()

    def stop(self):
        self.assertEqual(self.flow.handle.callback('onPlayBackStopped')(), EventResult.ACCEPTED)
        self.assertEqual(self.case.remote.take_focus(self.flow.handle), self.case.result)
        self.case.lookup.assert_called_once()

    def test_reused_number_and_file_cannot_offer_or_land_the_replaced_episodes_stop(self):
        self.replay()
        flow = self.flow
        flow.read.return_value = self.old
        self.assertEqual(flow.decide(), ('stale', None))
        flow.read.assert_called_once()
        flow.prompt.assert_not_called()
        self.assertEqual(flow.handle.sample(3900, 7200)(), EventResult.ACCEPTED)
        self.assertFalse(observe_landing(self.case.source, flow.handle, 1))
        self.stop()
        self.assertEqual(self.case.source.recorded, (FILE, FILE))

    def test_new_episode_can_use_independent_activity_then_its_own_measured_stop(self):
        self.replay()
        flow = self.flow
        self.assertEqual(flow.decide(), ('resume', 2400))
        self.assertTrue(flow.land())
        self.assertEqual(flow.handle.sample(2500, 7200)(), EventResult.ACCEPTED)
        self.stop()
        self.replay()
        flow.read.return_value = replace(self.old, local=replace(self.old.local, position=2500))
        self.assertEqual(flow.decide(), ('resume', 2500))
        self.assertEqual(flow.handle.sample(2500, 7200)(), EventResult.ACCEPTED)
        self.assertTrue(observe_landing(self.case.source, flow.handle, 1))
        self.stop()

    def test_same_episode_renamed_and_reselected_after_back_keeps_its_own_stop(self):
        episode_id = self.flow.view.series[0]['trakt_id']
        self.replay(episode_id=episode_id, title='New title', cancel_first=True)
        self.flow.read.return_value = self.old
        self.assertEqual(self.flow.decide(), ('resume', 3900))
        self.assertEqual(self.flow.handle.sample(3900, 7200)(), EventResult.ACCEPTED)
        self.assertTrue(observe_landing(self.case.source, self.flow.handle, 1))
        self.stop()

    def test_retained_old_callback_cannot_restore_the_native_resume_link(self):
        self.replay()
        controls = self.case.source._menu._local.controls
        ask, seek = Mock(return_value=True), Mock()
        self.assertFalse(controls.resume(self.first._selection, ask, seek))
        ask.assert_not_called()
        seek.assert_not_called()
        self.stop()

"""Independent progress belongs to a selected aired episode, not just its number."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import Mock, patch

import test_skin_episode_find as search
import test_skin_remote_next as successor
from test_skin_resume import NOW, REMOTE
from test_skin_seasons import aired
from test_skin_source import EPISODE, FILE
from tools.skin_episodes import SeriesSnapshot
from tools.skin_progress import ProgressSnapshot
from tools.skin_resume import observe_landing
from tools.skin_startup import choose_startup


class EpisodeResumeTests(TestCase):
    def setUp(self):
        case = self.case = search.EpisodeFindTests()
        case.setUp()
        self.view = SeriesSnapshot(*case.case.scope, NOW, [dict(aired(2, 3), title='Orbit')])
        self.index = case.case.index
        self.assertTrue(self.index.publish(self.view))
        self.assertTrue(case.choose(None, episode_key=(2, 3), show_titles=True))
        self.assertEqual(case.request(), 'accepted')
        self.handle = case.source.local_callbacks
        self.handle.callback('onAVStarted')()
        case.case.series.reset_mock()
        self.activity = ProgressSnapshot(*case.case.scope, EPISODE, 'cut', 7200, NOW,
                                         trakt=replace(REMOTE, identity=EPISODE))
        self.read = Mock(return_value=self.activity)
        self.prompt = Mock(return_value=0)

    def decide(self, confirm=None):
        return choose_startup(self.case.source, self.handle, started_ns=0, as_of=NOW,
                              read=self.read, picker=self.prompt, confirm=confirm)

    def land(self):
        self.handle.sample(2400, 7200)()
        return observe_landing(self.case.source, self.handle, 1)

    def finish(self):
        self.handle.callback('onPlayBackStopped')()
        self.assertEqual(self.case.remote.take_focus(self.handle), self.case.result)
        self.assertEqual(self.case.source.recorded, (FILE,))
        self.case.lookup.assert_called_once()

    def test_same_number_replacement_after_dispatch_cannot_disclose_or_land_old_offset(self):
        self.view.series[0].update(trakt_id=333, id='trakt:episode:333')
        self.assertTrue(self.index.publish(self.view))
        self.assertEqual(self.decide(), ('stale', None))
        self.assertFalse(self.land())
        self.read.assert_not_called()
        self.prompt.assert_not_called()
        self.finish()

    def test_name_correction_during_read_drops_the_offer(self):
        def change():
            self.view.series[0]['title'] = 'New name'
            self.index.publish(self.view)
            return self.activity

        self.read.side_effect = change
        self.assertEqual(self.decide(), ('stale', None))
        self.prompt.assert_not_called()
        self.finish()

    def test_withdrawal_during_picker_suppresses_media_confirmation(self):
        self.read.return_value = replace(self.activity, edition='different')
        self.prompt.side_effect = lambda _: self.index.withdraw() or 0
        confirm = Mock(return_value=True)
        self.assertEqual(self.decide(confirm), ('stale', None))
        self.read.assert_called_once()
        confirm.assert_not_called()
        self.finish()

    def test_correction_before_the_sample_prevents_a_landing_read(self):
        self.assertEqual(self.decide(), ('resume', 2400))
        self.index.withdraw()
        self.assertFalse(self.land())
        self.assertEqual(self.read.call_count, 2)
        self.finish()

    def test_late_withdrawal_between_native_measurement_and_card_check_rejects_landing(self):
        self.assertEqual(self.decide(), ('resume', 2400))
        source = self.case.source
        observe = source._menu.observe_local_landing
        measured = []

        def withdraw(*args):
            measured.append(observe(*args))
            self.index.withdraw()
            return measured[-1]

        with patch.object(source._menu, 'observe_local_landing', side_effect=withdraw):
            self.assertFalse(self.land())
        self.assertEqual(measured, [True])
        self.assertFalse(source._landed)
        self.assertIsNone(source._landing_episode_guard)
        self.finish()

    def test_current_episode_still_requires_independent_measurement(self):
        self.assertEqual(self.decide(), ('resume', 2400))
        self.assertTrue(self.index.publish(self.view))
        self.assertTrue(self.land())
        self.assertEqual((self.case.case.series.call_count, self.read.call_count), (3, 3))
        self.finish()


class HomeNextResumeTests(TestCase):
    def test_completion_correction_after_next_dispatch_blocks_unrelated_resume_evidence(self):
        case = successor.HomeRemoteNextTests()
        case.setUp()
        self.assertTrue(case.remote.choose_next(case.panel, case.read, lambda _: True))
        self.assertEqual(case.request(), 'accepted')
        handle = case.source.local_callbacks
        handle.callback('onAVStarted')()
        case.series[0].update(watched=False, aired_unwatched=True)
        read = Mock()
        result = choose_startup(case.source, handle, started_ns=0, as_of=NOW, read=read, picker=self.fail)
        self.assertEqual(result, ('stale', None))
        read.assert_not_called()
        handle.callback('onPlayBackStopped')()
        self.assertEqual(case.remote.take_focus(handle), case.card)

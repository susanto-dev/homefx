"""One tagged resume choice, measured landing and return to a saved movie."""
from dataclasses import replace
from datetime import timedelta
from unittest import TestCase
from unittest.mock import Mock

from test_native_playback import FIXTURE
from test_native_selection import source
from test_resume_prompt import NOW
from widget_fixtures import WidgetDirectoryFixture

from tools.list_origin import ListOrigin
from tools.native_adapter import RecordingAdapter
from tools.native_playback import EventResult, PlaybackResult
from tools.resume_choice import Activity
from tools.resume_prompt import ResumeView


class AdapterResumeTests(WidgetDirectoryFixture, TestCase):
    def setUp(self):
        super().setUp()
        self.ref = self.library.widget_sources()['items'][0]['ref']
        self.view = self.library.widget_list(self.ref)
        movie = ListOrigin(self.ref, self.view, 0).identity
        remote = Activity('synthetic-a', 4, movie, 'cut', 100, NOW, 25, True)
        self.read = Mock(return_value=ResumeView('synthetic-a', FIXTURE, 'cut', 100,
                                                NOW - timedelta(hours=1), remote, 'cut'))
        self.prompt = Mock(return_value=0)
        self.record = Mock(return_value=None)
        self.generation = 4
        self.position = Mock(return_value=25)
        self.adapter = RecordingAdapter(4, lambda: False, lambda: self.generation, record=self.record,
                                        playing_file=lambda: FIXTURE, position=self.position, duration=lambda: 100,
                                        resume_account='synthetic-a')

    def start(self):
        row = ListOrigin(self.ref, self.view, 0)
        self.assertEqual(self.adapter.session.choose(row.identity, [source(identity=row.identity)],
                                                     lambda _: 0, origin=row), PlaybackResult.ACCEPTED)
        tags = (self.record.call_args.args[1],)
        self.assertEqual(self.adapter.capture('onAVStarted', origins=tags)(), EventResult.ACCEPTED)
        return tags

    def decide(self, tags):
        return self.adapter.resume(started_ns=10, as_of=NOW, read=self.read, prompt=self.prompt, origins=tags)

    def stop(self, tags):
        self.assertEqual(self.adapter.capture('onPlayBackStopped', origins=tags)(), EventResult.ACCEPTED)

    def test_newer_rewind_needs_explicit_choice_separate_measurement_and_delivered_return(self):
        calls = list(self.calls)
        first = self.start()
        self.position.return_value = 60
        self.assertEqual(self.adapter.sample(origins=first), EventResult.ACCEPTED)
        self.stop(first)
        replay = self.start()
        self.position.reset_mock()
        for tags in ((), first, first + replay, replay + replay):
            self.assertEqual(self.decide(tags), ('stale', None))
        self.read.assert_not_called()
        self.assertEqual(self.decide(replay), ('resume', 25))
        self.assertEqual(self.decide(replay), ('stale', None))
        self.prompt.assert_called_once()
        choice, actions, times = self.prompt.call_args.args
        self.assertEqual((choice.options, actions, times), ((('trakt', 25),), ('beginning', 'cancel'),
                                                           (('trakt', NOW),)))
        self.assertIsNone(self.adapter.session.current.snapshot().position)
        for tags in ((), first, first + replay):
            self.assertFalse(self.adapter.observe_landing(11, origins=tags))
        self.position.assert_not_called()
        self.position.return_value = 25
        self.assertTrue(self.adapter.observe_landing(11, origins=replay))
        self.assertFalse(self.adapter.observe_landing(12, origins=replay))
        self.position.assert_called_once_with()
        self.assertEqual(self.adapter.session.current.snapshot().position, 25)
        stop = self.adapter.capture('onPlayBackStopped', origins=replay)
        self.assertIsNone(self.adapter.return_index(self.ref, self.view, origins=replay))
        self.assertEqual(stop(), EventResult.ACCEPTED)
        self.assertEqual(self.calls, calls)
        self.items.reverse()
        fresh = self.reopen().widget_list(self.ref)
        self.assertIsNone(self.adapter.return_index(self.ref, fresh, origins=first))
        self.assertEqual(self.adapter.return_index(self.ref, fresh, origins=replay), 1)
        self.assertIsNone(self.adapter.return_index(self.ref, fresh, origins=replay))
        self.assertEqual(self.record.call_count, 2)

    def test_local_only_uses_preceding_measured_stop(self):
        first = self.start()
        self.assertEqual(self.adapter.sample(origins=first), EventResult.ACCEPTED)
        self.stop(first)
        self.read.return_value = replace(self.read.return_value, trakt=None)
        replay = self.start()
        self.assertEqual(self.decide(replay), ('resume', 25))
        self.assertEqual(self.prompt.call_args.args[0].options, (('local', 25),))
        self.assertTrue(self.adapter.observe_landing(11, origins=replay))

    def test_cancel_never_arms_landing_and_beginning_requires_zero(self):
        first = self.start()
        self.prompt.return_value = 'cancel'
        self.assertEqual(self.decide(first), ('cancelled', None))
        self.assertFalse(self.adapter.observe_landing(11, origins=first))
        self.position.assert_not_called()
        self.stop(first)
        replay = self.start()
        self.prompt.return_value = 'beginning'
        self.assertEqual(self.decide(replay), ('beginning', None))
        self.assertFalse(self.adapter.observe_landing(11, origins=replay))
        self.assertEqual(self.adapter.session.current.snapshot().position, 25)
        self.position.return_value = 0
        self.assertFalse(self.adapter.observe_landing(12, origins=replay))
        self.position.assert_called_once_with()
        self.stop(replay)
        last = self.start()
        self.assertEqual(self.decide(last), ('beginning', None))
        self.assertTrue(self.adapter.observe_landing(11, origins=last))

    def test_withdrawal_during_read_keeps_prompt_private(self):
        tags = self.start()

        def read():
            self.preferences.save('synthetic-a', [])
            return self.read.return_value

        self.read.side_effect = read
        self.assertEqual(self.decide(tags), ('stale', None))
        self.prompt.assert_not_called()

    def test_stop_captured_in_prompt_blocks_landing_and_waits_for_delivery(self):
        tags = self.start()
        pending = []

        def choose(*_):
            pending.append(self.adapter.capture('onPlayBackStopped', origins=tags))
            return 0

        self.prompt.side_effect = choose
        self.assertEqual(self.decide(tags), ('stale', None))
        self.assertFalse(self.adapter.observe_landing(11, origins=tags))
        self.assertIsNone(self.adapter.return_index(self.ref, self.view, origins=tags))
        self.assertEqual(pending.pop()(), EventResult.ACCEPTED)
        self.assertEqual(self.adapter.return_index(self.ref, self.view, origins=tags), 0)

    def test_owner_change_before_landing_prevents_timer_and_private_read(self):
        tags = self.start()
        self.assertEqual(self.decide(tags), ('resume', 25))
        self.read.reset_mock()
        self.generation += 1
        self.assertFalse(self.adapter.observe_landing(11, origins=tags))
        self.position.assert_not_called()
        self.read.assert_not_called()

    def test_pending_pause_blocks_landing_even_before_delivery(self):
        tags = self.start()
        self.assertEqual(self.decide(tags), ('resume', 25))
        pause = self.adapter.capture('onPlayBackPaused', origins=tags)
        self.assertFalse(self.adapter.observe_landing(11, origins=tags))
        self.position.assert_not_called()
        self.assertEqual(pause(), EventResult.ACCEPTED)

    def test_changed_activity_after_choice_rejects_a_matching_measurement(self):
        tags = self.start()
        self.assertEqual(self.decide(tags), ('resume', 25))
        self.read.return_value = replace(self.read.return_value, trakt=None)
        self.assertFalse(self.adapter.observe_landing(11, origins=tags))
        self.assertEqual(self.adapter.session.current.snapshot().position, 25)

    def test_rebound_profile_cannot_read_prior_stop_even_at_same_generation(self):
        first = self.start()
        self.assertEqual(self.adapter.sample(origins=first), EventResult.ACCEPTED)
        self.stop(first)
        self.adapter._resume_account = 'other'
        self.read.return_value = replace(self.read.return_value, account='other', trakt=None)
        self.assertEqual(self.decide(self.start()), ('stale', None))
        self.read.assert_not_called()
        self.prompt.assert_not_called()

    def test_unobserved_choice_cannot_supply_an_offset_or_block_same_file_replay(self):
        first = self.start()
        self.assertEqual(self.decide(first), ('resume', 25))
        self.stop(first)
        self.assertIsNone(self.adapter.session.current.stopped_bookmark())
        replay = self.start()
        self.prompt.return_value = 'beginning'
        self.assertEqual(self.decide(replay), ('beginning', None))
        self.assertFalse(self.adapter.observe_landing(11, origins=first))
        self.position.assert_not_called()
        self.position.return_value = 0
        self.assertTrue(self.adapter.observe_landing(11, origins=replay))

    def test_withdrawn_saved_row_vetoes_landing_and_return(self):
        tags = self.start()
        self.assertEqual(self.decide(tags), ('resume', 25))
        self.preferences.save('synthetic-a', [])
        self.read.reset_mock()
        self.assertFalse(self.adapter.observe_landing(11, origins=tags))
        self.position.assert_not_called()
        self.read.assert_not_called()
        self.stop(tags)
        self.assertIsNone(self.adapter.return_index(self.ref, self.view, origins=tags))

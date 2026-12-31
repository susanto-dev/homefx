"""A timer can wake after pause capture but before the tagged callback is delivered."""
from unittest import TestCase

import test_native_adapter_evidence as evidence
from test_native_adapter_evidence import NS
from tools.native_playback import EventResult


class WaitingPauseTests(TestCase):
    def start(self):
        case = evidence.AdapterEvidenceTests()
        case.setUp()
        case.start()
        case.measure(0, 0)
        case.measure(10, 10)
        case.position.reset_mock()
        return case

    def wait(self, case, at, *ticks):
        pause = case.adapter.capture('onPlayBackPaused', origins=case.tags, at_ns=at * NS)
        before = case.session.callbacks.sequence
        for tick in ticks:
            self.assertEqual(case.adapter.sample(origins=case.tags, at_ns=tick * NS), EventResult.STALE)
        self.assertEqual(case.session.callbacks.sequence, before)
        case.position.assert_not_called()
        self.assertEqual(case.episode.snapshot().state, 'playing')
        return pause

    def test_two_delayed_pauses_leave_one_next_offer_after_verified_play(self):
        case = self.start()
        for at, position in ((10, 10), (90, 30)):
            pause = self.wait(case, at, at + 10, at + 20, at + 50)
            self.assertEqual(pause(), EventResult.ACCEPTED)
            self.assertEqual(case.episode.snapshot().state, 'paused')
            case.event('onPlayBackResumed', (at + 60) * NS)
            case.measure(position + 20, at + 80)
            case.position.assert_called_once()
            case.position.reset_mock()
        case.measure(95, 215)
        case.event('onPlayBackEnded')
        self.assertEqual(case.offer(), ('watched', True))
        self.assertEqual(case.offer(), ('duplicate', False))
        case.next_prompt.assert_called_once()

    def test_neither_a_timer_wakeup_nor_old_pause_delivery_can_advance_the_new_pause(self):
        case = self.start()
        first = self.wait(case, 10, 11)
        self.assertEqual(first(), EventResult.ACCEPTED)
        case.event('onPlayBackResumed', 20 * NS)
        second = self.wait(case, 20, 30)
        self.assertEqual(first(), EventResult.STALE)
        self.assertEqual(case.adapter.sample(origins=case.tags, at_ns=40 * NS), EventResult.STALE)
        self.assertEqual(second(), EventResult.ACCEPTED)
        case.event('onPlayBackResumed', 45 * NS)
        case.measure(95, 130)
        case.event('onPlayBackEnded')
        self.assertEqual(case.offer(), ('watched', True))

    def test_disordered_ticks_or_counting_paused_time_never_establish_completion(self):
        for change, ticks in (('before pause', (9,)), ('backwards', (30, 20)),
                              ('after resume', (71,)), ('jump', (20,))):
            with self.subTest(change=change):
                case = self.start()
                pause = self.wait(case, 10, *ticks)
                self.assertEqual(pause(), EventResult.ACCEPTED)
                case.event('onPlayBackResumed', 70 * NS)
                case.measure(95, 100 if change == 'jump' else 155)
                case.unverified()

    def test_poll_behind_both_pause_and_resume_has_no_known_state(self):
        case = self.start()
        pause = self.wait(case, 10, 20)
        resume = case.adapter.capture('onPlayBackResumed', origins=case.tags, at_ns=70 * NS)
        self.assertEqual(case.adapter.sample(origins=case.tags, at_ns=71 * NS), EventResult.STALE)
        self.assertEqual(pause(), EventResult.ACCEPTED)
        self.assertEqual(resume(), EventResult.ACCEPTED)
        case.measure(95, 155)
        case.unverified()

    def test_undelivered_pause_cannot_confirm_completion_even_after_full_measurement(self):
        case = self.start()
        case.measure(95, 95)
        case.position.reset_mock()
        pause = self.wait(case, 95, 100)
        case.unverified()
        self.assertNotEqual(pause(), EventResult.ACCEPTED)

    def test_interruption_between_timer_reads_still_loses_coverage(self):
        case = self.start()
        pending = []

        def interrupt():
            pending.append(case.adapter.capture('onPlayBackPaused', origins=case.tags, at_ns=20 * NS))
            return 20

        case.position.side_effect = interrupt
        self.assertEqual(case.adapter.sample(origins=case.tags, at_ns=20 * NS), EventResult.STALE)
        case.position.side_effect = None
        self.assertEqual(case.episode.snapshot().position, 10)
        self.assertEqual(case.adapter.sample(origins=case.tags, at_ns=30 * NS), EventResult.STALE)
        case.position.assert_called_once()
        self.assertEqual(pending.pop()(), EventResult.ACCEPTED)
        case.event('onPlayBackResumed', 70 * NS)
        case.measure(95, 155)
        case.unverified()

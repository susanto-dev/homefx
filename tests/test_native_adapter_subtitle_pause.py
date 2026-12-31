"""A periodic poll can meet a timed pause inside a manual subtitle dialog."""
from unittest import TestCase

import test_native_adapter_evidence as evidence
from test_native_adapter_evidence import NS
from tools.native_playback import EventResult


class SubtitlePauseTests(TestCase):
    def start(self):
        case = evidence.AdapterEvidenceTests()
        case.setUp()
        case.start()
        case.measure(0, 0)
        case.measure(10, 10)
        case.position.reset_mock()
        return case

    def open_dialog(self, case, *, pause=10, resume=70, ticks=(20,), seek=False):
        polls = []

        def dialog():
            if pause is not False:
                case.event('onPlayBackPaused', None if pause is None else pause * NS)
            for tick in ticks:
                polls.append(case.adapter.sample(origins=case.tags, at_ns=tick * NS, seek=seek))
            if pause is not False:
                case.event('onPlayBackResumed', resume * NS)
            return 'cancelled'

        self.assertEqual(case.adapter.search_subtitles(dialog, requested=True, origins=case.tags), 'cancelled')
        self.assertEqual(polls, [EventResult.BUSY] * len(ticks))
        case.position.assert_not_called()
        self.assertEqual(case.episode.snapshot().position, 10)

    def test_cancel_search_then_watch_remaining_episode_and_offer_next_once(self):
        case = self.start()
        self.open_dialog(case, ticks=(20, 40, 60))
        case.measure(95, 155)
        case.event('onPlayBackEnded')
        self.assertEqual(case.offer(), ('watched', True))
        self.assertEqual(case.offer(), ('duplicate', False))
        case.next_prompt.assert_called_once()
        case.record.assert_called_once()

    def test_paused_time_and_skipped_intervals_never_earn_completion(self):
        for change, options in (
                ('jump', {}), ('playing', dict(pause=False)), ('untimed', dict(pause=None)),
                ('seek', dict(seek=True)), ('early poll', dict(ticks=(9,))),
                ('backwards poll', dict(ticks=(30, 20))), ('late poll', dict(ticks=(71,)))):
            with self.subTest(change=change):
                case = self.start()
                self.open_dialog(case, **options)
                case.measure(95, 100 if change == 'jump' else 155)
                case.unverified()

    def test_pause_and_resume_inside_position_read_still_discard_the_pair(self):
        case = self.start()
        self.open_dialog(case)

        def interrupt():
            case.event('onPlayBackPaused', 80 * NS)
            case.event('onPlayBackResumed', 90 * NS)
            return 20

        case.position.side_effect = interrupt
        self.assertEqual(case.adapter.sample(origins=case.tags, at_ns=80 * NS), EventResult.STALE)
        self.assertEqual(case.episode.snapshot().position, 10)
        case.position.side_effect = None
        case.measure(95, 175)
        case.unverified()

    def test_queued_resume_is_not_an_idle_paused_interval(self):
        case = self.start()
        events = []

        def dialog():
            case.event('onPlayBackPaused', 10 * NS)
            resume = case.adapter.capture('onPlayBackResumed', origins=case.tags, at_ns=70 * NS)
            events.append(case.adapter.sample(origins=case.tags, at_ns=71 * NS))
            events.append(resume())
            return 'cancelled'

        self.assertEqual(case.adapter.search_subtitles(dialog, requested=True, origins=case.tags), 'cancelled')
        self.assertEqual(events, [EventResult.BUSY, EventResult.ACCEPTED])
        case.position.assert_not_called()
        case.measure(95, 155)
        case.unverified()

    def test_seek_during_position_read_cannot_bridge_the_interrupted_pair(self):
        case = self.start()
        self.open_dialog(case)
        seeks = []

        def scrub():
            seeks.append(case.adapter.capture('onPlayBackSeek', origins=case.tags))
            return 20

        case.position.side_effect = scrub
        self.assertEqual(case.adapter.sample(origins=case.tags, at_ns=80 * NS), EventResult.STALE)
        self.assertEqual(seeks.pop()(), EventResult.ACCEPTED)
        case.position.side_effect = None
        case.measure(0, 81)
        case.measure(95, 176)
        case.unverified()

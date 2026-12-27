"""Stopped local selections can supply temporary, measured resume points."""
import unittest

from test_native_playback import MOVIE, RecordingPlayer
from test_native_selection import SECOND, source
from tools.native_playback import EventResult, LocalSelection, PlaybackResult


class StoppedBookmarkTests(unittest.TestCase):
    def setUp(self):
        self.generation, self.cancelled = 4, False

    def playing(self, clock=lambda: 0):
        selected = LocalSelection(RecordingPlayer(), 8, 4, lambda: self.cancelled, lambda: self.generation,
                                  confirmed=MOVIE, candidates=[source(), source(SECOND)], clock=clock)
        self.assertEqual(selected.choose(lambda _: 1), PlaybackResult.ACCEPTED)
        self.assertEqual(selected.observe(8, 4, 1, 'av_started'), EventResult.ACCEPTED)
        return selected

    def test_last_measured_position_and_chosen_file_survive_caller_mutation(self):
        selected = self.playing()
        selected.observe(8, 4, 2, 'sample', 40, 100)
        selected.observe(8, 4, 3, 'sample', 12.5, 100)
        self.assertEqual(selected.observe(7, 4, 4, 'stopped'), EventResult.STALE)
        self.assertIsNone(selected.stopped_bookmark())
        selected.observe(8, 4, 4, 'stopped')
        bookmark = selected.stopped_bookmark()
        bookmark['identity'].clear()
        bookmark.clear()
        self.assertEqual(selected.stopped_bookmark(), {'identity': MOVIE, 'generation': 4,
                                                       'fixture': SECOND, 'position': 12.5, 'duration': 100})

    def test_no_partial_bookmark_from_end_error_or_pause(self):
        for event in ('ended', 'error', 'paused'):
            with self.subTest(event=event):
                selected = self.playing()
                selected.observe(8, 4, 2, 'sample', 20, 60)
                self.assertEqual(selected.observe(8, 4, 3, event), EventResult.ACCEPTED)
                self.assertIsNone(selected.stopped_bookmark())

    def test_missing_invalid_and_non_partial_samples_do_not_supply_a_bookmark(self):
        for position, duration in ((False, 60), (0, 60), (60, 60), (20, None)):
            with self.subTest(position=position, duration=duration):
                selected = self.playing()
                if duration is None:
                    selected.observe(8, 4, 2, 'sample', 15, 60)
                selected.observe(8, 4, 3, 'sample', position, duration)
                selected.observe(8, 4, 4, 'stopped')
                self.assertIsNone(selected.stopped_bookmark())

    def test_accepted_seek_without_a_new_sample_cannot_seed_another_resume(self):
        selected = self.playing()
        old = {'identity': MOVIE, 'generation': 4, 'fixture': SECOND, 'position': 20, 'duration': 60}
        self.assertTrue(selected.offer_resume(old, lambda _: True, lambda _: None))
        selected.observe(8, 4, 2, 'stopped')
        self.assertIsNone(selected.stopped_bookmark())

    def test_no_export_after_cancellation_or_account_change(self):
        for generation, cancelled in ((5, False), (4, True), (4, None)):
            with self.subTest(generation=generation, cancelled=cancelled):
                self.generation, self.cancelled = 4, False
                selected = self.playing()
                selected.observe(8, 4, 2, 'sample', 20, 60)
                selected.observe(8, 4, 3, 'stopped')
                self.generation, self.cancelled = generation, cancelled
                self.assertIsNone(selected.stopped_bookmark())

    def test_busy_snapshot_and_replacement_during_final_clock_read_block_export(self):
        probes = []

        def clock():
            if checking:
                probes.append(selected.stopped_bookmark())
                if len(probes) == 2:
                    self.generation += 1
            return 0

        checking = False
        selected = self.playing(clock)
        selected.observe(8, 4, 2, 'sample', 20, 60)
        selected.observe(8, 4, 3, 'stopped')
        checking = True
        self.assertIsNone(selected.stopped_bookmark())
        self.assertEqual(probes, [None, None])

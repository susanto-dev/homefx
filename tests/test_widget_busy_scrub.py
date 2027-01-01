"""A manual scrub can interrupt a saved Video dialog without a separate Kodi event."""
from unittest import TestCase

import test_widget_tagged_restart as saved
from tools.native_playback import EventResult


class BusyScrubTests(TestCase):
    def setUp(self):
        self.case = saved.TaggedRestartTests()
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()

    def test_scrub_in_resume_prompt_cannot_confirm_the_old_position(self):
        replay = self.case.restart()
        results = []
        replay.prompt.side_effect = lambda *_: results.append(
            replay.widget.sample(origins=replay.tags, seek=True)) or 0
        self.assertEqual(replay.decide(), saved.STALE)
        self.assertEqual(results, [EventResult.BUSY])
        self.assertFalse(replay.land())
        replay.position.assert_not_called()
        replay.duration.assert_not_called()
        replay.record.assert_called_once()

    def test_scrub_inside_subtitle_dialog_withholds_existing_stop_until_measured_again(self):
        for measure in (False, True):
            with self.subTest(measure=measure):
                replay = self.case.reopen_movie()
                self.assertEqual(replay.widget.sample(origins=replay.tags), EventResult.ACCEPTED)
                results = []
                replay.picker.side_effect = lambda _: results.append(
                    replay.widget.sample(origins=replay.tags, seek=True)) or None
                replay.subtitle()
                self.assertEqual(results, [EventResult.BUSY])
                replay.position.assert_called_once()
                replay.duration.assert_called_once()
                replay.track.assert_not_called()
                if measure:
                    replay.position.return_value = 122
                    self.assertEqual(replay.widget.sample(origins=replay.tags), EventResult.ACCEPTED)
                self.assertEqual(replay.stop()(), EventResult.ACCEPTED)
                self.assertIs(replay.save(), measure)
        self.assertEqual(self.case.reopen_movie().decide(), ('resume', 122))

    def test_busy_ordinary_poll_or_wrong_tag_does_not_invalidate_resume(self):
        replay = self.case.restart()
        results = []

        def answer(*_):
            results.append(replay.widget.sample(origins=replay.tags))
            results.append(replay.widget.sample(origins=replay.tags * 2, seek=True))
            results.append(replay.widget.sample(origins=(), seek=True))
            return 0

        replay.prompt.side_effect = answer
        self.assertEqual(replay.decide(), ('resume', 75))
        self.assertEqual(results, [EventResult.BUSY] * 3)
        self.assertTrue(replay.land())
        replay.position.assert_called_once()

    def test_busy_hint_cannot_acknowledge_or_replace_queued_seek(self):
        replay = self.case.reopen_movie()
        pending, results = [], []

        def scrub(_):
            pending.append(replay.widget.capture('onPlayBackSeek', origins=replay.tags))
            results.append(replay.widget.sample(origins=replay.tags, seek=True))

        replay.picker.side_effect = scrub
        replay.subtitle()
        self.assertEqual(results, [EventResult.BUSY])
        self.assertEqual(replay.widget.sample(origins=replay.tags), EventResult.STALE)
        replay.position.assert_not_called()
        self.assertEqual(pending.pop()(), EventResult.ACCEPTED)
        self.assertEqual(replay.widget.sample(origins=replay.tags), EventResult.ACCEPTED)

    def test_scrub_while_sampling_discards_the_interrupted_timer_pair(self):
        replay = self.case.reopen_movie()
        results = []

        def scrub():
            results.append(replay.widget.sample(origins=replay.tags, seek=True))
            return 75

        replay.position.side_effect = scrub
        self.assertEqual(replay.widget.sample(origins=replay.tags), EventResult.STALE)
        self.assertEqual(results, [EventResult.BUSY])
        replay.position.assert_called_once()
        replay.duration.assert_not_called()
        self.assertEqual(replay.stop()(), EventResult.ACCEPTED)
        self.assertFalse(replay.save())

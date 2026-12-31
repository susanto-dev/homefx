"""One synthetic pause plus independent watch history on saved Video restart."""
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from unittest import TestCase

import test_trakt_episode_filter as episodes
import test_widget_local_restart as local
import test_widget_tagged_restart as tagged
from test_widget_tagged_restart import ACCOUNT, NOW, STALE, STOP
from tools.episode_origin import EpisodeOrigin
from tools.restart_progress import TraktProgress
from tools.resume_choice import Activity
from tools.widget_resume import resume_local


def progress(identity, *, episode_id=None, duration=900, as_of=NOW):
    pause = Activity(ACCOUNT, 4, identity, 'cut', duration, as_of, 40, True)
    completion = replace(pause, at=as_of - timedelta(minutes=1), position=None, completed=True)
    return TraktProgress(pause, completion, episode_id)


class TaggedProgressTests(TestCase):
    def setUp(self):
        case = self.case = tagged.TaggedRestartTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        self.replay = case.restart()
        self.progress = progress(self.replay.origin.identity)
        self.path = Path(case.profile, 'simulated-local-stop.json')
        self.saved = self.path.read_bytes()
        case.calls.clear()

    def tearDown(self):
        self.assertEqual(self.case.calls, [])
        self.assertEqual(self.path.read_bytes(), self.saved)

    def reopen(self):
        self.replay = self.case.reopen_movie()
        self.case.calls.clear()

    def decide(self):
        return self.replay.decide(read_trakt=lambda: self.progress)

    def test_rewatch_after_completion_offers_one_rewind_and_checks_landing(self):
        self.assertEqual(self.decide(), ('resume', 40))
        choice, actions, times = self.replay.prompt.call_args.args
        self.assertEqual((choice.state, choice.options), ('suggest', (('trakt', 40),)))
        self.assertEqual((actions, times), (('beginning', 'cancel'), (('trakt', NOW),)))
        self.replay.position.assert_not_called()
        self.replay.position.return_value = 40
        self.assertTrue(self.replay.land())
        self.assertFalse(self.replay.land())

    def test_watch_after_both_pauses_suppresses_prompt_without_retiring_local_stop(self):
        self.progress = replace(self.progress, pause=replace(self.progress.pause, at=STOP))
        self.assertEqual(self.decide(), ('completed', None))
        self.replay.prompt.assert_not_called()
        self.assertFalse(self.replay.land())
        self.reopen()
        self.assertEqual(self.replay.decide(), ('resume', 75))

    def test_clock_conflicts_have_no_default_and_never_revive_superseded_local_pause(self):
        for stamp in (None, self.progress.completion.at, NOW + timedelta(seconds=1)):
            with self.subTest(stamp=stamp):
                self.reopen()
                self.progress = replace(self.progress, pause=replace(self.progress.pause, at=stamp))
                self.replay.prompt.return_value = 'cancel'
                self.assertEqual(self.decide(), ('cancelled', None))
                choice, _, times = self.replay.prompt.call_args.args
                self.assertEqual((choice.state, choice.options), ('ask', (('trakt', 40),)))
                self.assertEqual(times, (('trakt', stamp if stamp == self.progress.completion.at else None),))

    def test_tied_pauses_after_completion_preserve_both_choices_and_beginning(self):
        self.progress = replace(self.progress, completion=replace(self.progress.completion, at=STOP - timedelta(1)),
                                pause=replace(self.progress.pause, at=STOP))
        self.replay.prompt.return_value = 'beginning'
        self.assertEqual(self.decide(), ('beginning', None))
        choice, _, times = self.replay.prompt.call_args.args
        self.assertEqual((choice.state, choice.options), ('ask', (('local', 75), ('trakt', 40))))
        self.assertEqual(times, (('local', STOP), ('trakt', STOP)))
        self.replay.position.return_value = 0
        self.assertTrue(self.replay.land())

    def test_missing_completion_time_cannot_assert_rewatch(self):
        self.progress = replace(self.progress, completion=replace(self.progress.completion, at=None))
        self.replay.prompt.return_value = 'cancel'
        self.assertEqual(self.decide(), ('cancelled', None))
        choice = self.replay.prompt.call_args.args[0]
        self.assertEqual((choice.state, choice.options), ('ask', (('trakt', 40),)))

    def test_equal_offsets_do_not_credit_a_retired_pause(self):
        self.progress = replace(self.progress, pause=replace(self.progress.pause, position=75))
        self.assertEqual(self.decide(), ('resume', 75))
        self.assertEqual(self.replay.prompt.call_args.args[2], (('trakt', NOW),))

    def test_different_cut_requires_confirmation_and_shows_no_superseded_offset(self):
        self.progress = replace(self.progress, completion=replace(self.progress.completion, edition='other'))
        self.assertEqual(self.decide(), STALE)
        choice = self.replay.prompt.call_args.args[0]
        self.assertEqual((choice.state, choice.options), ('review_media', (('trakt', 40),)))
        self.assertNotIn('other', str(choice.media))
        self.reopen()
        self.replay.prompt.return_value = ('confirm', 0)
        self.assertEqual(self.decide(), ('resume', 40))

    def test_corrupt_or_foreign_evidence_in_either_slot_blocks_even_the_newer_choice(self):
        pair = self.progress
        for bad in (replace(pair, episode_id=1), replace(pair, completion=None),
                    replace(pair, pause=pair.completion), replace(pair, completion=pair.pause),
                    replace(pair, pause=replace(pair.pause, position=0)),
                    replace(pair, completion=replace(pair.completion, account='synthetic-b')),
                    replace(pair, completion=replace(pair.completion, generation=5)),
                    replace(pair, completion=replace(pair.completion, identity=dict(kind='movie', trakt_id=99))),
                    replace(pair, completion=replace(pair.completion, verified=1)),
                    replace(pair, completion=replace(pair.completion, position=1))):
            with self.subTest():
                self.reopen()
                self.progress = bad
                self.assertEqual(self.decide(), STALE)
                self.replay.prompt.assert_not_called()

    def test_episode_requires_the_same_trakt_id_even_for_identical_coordinates(self):
        data = episodes.EpisodeFilterTests()
        self.addCleanup(data.doCleanups)
        data.setUp()
        route = data.ref, data.item, 1, 'aired_unwatched'

        def open_episode():
            return tagged.Recording(self.case, EpisodeOrigin(route, data.library.widget_episodes(*route), 0))

        first = open_episode()
        self.case.write(first)
        self.saved = self.path.read_bytes()
        number = first.origin._item[-1]
        for value in (None, True, float(number), number + 1):
            self.replay = open_episode()
            self.progress = progress(first.origin.identity, episode_id=value)
            self.assertEqual(self.decide(), STALE)
            self.replay.prompt.assert_not_called()
        self.replay = open_episode()
        self.progress = progress(first.origin.identity, episode_id=number)
        self.assertEqual(self.decide(), ('resume', 40))
        self.replay.position.return_value = 40
        self.assertTrue(self.replay.land())


class LocalProgressTests(TestCase):
    def setUp(self):
        harness = self.harness = local.WidgetLocalRestartTests()
        self.addCleanup(harness.doCleanups)
        harness.setUp()
        harness.reopen()
        self.case = harness.case
        self.progress = progress(self.case.origin.identity, duration=7200, as_of=self.case.view.as_of)

    def tearDown(self):
        self.assertEqual(self.case.calls, [])

    def decide(self):
        case = self.case
        return resume_local(case.menu, case.handle, started_ns=0, as_of=case.view.as_of,
                            read=case.read, prompt=case.prompt, restart=self.harness.restart,
                            read_trakt=lambda: self.progress)

    def test_local_rewatch_after_remote_pause_and_completion(self):
        earlier = local.STOP - timedelta(minutes=1)
        self.progress = replace(self.progress, pause=replace(self.progress.pause, at=earlier - timedelta(minutes=1)),
                                completion=replace(self.progress.completion, at=earlier))
        self.assertEqual(self.decide(), ('resume', 3700))
        self.assertEqual(self.case.prompt.call_args.args[2], (('local', local.STOP),))
        self.case.sample(3700)
        self.assertTrue(self.harness.land())

    def test_correction_of_older_completion_during_consent_withdraws_choice(self):
        def correct(*args):
            self.progress = replace(self.progress, completion=replace(self.progress.completion, at=local.STOP))
            return 0

        self.case.prompt.side_effect = correct
        self.assertEqual(self.decide(), STALE)
        self.case.prompt.assert_called_once()
        self.case.sample(40)
        self.assertFalse(self.harness.land())

    def test_even_equal_but_invalid_history_at_landing_consumes_verifier(self):
        self.assertEqual(self.decide(), ('resume', 40))
        self.case.sample(40)
        original = self.progress
        self.progress = replace(original, completion=replace(original.completion, verified=1))
        self.assertEqual(original, self.progress)
        self.assertFalse(self.harness.land())
        self.progress = original
        self.assertFalse(self.harness.land())

"""Compare a tagged Video checkpoint with independent, fabricated activity."""
from dataclasses import replace
from datetime import timedelta, timezone
from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock

import test_trakt_episode_filter as episodes
import test_widget_tagged_restart as fixture
from test_widget_tagged_restart import ACCOUNT, NOW, STALE, STOP
from tools.episode_origin import EpisodeOrigin
from tools.native_playback import EventResult
from tools.resume_choice import Activity


class TaggedRestartComparisonTests(TestCase):
    def setUp(self):
        case = self.case = fixture.TaggedRestartTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        self.first = case.reopen_movie()
        case.write(self.first)
        self.path = Path(case.profile, 'simulated-local-stop.json')
        self.saved = self.path.read_bytes()
        self.remote = Activity(ACCOUNT, 4, self.first.origin.identity, 'cut', 900, NOW, 40, True)
        self.reopen()

    def reopen(self):
        self.replay = self.case.reopen_movie()
        self.replay.position.return_value = 40
        self.read = Mock(side_effect=lambda: self.remote)
        restart = self.replay.restart
        self.checkpoint = restart.read = Mock(wraps=restart.read)
        self.case.calls.clear()

    def tearDown(self):
        self.assertEqual(self.case.calls, [])

    def decide(self, **changes):
        return self.replay.decide(read_trakt=self.read, **changes)

    def test_newer_rewind_needs_one_choice_and_an_independent_tagged_sample(self):
        replay = self.replay
        for tags in ((), self.first.tags, replay.tags + self.first.tags, replay.tags * 2):
            self.assertEqual(self.decide(origins=tags), STALE)
        self.read.assert_not_called()
        self.checkpoint.assert_not_called()
        self.assertEqual(self.decide(), ('resume', 40))
        replay.prompt.assert_called_once()
        choice, actions, times = replay.prompt.call_args.args
        self.assertEqual((choice.state, choice.options, actions, times),
                         ('suggest', (('trakt', 40),), ('beginning', 'cancel'), (('trakt', NOW),)))
        self.assertEqual(self.decide(), STALE)
        self.assertFalse(replay.widget.observe_landing(1, origins=self.first.tags))
        self.assertEqual((self.read.call_count, self.checkpoint.call_count), (4, 4))
        replay.position.assert_not_called()
        replay.duration.assert_not_called()
        self.assertTrue(replay.land())
        self.assertFalse(replay.land())
        self.assertEqual((self.read.call_count, self.checkpoint.call_count), (6, 6))
        replay.position.assert_called_once_with()
        replay.duration.assert_called_once_with()
        replay.record.assert_called_once()
        self.assertEqual(self.path.read_bytes(), self.saved)

    def test_absence_older_activity_and_agreement(self):
        for activity, label, times in (
                (None, 'local', (('local', STOP),)),
                (replace(self.remote, at=STOP - timedelta(seconds=1), position=100), 'local', (('local', STOP),)),
                (replace(self.remote, position=75), 'both', (('local', STOP), ('trakt', NOW)))):
            with self.subTest(label=label):
                self.reopen()
                self.remote = activity
                self.assertEqual(self.decide(), ('resume', 75))
                choice, _, stamps = self.replay.prompt.call_args.args
                self.assertEqual((choice.options, stamps), (((label, 75),), times))
                self.replay.position.return_value = 75
                self.assertTrue(self.replay.land())

    def test_conflicting_clocks_offer_both_without_default(self):
        for stamp in (None, STOP, NOW + timedelta(seconds=1)):
            with self.subTest(stamp=stamp):
                self.reopen()
                self.remote = replace(self.remote, at=stamp)
                self.replay.prompt.return_value = 1
                self.assertEqual(self.decide(), ('resume', 40))
                choice, _, times = self.replay.prompt.call_args.args
                self.assertEqual((choice.state, choice.options), ('ask', (('local', 75), ('trakt', 40))))
                self.assertEqual(times, (('local', STOP), ('trakt', STOP if stamp == STOP else None)))
                self.assertTrue(self.replay.land())

    def test_other_cut_requires_explicit_confirmation_and_a_usable_offset(self):
        self.remote = replace(self.remote, edition='other', duration=1000)
        self.assertEqual(self.decide(), STALE)
        choice = self.replay.prompt.call_args.args[0]
        self.assertEqual(choice.state, 'review_media')
        self.assertEqual(choice.media[-1], ('trakt', 'different', 1000))
        self.reopen()
        self.replay.prompt.return_value = ('confirm', 1)
        self.assertEqual(self.decide(), ('resume', 40))
        self.assertTrue(self.replay.land())
        self.reopen()
        self.remote = replace(self.remote, position=901)
        self.replay.prompt.return_value = ('confirm', 1)
        self.assertEqual(self.decide(), STALE)
        self.assertEqual(self.replay.prompt.call_args.args[0].options, (('local', 75),))

    def test_completion_suppresses_pause_without_retiring_it(self):
        self.remote = replace(self.remote, completed=True, position=None)
        self.assertEqual(self.decide(), ('completed', None))
        self.replay.prompt.assert_not_called()
        self.assertFalse(self.replay.land())
        self.assertEqual((self.read.call_count, self.checkpoint.call_count), (2, 2))
        self.assertEqual(self.path.read_bytes(), self.saved)
        self.reopen()
        self.remote = replace(self.remote, at=STOP - timedelta(seconds=1))
        self.assertEqual(self.decide(), ('resume', 75))

    def test_cancel_and_beginning_leave_both_records_untouched(self):
        original = self.remote
        self.replay.prompt.return_value = 'cancel'
        self.assertEqual(self.decide(), ('cancelled', None))
        self.assertFalse(self.replay.land())
        self.replay.position.assert_not_called()
        self.reopen()
        self.replay.prompt.return_value = 'beginning'
        self.assertEqual(self.decide(), ('beginning', None))
        self.replay.position.return_value = 0
        self.assertTrue(self.replay.land())
        self.assertEqual(self.remote, original)
        self.assertEqual(self.path.read_bytes(), self.saved)

    def test_foreign_malformed_or_failed_read_cannot_fall_back_to_local(self):
        original = self.remote
        for change in (dict(account='synthetic-b'), dict(generation=5), dict(verified=1),
                       dict(identity=dict(kind='movie', trakt_id=11)), dict(position=900),
                       dict(at=NOW.astimezone(timezone(timedelta(hours=1))))):
            with self.subTest(change=change):
                self.reopen()
                self.remote = replace(original, **change)
                self.assertEqual(self.decide(), STALE)
                self.replay.prompt.assert_not_called()
        self.reopen()
        self.read.side_effect = TimeoutError('private fixture reason')
        self.assertEqual(self.decide(), STALE)
        self.read.assert_called_once_with()
        self.replay.prompt.assert_not_called()

    def test_unselected_activity_change_still_vetoes_landing_and_stop_storage(self):
        self.remote = replace(self.remote, at=STOP - timedelta(seconds=1))
        self.assertEqual(self.decide(), ('resume', 75))
        self.replay.position.return_value = 75
        original = self.remote
        self.remote = replace(original, position=50)
        self.assertFalse(self.replay.land())
        self.remote = original
        self.assertFalse(self.replay.land())
        self.assertEqual(self.replay.stop()(), EventResult.ACCEPTED)
        self.assertFalse(self.replay.save(NOW))
        self.assertEqual(self.path.read_bytes(), self.saved)

    def test_remote_change_during_consent_vetoes_choice(self):
        def correct(*_):
            self.remote = replace(self.remote, completed=True, position=None)
            return 0

        self.replay.prompt.side_effect = correct
        self.assertEqual(self.decide(), STALE)
        self.replay.prompt.assert_called_once()
        self.assertFalse(self.replay.land())
        self.replay.position.assert_not_called()

    def _interrupt_checkpoint(self, number, action):
        read = self.replay.restart.read

        def interrupted(*args, **kwargs):
            result = read(*args, **kwargs)
            if read.call_count == number:
                action()
            return result

        self.replay.restart.read = interrupted

    def test_completion_during_final_checkpoint_check_at_each_stage(self):
        original = self.remote

        def complete():
            self.remote = replace(original, position=None, completed=True)

        for number in (2, 4, 6):
            with self.subTest(number=number):
                self.reopen()
                self.remote = original
                self._interrupt_checkpoint(number, complete)
                self.assertEqual(self.decide(), ('resume', 40) if number == 6 else STALE)
                self.assertFalse(self.replay.land())
                self.assertTrue(self.remote.completed)
                self.assertEqual(self.replay.prompt.call_count, int(number > 2))
                self.assertEqual((self.read.call_count, self.checkpoint.call_count), (number, number))
                self.remote = original
                self.assertFalse(self.replay.land())
                self.assertEqual(self.replay.position.call_count, int(number == 6))

    def test_account_change_blocks_subsequent_reads_including_final_check(self):
        def switch():
            self.case.scope = 'synthetic-b', 4

        for number in range(7):
            with self.subTest(number=number):
                self.case.scope = ACCOUNT, 4
                self.reopen()
                if number:
                    self._interrupt_checkpoint(number, switch)
                else:
                    switch()
                self.assertEqual(self.decide(), ('resume', 40) if number >= 5 else STALE)
                self.assertFalse(self.replay.land())
                self.assertEqual(self.checkpoint.call_count, number)
                self.assertEqual(self.read.call_count, number - int(number in (2, 4, 6)))
                self.assertEqual(self.replay.prompt.call_count, int(number > 2))

    def test_profile_switch_during_activity_probe_withdraws_confirmation(self):
        for number in range(1, 7):
            with self.subTest(number=number):
                self.reopen()

                def switch():
                    if self.read.call_count == number:
                        self.replay.widget._menu._resume_account = 'synthetic-b'
                    return self.remote

                self.read.side_effect = switch
                self.assertEqual(self.decide(), ('resume', 40) if number >= 5 else STALE)
                self.assertFalse(self.replay.land())
                self.assertEqual(self.read.call_count, number)
                self.assertEqual(self.replay.prompt.call_count, int(number > 2))

    def test_newer_stop_during_completion_check_withdraws_result(self):
        self.remote = replace(self.remote, at=STOP + timedelta(seconds=1), completed=True, position=None)
        writer = self.case.reopen_movie()
        self.case.calls.clear()
        self._interrupt_checkpoint(2, lambda: self.case.write(writer, at=NOW, position=25))
        self.assertEqual(self.decide(), STALE)
        self.replay.prompt.assert_not_called()
        self.reopen()
        self.assertEqual(self.decide(), ('resume', 25))

    def test_queued_stop_in_last_activity_probe_hides_position(self):
        pending = []

        def stop():
            if self.read.call_count == 2:
                pending.append(self.replay.stop())
            return self.remote

        self.read.side_effect = stop
        self.assertEqual(self.decide(), STALE)
        self.replay.prompt.assert_not_called()
        self.assertEqual(pending.pop()(), EventResult.ACCEPTED)
        self.assertFalse(self.replay.land())

    def test_changed_file_during_last_checkpoint_check_blocks_activity_read(self):
        self._interrupt_checkpoint(2, lambda: setattr(self.replay.file, 'return_value', '/homefx-rehearsal/new.mkv'))
        self.assertEqual(self.decide(), STALE)
        self.read.assert_called_once_with()
        self.replay.prompt.assert_not_called()

    def test_last_origin_check_can_reveal_completion_at_landing(self):
        self.assertEqual(self.decide(), ('resume', 40))
        original = self.replay.origin._guard

        def correct():
            original()
            if self.checkpoint.call_count == 6:
                self.remote = replace(self.remote, completed=True, position=None)

        self.replay.origin._guard = correct
        self.assertFalse(self.replay.land())
        self.assertTrue(self.remote.completed)
        self.assertEqual((self.read.call_count, self.checkpoint.call_count), (6, 6))

    def test_no_interactive_guard_between_final_comparison_and_disclosure(self):
        original = self.replay.origin._guard
        late = []

        def correct():
            original()
            if self.read.call_count == 2 and not self.replay.prompt.called:
                late.append(True)
                self.remote = replace(self.remote, completed=True, position=None)

        self.replay.origin._guard = correct
        self.assertEqual(self.decide(), ('resume', 40))
        self.assertEqual(late, [])

    def test_cancel_during_consent_checkpoint_blocks_final_activity_read(self):
        self._interrupt_checkpoint(4, lambda: setattr(self.case, 'abort', True))
        self.assertEqual(self.decide(), STALE)
        self.replay.prompt.assert_called_once()
        self.assertEqual((self.read.call_count, self.checkpoint.call_count), (3, 4))
        self.assertFalse(self.replay.land())
        self.replay.position.assert_not_called()

    def test_remote_episode_requires_a_pause_for_the_exact_episode_id(self):
        data = episodes.EpisodeFilterTests()
        self.addCleanup(data.doCleanups)
        data.setUp()
        route = data.ref, data.item, 1, 'aired_unwatched'

        def episode():
            return fixture.Recording(self.case, EpisodeOrigin(route, data.library.widget_episodes(*route), 0))

        first = episode()
        self.case.write(first)
        self.remote = replace(self.remote, identity=first.origin.identity)
        self.replay = episode()
        self.assertEqual(self.decide(), ('resume', 40))
        self.replay.position.return_value = 40
        self.assertTrue(self.replay.land())
        data.episodes[2]['ids']['trakt'] += 100
        data.library.clear()
        self.replay = episode()
        self.assertEqual(first.origin.identity, self.replay.origin.identity)
        self.assertEqual(self.decide(), STALE)
        self.replay.prompt.assert_not_called()

    def test_final_probe_must_still_return_valid_activity_even_if_equal(self):
        for invalid in (replace(self.remote, verified=1), TimeoutError('private fixture reason')):
            with self.subTest(kind=type(invalid).__name__):
                self.reopen()
                self.read.side_effect = [self.remote] * 5 + [invalid]
                self.assertEqual(self.decide(), ('resume', 40))
                self.assertFalse(self.replay.land())
                self.assertFalse(self.replay.land())
                self.assertEqual(self.read.call_count, 6)

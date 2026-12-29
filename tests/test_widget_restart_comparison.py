"""Compare a reopened synthetic stop with independent Trakt observations."""
from dataclasses import replace
from datetime import timedelta
from unittest import TestCase
from unittest.mock import Mock

import test_widget_local_restart as fixture
import test_widget_resume as resume_fixture
from test_widget_resume import ACCOUNT, NOW, STALE
from tools.resume_choice import Activity
from tools.widget_resume import resume_local


class RestartComparisonTests(TestCase):
    def setUp(self):
        replay = self.replay = fixture.WidgetLocalRestartTests()
        self.addCleanup(replay.doCleanups)
        replay.setUp()
        replay.reopen()
        self.case = replay.case
        self.remote = Activity(ACCOUNT, 4, self.case.origin.identity, 'cut', 7200, NOW, 1200, True)
        self.read_trakt = Mock(side_effect=lambda: self.remote)

    def tearDown(self):
        self.assertEqual(self.case.calls, [])

    def decide(self):
        case = self.case
        return resume_local(case.menu, case.handle, started_ns=0, as_of=NOW, read=case.read,
                            prompt=case.prompt, restart=self.replay.restart, read_trakt=self.read_trakt)

    def test_newer_trakt_rewind_needs_consent_and_separate_landing_sample(self):
        self.assertEqual(self.decide(), ('resume', 1200))
        choice, _, times = self.case.prompt.call_args.args
        self.assertEqual(choice.options, (('trakt', 1200),))
        self.assertEqual(times, (('trakt', NOW),))
        self.assertIsNone(self.case.menu._menu._local.current.snapshot().position)
        # Each local snapshot has a matching late check after the view guard.
        self.assertEqual(self.read_trakt.call_count, 4)
        self.case.sample(1200)
        self.assertTrue(self.replay.land())
        self.assertEqual(self.read_trakt.call_count, 6)
        self.read_trakt.reset_mock()
        self.assertFalse(self.replay.land())
        self.read_trakt.assert_not_called()

    def test_more_recent_local_stop_wins_over_further_remote_progress(self):
        self.remote = replace(self.remote, at=fixture.STOP - timedelta(seconds=1), position=5100)
        self.assertEqual(self.decide(), ('resume', 3700))
        choice, _, times = self.case.prompt.call_args.args
        self.assertEqual(choice.options, (('local', 3700),))
        self.assertEqual(times, (('local', fixture.STOP),))

    def test_agreement_offers_one_position_with_both_timestamps(self):
        self.remote = replace(self.remote, position=3700)
        self.assertEqual(self.decide(), ('resume', 3700))
        choice, _, times = self.case.prompt.call_args.args
        self.assertEqual(choice.options, (('both', 3700),))
        self.assertEqual(times, (('local', fixture.STOP), ('trakt', NOW)))

    def test_equal_or_unknown_timestamp_offers_both_positions_without_default(self):
        for stamp in (fixture.STOP, None):
            with self.subTest(stamp=stamp):
                self.replay.reopen()
                self.remote = replace(self.remote, at=stamp)
                self.case.prompt.return_value = 1
                self.assertEqual(self.decide(), ('resume', 1200))
                choice = self.case.prompt.call_args.args[0]
                self.assertEqual(choice.state, 'ask')
                self.assertEqual(choice.options, (('local', 3700), ('trakt', 1200)))

    def test_newer_completion_suppresses_old_pause_without_offering_resume(self):
        self.remote = replace(self.remote, completed=True, position=None)
        self.assertEqual(self.decide(), ('completed', None))
        self.case.prompt.assert_not_called()
        self.assertEqual(self.read_trakt.call_count, 2)

    def test_newer_stop_during_origin_check_withdraws_completed_result(self):
        other = resume_fixture.WidgetResumeTests()
        self.addCleanup(other.doCleanups)
        other.setUp()
        self.remote = replace(self.remote, completed=True, position=None,
                              at=fixture.STOP + timedelta(milliseconds=500))
        guard = self.case.origin._guard
        changed = []

        def rewind():
            guard()
            if self.replay.restart.read.called and not changed:
                self.replay.save(3200, origin=other.origin)
                changed.append(True)

        self.case.origin._guard = rewind
        self.assertEqual(self.decide(), STALE)
        self.assertEqual(changed, [True])
        self.case.prompt.assert_not_called()
        self.replay.reopen()
        self.assertEqual(self.decide(), ('resume', 3200))

    def _complete_during_check(self, number):
        read = self.replay.open_checkpoint().read

        def check(*args, **kwargs):
            observation = read(*args, **kwargs)
            if self.replay.restart.read.call_count == number:
                self.remote = replace(self.remote, completed=True, position=None)
            return observation

        self.replay.restart.read.side_effect = check

    def test_completion_during_last_checkpoint_check_hides_position(self):
        self._complete_during_check(2)
        self.assertEqual(self.decide(), STALE)
        self.assertTrue(self.remote.completed)
        self.case.prompt.assert_not_called()

    def test_completion_after_consent_during_checkpoint_check_vetoes_resume(self):
        self._complete_during_check(4)
        self.assertEqual(self.decide(), STALE)
        self.assertTrue(self.remote.completed)
        self.case.prompt.assert_called_once()
        self.case.sample(1200)
        self.assertFalse(self.replay.land())

    def test_completion_during_last_checkpoint_check_vetoes_landing_once(self):
        initial = self.remote
        self._complete_during_check(6)
        self.assertEqual(self.decide(), ('resume', 1200))
        self.case.sample(1200)
        self.assertFalse(self.replay.land())
        self.assertTrue(self.remote.completed)
        self.remote = initial
        self.assertFalse(self.replay.land())

    def test_absent_remote_activity_leaves_verified_local_option(self):
        self.remote = None
        self.assertEqual(self.decide(), ('resume', 3700))
        self.assertEqual(self.case.prompt.call_args.args[0].options, (('local', 3700),))

    def test_failed_reader_never_retries_or_exposes_private_reason(self):
        self.read_trakt.side_effect = TimeoutError('synthetic private details')
        self.assertEqual(self.decide(), STALE)
        self.case.prompt.assert_not_called()
        self.read_trakt.assert_called_once_with()

    def test_foreign_or_unverified_activity_is_not_treated_as_absent(self):
        original = self.remote
        for change in (dict(account='synthetic-b'), dict(generation=5), dict(verified=1),
                       dict(identity=dict(kind='movie', trakt_id=11))):
            with self.subTest(change=change):
                self.replay.reopen()
                self.remote = replace(original, **change)
                self.assertEqual(self.decide(), STALE)
        self.case.prompt.assert_not_called()

    def test_activity_corrected_during_consent_invalidates_choice(self):
        def correct(*_):
            self.remote = replace(self.remote, completed=True, position=None)
            return 0

        self.case.prompt.side_effect = correct
        self.assertEqual(self.decide(), STALE)
        self.case.prompt.assert_called_once()
        self.read_trakt.reset_mock()
        self.case.sample(1200)
        self.assertFalse(self.replay.land())
        self.read_trakt.assert_not_called()

    def test_change_to_unselected_remote_activity_still_invalidates_landing(self):
        self.remote = replace(self.remote, at=fixture.STOP - timedelta(seconds=30))
        self.assertEqual(self.decide(), ('resume', 3700))
        self.case.sample(3700)
        original = self.remote
        self.remote = replace(original, position=1500)
        self.assertFalse(self.replay.land())
        self.remote = original
        self.read_trakt.reset_mock()
        self.assertFalse(self.replay.land())
        self.read_trakt.assert_not_called()

    def test_checkpoint_owner_loss_blocks_even_the_remote_probe(self):
        self.replay.scope = 'synthetic-b', 4
        self.assertEqual(self.decide(), STALE)
        self.read_trakt.assert_not_called()
        self.case.prompt.assert_not_called()

    def test_final_origin_check_can_observe_completion_after_landing_sample(self):
        self.assertEqual(self.decide(), ('resume', 1200))
        self.case.sample(1200)
        guard = self.case.origin._guard
        menu = self.case.menu._menu
        observe = menu.observe_local_landing
        verified = []

        def verify(*args):
            valid = observe(*args)
            verified.append(valid)
            return valid

        def correct():
            guard()
            if verified:
                self.remote = replace(self.remote, completed=True, position=None)

        menu.observe_local_landing = verify
        self.case.origin._guard = correct
        self.assertFalse(self.replay.land())
        self.assertEqual(verified, [True])
        self.assertTrue(self.remote.completed)

    def test_owner_switch_after_landing_blocks_final_activity_read(self):
        self.assertEqual(self.decide(), ('resume', 1200))
        self.case.sample(1200)
        menu = self.case.menu._menu
        observe = menu.observe_local_landing
        owners = []

        def switch(*args):
            accepted = observe(*args)
            self.replay.scope = ('synthetic-b', 4)
            return accepted

        def read():
            owners.append(self.replay.scope)
            return self.remote

        menu.observe_local_landing = switch
        self.read_trakt.side_effect = read
        self.assertFalse(self.replay.land())
        self.assertEqual(owners, [(ACCOUNT, 4)])
        self.assertEqual(self.replay.restart.read.call_count, 5)

    def test_video_profile_switch_after_landing_blocks_final_checkpoint_read(self):
        self.assertEqual(self.decide(), ('resume', 1200))
        self.case.sample(1200)
        menu = self.case.menu._menu
        observe = menu.observe_local_landing

        def switch(*args):
            accepted = observe(*args)
            self.case.menu._account = 'synthetic-b'
            return accepted

        menu.observe_local_landing = switch
        self.assertFalse(self.replay.land())
        self.assertEqual(self.replay.restart.read.call_count, 5)
        self.assertEqual(self.read_trakt.call_count, 5)

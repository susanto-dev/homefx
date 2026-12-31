"""R9C retirement follows a newer verified completion of the same saved episode."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

import test_widget_completion as fixture
from tools.local_restart import LocalRestart
from tools.native_playback import EventResult
from tools.resume_choice import Activity
from tools.widget_resume import WidgetProgress, observe_landing, resume_local
from tools.widget_source import WidgetSource


ACCOUNT = 'synthetic-account'
STOP = datetime(2026, 12, 29, 10, tzinfo=timezone.utc)
WATCHED = STOP + timedelta(minutes=10)


class WidgetRetirementTests(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.profile = Path(folder.name)
        case = self.case = fixture.WidgetCompletionTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        case.dispatch()
        self.assertEqual(case.handle.sample(30, 100)(), EventResult.ACCEPTED)
        self.assertEqual(case.handle.callback('onPlayBackStopped')(), EventResult.ACCEPTED)
        self.assertTrue(self.checkpoint().save(case.source, case.handle, edition='cut', at=STOP))
        case.finish()

    def tearDown(self):
        self.assertEqual(self.case.data.calls, [])

    def checkpoint(self, account=ACCOUNT):
        return LocalRestart(self.profile, lambda: (account, 4))

    def report(self, *, edition='cut', at=WATCHED, account=ACCOUNT, offer=False):
        case = self.case
        options = dict(following=case.following, prompt=case.prompt) if offer else {}
        return case.review.report(case.handle, local_stop=self.checkpoint(account), edition=edition, at=at,
                                  **options)

    def assert_reopened(self, *, retired):
        # Reopen the original private profile without a live predecessor,
        # connected progress, or a second library read.
        case = self.case
        case.source = WidgetSource(4, lambda: False, lambda: 4, account=ACCOUNT)
        case.dispatch()
        view = WidgetProgress(ACCOUNT, 4, case.origin.identity, fixture.FILE, 'cut', 100, WATCHED)
        prompt = Mock(return_value=0)
        result = resume_local(case.source, case.handle, started_ns=0, as_of=WATCHED,
                              read=lambda: view, prompt=prompt, restart=self.checkpoint())
        if retired:
            self.assertNotEqual(result[0], 'resume')
            prompt.assert_not_called()
        else:
            self.assertEqual(result, ('resume', 30))
            prompt.assert_called_once()
            self.assertEqual(prompt.call_args.args[0].options, (('local', 30),))

    def test_newer_watched_retires_pause_without_changing_next_or_replaying_report(self):
        self.assertEqual(self.report(offer=True), ('watched', True))
        self.assertIs(self.case.review.local_retired, True)
        self.case.prompt.assert_called_once_with(fixture.NEXT)
        self.assertEqual(self.report(), ('duplicate', False))
        self.case.outcome.assert_called_once()
        self.assert_reopened(retired=True)

    def test_episode_rewatch_after_completion_needs_a_new_prompt_and_sample(self):
        self.assertEqual(self.report(), ('watched', False))
        case = self.case
        case.source = WidgetSource(4, lambda: False, lambda: 4, account=ACCOUNT)
        case.dispatch()
        later = WATCHED + timedelta(minutes=2)
        view = WidgetProgress(ACCOUNT, 4, case.origin.identity, fixture.FILE, 'cut', 100, later)
        progress = Activity(ACCOUNT, 4, case.origin.identity, 'cut', 100, later, 12, True)
        prompt = Mock(return_value=0)
        result = resume_local(case.source, case.handle, started_ns=0, as_of=later,
                              read=lambda: view, prompt=prompt, restart=self.checkpoint(),
                              read_trakt=lambda: progress)
        self.assertEqual(result, ('resume', 12))
        prompt.assert_called_once()
        self.assertEqual(prompt.call_args.args[0].options, (('trakt', 12),))
        self.assertEqual(case.handle.sample(12, 100)(), EventResult.ACCEPTED)
        self.assertTrue(observe_landing(case.source, case.handle, 1))
        self.assertFalse(observe_landing(case.source, case.handle, 2))
        case.outcome.assert_called_once()
        case.prompt.assert_not_called()

    def test_replaced_recorder_cannot_report_or_retire_a_pause(self):
        fixture.swap_recorder(self.case.source)
        self.assertFalse(self.report(offer=True)[1])
        self.case.outcome.assert_not_called()
        self.assert_reopened(retired=False)

    def test_recorder_replaced_during_response_blocks_retirement_and_next(self):
        def replace(*args):
            fixture.swap_recorder(self.case.source)
            return 'scrobble'

        self.case.outcome.side_effect = replace
        self.assertFalse(self.report(offer=True)[1])
        self.case.prompt.assert_not_called()
        self.report()
        self.case.outcome.assert_called_once()
        self.assert_reopened(retired=False)

    def test_uncertain_report_preserves_measured_pause(self):
        self.case.outcome.return_value = None
        self.assertEqual(self.report(), ('pending', False))
        self.assertIsNone(self.case.review.local_retired)
        self.assert_reopened(retired=False)

    def test_resume_response_does_not_turn_position_into_completion(self):
        self.case.outcome.return_value = 'pause'
        self.assertEqual(self.report(), ('resume', False))
        self.assertIsNone(self.case.review.local_retired)
        self.assert_reopened(retired=False)

    def test_different_checkpoint_owner_cannot_retire_original_position(self):
        self.assertEqual(self.report(account='synthetic-b'), ('watched', False))
        self.assertIs(self.case.review.local_retired, False)
        self.assert_reopened(retired=False)

    def test_watched_other_edition_preserves_position(self):
        self.assertEqual(self.report(edition='alternate'), ('watched', False))
        self.assertIs(self.case.review.local_retired, False)
        self.assert_reopened(retired=False)

    def test_older_verified_completion_does_not_override_a_later_pause(self):
        self.assertEqual(self.report(at=STOP - timedelta(seconds=1)), ('watched', False))
        self.assert_reopened(retired=False)

    def test_unverified_played_time_preserves_pause_and_skips_submission(self):
        self.case.played.return_value = False
        self.assertEqual(self.report(), ('unverified', False))
        self.case.outcome.assert_not_called()
        self.assert_reopened(retired=False)

    def test_checkpoint_write_failure_preserves_service_outcome_without_retry(self):
        with patch.object(LocalRestart, '_save', side_effect=OSError('synthetic')) as write:
            self.assertEqual(self.report(), ('watched', False))
            self.assertIs(self.case.review.local_retired, False)
            self.assertEqual(self.report(), ('duplicate', False))
            write.assert_called_once()
        self.case.outcome.assert_called_once()
        self.assert_reopened(retired=False)

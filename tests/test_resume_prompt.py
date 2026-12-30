"""Recording-only R9 decisions share native dialog, lineage and file guards."""
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import unittest
from unittest.mock import Mock

from test_native_playback import FIXTURE, MOVIE, RecordingPlayer
from test_native_selection import source
from tools.native_playback import EventResult, PlaybackResult
from tools.native_session import RecordingSession
from tools.resume_choice import Activity
from tools.resume_prompt import ResumeView, prompt_resume


NOW = datetime(2026, 12, 29, tzinfo=timezone.utc)
REMOTE = Activity('profile_A', 4, MOVIE, 'cut', 7200, NOW, 2400, True)


class ResumePromptTests(unittest.TestCase):
    def setUp(self):
        self.file, self.owner = FIXTURE, 4
        self.session = RecordingSession(RecordingPlayer(), 4, lambda: False, lambda: self.owner,
                                        playing_file=lambda: self.file)
        self.start()
        self.previous = self.session.current
        self.assertEqual(self.session.callbacks.sample(3900, 7200)(), EventResult.ACCEPTED)
        self.assertEqual(self.session.callbacks.callback('onPlayBackStopped')(), EventResult.ACCEPTED)
        self.start()
        self.selection = self.session.current
        self.view = ResumeView('profile_A', FIXTURE, 'cut', 7200, NOW - timedelta(hours=2), REMOTE, 'cut')
        self.dialog = Mock(return_value=0)

    def start(self):
        self.assertEqual(self.session.choose(MOVIE, [source()], lambda _: 0), PlaybackResult.ACCEPTED)
        self.assertEqual(self.session.callbacks.callback('onAVStarted')(), EventResult.ACCEPTED)

    def offer(self):
        return prompt_resume(self.session, self.selection, account='profile_A', as_of=NOW,
                             read=lambda: self.view, prompt=self.dialog)

    def test_same_file_replay_on_new_recorder_cannot_inherit_local_stop(self):
        self.assertEqual(self.session.callbacks.sample(1200, 7200)(), EventResult.ACCEPTED)
        self.assertEqual(self.session.callbacks.callback('onPlayBackStopped')(), EventResult.ACCEPTED)
        self.previous = self.selection
        self.session._player = RecordingPlayer()
        self.start()
        self.selection = self.session.current
        self.view = replace(self.view, trakt=None)
        self.assertEqual(self.offer(), ('stale', None))
        self.dialog.assert_not_called()

    def test_lost_predecessor_reader_during_dialog_discards_choice(self):
        self.view = replace(self.view, trakt=None)

        def detach(*_):
            self.previous._playing_file = lambda: self.file
            return 0

        self.dialog.side_effect = detach
        self.assertEqual(self.offer(), ('stale', None))
        self.dialog.assert_called_once()

    def test_rewind_is_a_suggestion_only_and_consumes_local_transfer(self):
        self.assertEqual(self.offer(), ('resume', 2400))
        choice, actions, times = self.dialog.call_args.args
        self.assertEqual(times, (('trakt', NOW),))
        self.assertEqual(choice.options, (('trakt', 2400),))
        self.assertEqual(actions, ('beginning', 'cancel'))
        self.assertIsNone(self.selection.snapshot().position)
        self.assertEqual(self.offer(), ('stale', None))
        self.assertFalse(self.session.controls.resume(self.previous, self.dialog, self.fail))
        self.dialog.assert_called_once()

    def test_missing_time_requires_explicit_choice(self):
        self.view = replace(self.view, stopped_at=None)
        self.dialog.return_value = 1
        self.assertEqual(self.offer(), ('resume', 2400))
        choice = self.dialog.call_args.args[0]
        self.assertEqual(choice.state, 'ask')
        self.assertEqual(choice.options, (('local', 3900), ('trakt', 2400)))

        self.assertEqual(self.dialog.call_args.args[2], (('local', None), ('trakt', NOW)))

    def test_replaced_edition_with_matching_file_and_duration_rejects_plain_selection(self):
        self.view = replace(self.view, stopped_edition='other cut')
        self.assertEqual(self.offer(), ('stale', None))
        choice, actions, times = self.dialog.call_args.args
        self.assertEqual(choice.state, 'review_media')
        self.assertEqual(choice.media, (('current', 'current', 7200), ('local', 'different', 7200),
                                        ('trakt', 'same', 7200)))
        self.assertNotIn('cut', repr((choice.media, choice.options, actions, times)))
        self.assertEqual(choice.options, (('local', 3900), ('trakt', 2400)))
        self.assertEqual(times, (('local', self.view.stopped_at), ('trakt', NOW)))
        self.assertEqual(actions, ('beginning', 'cancel'))
        self.assertEqual(self.offer(), ('stale', None))
        self.dialog.assert_called_once()

    def test_local_offline_cut_requires_explicit_confirmation_and_never_seeks(self):
        self.view = replace(self.view, trakt=None, stopped_edition='other cut')
        self.dialog.return_value = ('confirm', 0)
        self.assertEqual(self.offer(), ('resume', 3900))
        self.assertIsNone(self.selection.snapshot().position)

    def test_duration_change_during_review_discards_confirmation(self):
        self.view = replace(self.view, duration=4500)

        def replace_cut(*_):
            self.view = replace(self.view, duration=4501)
            return ('confirm', 0)

        self.dialog.side_effect = replace_cut
        self.assertEqual(self.offer(), ('stale', None))

    def test_unverified_previous_edition_never_inherits_current_edition(self):
        self.view = replace(self.view, stopped_edition=None)
        self.assertEqual(self.offer(), ('review_media', None))
        self.dialog.assert_not_called()

    def test_future_time_is_hidden(self):
        self.view = replace(self.view, stopped_at=NOW + timedelta(days=1))
        self.assertEqual(self.offer(), ('resume', 3900))
        self.assertEqual(self.dialog.call_args.args[2], (('local', None), ('trakt', NOW)))

    def test_offline_local_point_can_be_declined(self):
        self.view = replace(self.view, trakt=None)
        self.dialog.return_value = 'cancel'
        self.assertEqual(self.offer(), ('cancelled', None))
        self.assertEqual(self.dialog.call_args.args[0].options, (('local', 3900),))
        self.assertEqual(self.offer(), ('stale', None))

    def test_start_over_does_not_sample_or_seek(self):
        self.dialog.return_value = 'beginning'
        self.assertEqual(self.offer(), ('beginning', None))
        self.assertIsNone(self.selection.snapshot().position)

    def test_updated_remote_point_discards_old_answer(self):
        def update(*args):
            self.view = replace(self.view, trakt=replace(REMOTE, position=1200))
            return 0
        self.dialog.side_effect = update
        self.assertEqual(self.offer(), ('stale', None))

    def test_silent_file_change_invalidates_choice(self):
        def switch(*args):
            self.file = '/homefx-rehearsal/other.mp4'
            return 0
        self.dialog.side_effect = switch
        self.assertEqual(self.offer(), ('stale', None))

    def test_nested_offer_and_account_switch(self):
        def switch(*args):
            self.assertEqual(self.offer(), ('stale', None))
            self.owner += 1
            return 0
        self.dialog.side_effect = switch
        self.assertEqual(self.offer(), ('stale', None))
        self.dialog.assert_called_once()

    def test_new_completion_suppresses_local_offer(self):
        self.view = replace(self.view, trakt=replace(REMOTE, position=None, completed=True))
        self.assertEqual(self.offer(), ('completed', None))
        self.dialog.assert_not_called()

    def test_foreign_read_never_reaches_prompt(self):
        self.view = replace(self.view, account='profile_B')
        self.assertEqual(self.offer(), ('stale', None))
        self.dialog.assert_not_called()

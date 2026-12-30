"""R9C recorded choices and subsequent R8B evidence use separate observations."""
from copy import copy
from dataclasses import replace
from datetime import timedelta, timezone
import unittest
from unittest.mock import Mock

from test_native_playback import FIXTURE, MOVIE, RecordingPlayer
from test_native_selection import source
from test_resume_prompt import NOW, REMOTE
from tools.completion_review import CompletionReview
from tools.native_playback import EventResult, PlaybackResult
from tools.native_session import RecordingSession
from tools.resume_handoff import record_resume
from tools.resume_prompt import ResumeView
from tools.viewing_evidence import ViewingEvidence


class HandoffTests(unittest.TestCase):
    def setUp(self):
        self.new_session()

    def new_session(self):
        self.file = FIXTURE
        self.owner = 4
        self.session = RecordingSession(RecordingPlayer(), 4, lambda: False, lambda: self.owner,
                                        playing_file=lambda: self.file)
        self.view = ResumeView('profile_A', FIXTURE, 'cut', 7200, None, REMOTE, 'cut')
        self.evidence = ViewingEvidence(self.session)
        self.outcome = Mock(return_value='scrobble')
        self.review = CompletionReview(self.session, exclusive=lambda: True, played_through=self.evidence,
                                       unmodified=lambda *_: True, outcome=self.outcome)
        self.start()

    def start(self):
        self.assertEqual(self.session.choose(MOVIE, [source()], lambda _: 0), PlaybackResult.ACCEPTED)
        self.selection = self.session.current
        self.event('onAVStarted')
        self.assertTrue(self.evidence.observe(self.selection, 'start', 0))
        self.assertEqual(self.review.report(self.selection), 'recorded')

    def event(self, name):
        self.assertEqual(self.session.callbacks.callback(name)(), EventResult.ACCEPTED)

    def sample(self, position, duration=7200):
        self.assertEqual(self.session.callbacks.sample(position, duration)(), EventResult.ACCEPTED)

    def decide(self, answer=0):
        return record_resume(self.session, self.selection, account='profile_A', as_of=NOW,
                             read=lambda: self.view, prompt=lambda *_: answer)

    def finish(self):
        self.sample(6600)
        self.assertTrue(self.evidence.observe(self.selection, 'sample', 6700 * 10**9))
        self.event('onPlayBackStopped')
        return self.review.report(self.selection)

    def test_undelivered_sample_cannot_trigger_private_landing_read(self):
        read = Mock(return_value=self.view)
        decision, landing = record_resume(self.session, self.selection, account='profile_A', as_of=NOW,
                                          read=read, prompt=lambda *_: 0)
        self.assertEqual(decision, ('resume', 2400))
        read.reset_mock()
        deliver = self.session.callbacks.sample(2400, 7200)
        self.assertFalse(landing.observe(self.evidence, 1))
        read.assert_not_called()
        self.assertEqual(deliver(), EventResult.ACCEPTED)
        self.assertFalse(landing.observe(self.evidence, 2))

    def test_invalid_landing_cannot_reopen_private_activity(self):
        for case in ('reader', 'offset', 'duration', 'paused'):
            with self.subTest(case=case):
                self.new_session()
                read = Mock(return_value=self.view)
                _, landing = record_resume(self.session, self.selection, account='profile_A', as_of=NOW,
                                           read=read, prompt=lambda *_: 0)
                if case == 'paused':
                    self.event('onPlayBackPaused')
                else:
                    self.sample(2401 if case == 'offset' else 2400, 7201 if case == 'duration' else 7200)
                if case == 'reader':
                    self.session._playing_file = lambda: self.file
                read.reset_mock()
                self.assertFalse(landing.observe(self.evidence, 1))
                read.assert_not_called()

    def test_remote_choice_is_not_a_sample_or_played_time(self):
        decision, pending = self.decide()
        self.assertEqual(decision, ('resume', 2400))
        self.assertIsNone(self.selection.snapshot().position)
        self.assertEqual(self.decide(), (('stale', None), None))
        with self.assertRaises(TypeError):
            copy(pending)
        self.sample(2400)
        self.assertTrue(pending.observe(self.evidence, 1))
        self.assertFalse(pending.observe(self.evidence, 1))
        self.assertEqual(self.finish(), 'unverified')
        self.outcome.assert_not_called()

    def test_explicit_beginning_requires_sample_at_zero_and_continuous_viewing(self):
        decision, pending = self.decide('beginning')
        self.assertEqual(decision, ('beginning', None))
        self.assertIsNone(self.selection.snapshot().position)
        self.sample(0)
        self.assertTrue(pending.observe(self.evidence, 1))
        self.assertEqual(self.finish(), 'watched')
        self.outcome.assert_called_once()

    def test_missing_times_use_explicit_local_choice(self):
        self.sample(3900)
        self.event('onPlayBackStopped')
        self.previous = self.selection
        self.start()
        decision, pending = self.decide(0)
        self.assertEqual(decision, ('resume', 3900))
        self.sample(3900)
        self.assertTrue(pending.observe(self.evidence, 1))
        self.assertEqual(self.finish(), 'unverified')

    def test_confirmed_cut_preserves_absolute_offset_and_rechecks_at_landing(self):
        for changed in (False, True):
            with self.subTest(changed=changed):
                self.new_session()
                self.view = replace(self.view, edition='extended', duration=8000)
                decision, pending = self.decide(('confirm', 0))
                self.assertEqual(decision, ('resume', 2400))
                self.sample(2400, 8000)
                if changed:
                    self.view = replace(self.view, trakt=replace(REMOTE, edition='another'))
                self.assertEqual(pending.observe(self.evidence, 1), not changed)

    def test_review_refuses_implicit_confirmation_and_invalid_offsets(self):
        for answer in (0, ('confirm', False), ('confirm', 1), ('yes', 0), ('confirm',)):
            with self.subTest(answer=answer):
                self.new_session()
                self.view = replace(self.view, edition='extended')
                self.assertEqual(self.decide(answer), (('stale', None), None))
        self.new_session()
        self.view = replace(self.view, duration=2400)
        self.assertEqual(self.decide(('confirm', 0)), (('stale', None), None))

    def test_shorter_cut_still_permits_cancel_or_start_from_zero(self):
        self.view = replace(self.view, duration=1200)
        self.assertEqual(self.decide('cancel'), (('cancelled', None), None))
        self.new_session()
        self.view = replace(self.view, duration=1200)
        decision, pending = self.decide('beginning')
        self.assertEqual(decision, ('beginning', None))
        self.sample(0, 1200)
        self.assertTrue(pending.observe(self.evidence, 1))

    def test_cancel_never_creates_an_acceptance(self):
        self.assertEqual(self.decide('cancel'), (('cancelled', None), None))
        self.assertEqual(self.decide(), (('stale', None), None))

    def test_queued_sample_vetoes_acceptance(self):
        def dialog(*_):
            self.deliver = self.session.callbacks.sample(5, 7200)
            return 0
        result = record_resume(self.session, self.selection, account='profile_A', as_of=NOW,
                               read=lambda: self.view, prompt=dialog)
        self.assertEqual(result, (('stale', None), None))
        self.assertEqual(self.deliver(), EventResult.ACCEPTED)

    def test_equal_but_invalid_remote_fields_do_not_confirm_landing(self):
        shifted = NOW.astimezone(timezone(timedelta(hours=1)))
        for change in ({'verified': 1}, {'completed': 0}, {'generation': 4.0}, {'at': shifted}):
            with self.subTest(change=change):
                self.new_session()
                _, pending = self.decide()
                self.view = replace(self.view, trakt=replace(REMOTE, **change))
                self.assertEqual(self.view.trakt, REMOTE)
                self.sample(2400)
                self.assertFalse(pending.observe(self.evidence, 1))

    def test_no_retry_after_mismatched_or_missing_landing(self):
        for case in ('offset', 'duration', 'edition', 'account', 'file', 'owner', 'queued',
                     'early', 'restart', 'updated'):
            with self.subTest(case=case):
                self.new_session()
                _, pending = self.decide()
                if case == 'early':
                    self.assertFalse(pending.observe(self.evidence, 0))
                if case == 'restart':
                    self.event('onPlayBackStopped')
                    self.start()
                self.sample(2500 if case == 'offset' else 2400, 7201 if case == 'duration' else 7200)
                original = self.view
                if case == 'edition':
                    self.view = replace(self.view, edition='other')
                if case == 'account':
                    self.view = replace(self.view, account='profile_B')
                if case == 'updated':
                    self.view = replace(self.view, trakt=replace(REMOTE, position=20))
                if case == 'file':
                    self.file = '/homefx-rehearsal/other.mp4'
                if case == 'owner':
                    self.owner += 1
                if case == 'queued':
                    self.session.callbacks.callback('onPlayBackPaused')
                self.assertFalse(pending.observe(self.evidence, 1))
                self.view, self.owner, self.file = original, 4, FIXTURE
                self.assertFalse(pending.observe(self.evidence, 2))

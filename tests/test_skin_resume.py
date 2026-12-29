"""Fresh synthetic Home progress to R9C and an independently recorded landing."""
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from unittest import TestCase
from unittest.mock import Mock

from test_skin_source import MOVIE, FILE, local
from tools.native_playback import EventResult
from tools.resume_choice import Activity
from tools.skin_details import open_details
from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_progress import ProgressSnapshot
from tools.skin_resume import observe_landing, resume_local
from tools.skin_source import SkinSource
from tools.skin_view import home_window


NOW = datetime(2026, 12, 29, tzinfo=timezone.utc)
REMOTE = Activity('viewer', 4, MOVIE, 'cut', 7200, NOW, 2400, True)
LOCAL = replace(REMOTE, position=3900, at=NOW - timedelta(hours=2))


class SkinResumeTests(TestCase):
    def setUp(self):
        self.scope = ('viewer', 4)
        listing = Playlist(5, 'Private', 'viewer', True, (Title('movie', 8, 'Sample'),))
        self.catalogue = PlaylistCatalogue('viewer', 4, [listing], lambda: self.scope)
        self.rows = HomeRows(self.catalogue)
        self.rows.pin(5)
        self.details = open_details(self.rows, home_window(self.rows, 201), 5, 'movie', 8)
        self.source = SkinSource(self.rows, lambda: False)
        self.view = ProgressSnapshot('viewer', 4, MOVIE, 'cut', 7200, NOW, trakt=REMOTE)
        self.read = Mock(side_effect=lambda: self.view)
        self.prompt = Mock(return_value=0)
        self.start()

    def choose(self):
        return self.source.choose(self.details, MOVIE, requested=True, local=[local(MOVIE)], picker=lambda *_: 0)

    def start(self):
        self.assertEqual(self.choose(), 'accepted')
        self.handle = self.source.local_callbacks
        self.assertEqual(self.handle.callback('onAVStarted')(), EventResult.ACCEPTED)

    def sample(self, position):
        self.assertEqual(self.handle.sample(position, 7200)(), EventResult.ACCEPTED)

    def replay(self):
        self.sample(3900)
        self.assertEqual(self.handle.callback('onPlayBackStopped')(), EventResult.ACCEPTED)
        self.start()
        self.view = replace(self.view, local=LOCAL)

    def decide(self):
        return resume_local(self.source, self.handle, started_ns=0, as_of=NOW, read=self.read, prompt=self.prompt)

    def test_rewind_after_measured_stop_and_one_independent_landing(self):
        self.replay()
        self.assertEqual(self.decide(), ('resume', 2400))
        self.assertEqual(self.prompt.call_args.args[0].options, (('trakt', 2400),))
        self.assertEqual(self.source.recorded, (FILE, FILE))
        self.assertIsNone(self.source._menu._local.current.snapshot().position)
        self.sample(2400)
        self.assertTrue(observe_landing(self.source, self.handle, 1))
        self.assertFalse(observe_landing(self.source, self.handle, 2))
        self.assertEqual(self.read.call_count, 3)

    def test_missing_remote_and_verified_local_stop_can_start_over(self):
        self.replay()
        self.view = replace(self.view, trakt=None)
        self.prompt.return_value = 'beginning'
        self.assertEqual(self.decide(), ('beginning', None))
        self.assertEqual(self.prompt.call_args.args[0].options, (('local', 3900),))
        self.sample(0)
        self.assertTrue(observe_landing(self.source, self.handle, 1))

    def test_card_alone_cannot_supply_a_missing_local_bookmark(self):
        self.view = replace(self.view, local=LOCAL)
        self.assertEqual(self.decide(), ('stale', None))
        self.prompt.assert_not_called()

    def test_metadata_cannot_attest_to_another_measured_stop(self):
        self.replay()
        self.view = replace(self.view, local=replace(LOCAL, position=3901))
        self.assertEqual(self.decide(), ('stale', None))
        self.prompt.assert_not_called()

    def test_profile_replacement_during_read_never_shows_progress(self):
        def swap():
            self.scope = ('replacement', 4)
            return self.view

        self.read.side_effect = swap
        self.assertEqual(self.decide(), ('stale', None))
        self.prompt.assert_not_called()

    def test_changed_progress_during_prompt_discards_answer_and_prevents_nested_source(self):
        nested = []

        def change(*_):
            nested.append(self.choose())
            self.view = replace(self.view, trakt=replace(REMOTE, position=15))
            return 0

        self.prompt.side_effect = change
        self.assertEqual(self.decide(), ('stale', None))
        self.assertEqual(nested, ['busy'])
        self.sample(2400)
        self.assertFalse(observe_landing(self.source, self.handle, 1))

    def test_revocation_while_awaiting_sample_loses_even_exact_landing(self):
        self.assertEqual(self.decide(), ('resume', 2400))
        self.catalogue.revoke(5)
        self.sample(2400)
        self.assertFalse(observe_landing(self.source, self.handle, 1))

    def test_confirmation_for_changed_edition_must_still_match_at_landing(self):
        self.view = replace(self.view, edition='alternate')
        self.prompt.return_value = ('confirm', 0)
        self.assertEqual(self.decide(), ('resume', 2400))
        self.view = replace(self.view, edition='another')
        self.sample(2400)
        self.assertFalse(observe_landing(self.source, self.handle, 1))

    def test_cancel_leaves_no_sample_or_second_offer(self):
        self.prompt.return_value = 'cancel'
        self.assertEqual(self.decide(), ('cancelled', None))
        self.assertEqual(self.decide(), ('stale', None))
        self.prompt.assert_called_once()
        self.assertIsNone(self.source._menu._local.current.snapshot().position)

    def test_tied_times_require_explicit_position_and_show_no_suggested_winner(self):
        self.replay()
        self.view = replace(self.view, local=replace(LOCAL, at=NOW))
        self.prompt.return_value = 1
        self.assertEqual(self.decide(), ('resume', 2400))
        choice = self.prompt.call_args.args[0]
        self.assertEqual(choice.state, 'ask')
        self.assertEqual(choice.options, (('local', 3900), ('trakt', 2400)))

    def test_newer_completion_suppresses_predecessor_pause(self):
        self.replay()
        self.view = replace(self.view, trakt=replace(REMOTE, completed=True, position=None))
        self.assertEqual(self.decide(), ('completed', None))
        self.prompt.assert_not_called()

    def test_displayed_snapshot_identity_must_match_the_recording(self):
        self.view = replace(self.view, identity=dict(MOVIE, trakt_id=99))
        self.assertEqual(self.decide(), ('stale', None))
        self.prompt.assert_not_called()

    def test_final_card_veto_cannot_be_reversed_by_a_late_matching_sample(self):
        active = self.source.active
        self.source.active = lambda callbacks: self.source._menu._landing is None and active(callbacks)
        self.assertEqual(self.decide(), ('stale', None))
        self.source.active = active
        self.sample(2400)
        self.assertFalse(observe_landing(self.source, self.handle, 1))

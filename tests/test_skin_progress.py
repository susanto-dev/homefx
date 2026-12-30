"""S07 detail status against the existing synthetic resume and series fixtures."""
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from unittest import TestCase
from unittest.mock import Mock

from test_native_next import NEXT
from test_native_playback import EPISODE, MOVIE
from test_native_series import row
from tools.resume_choice import Activity
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_progress import ProgressSnapshot, ProgressView, progress_for


class SkinProgressTests(TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 29, tzinfo=timezone.utc)
        self.movie = Title('movie', MOVIE['trakt_id'], 'Film')
        self.show = Title('show', EPISODE['show_trakt_id'], 'Series')
        self.owner = Mock(return_value=('viewer', 1))
        listing = Playlist(1, 'Private', 'viewer', True, (self.movie, self.show))
        self.catalogue = PlaylistCatalogue('viewer', 1, [listing], self.owner)
        self.local = Activity('viewer', 1, MOVIE, 'private-cut', 600, self.now, 120, True)
        self.fixture = ProgressSnapshot('viewer', 1, MOVIE, 'private-cut', 600, self.now, local=self.local)

    def view(self, **changes):
        return progress_for(self.catalogue, self.movie, replace(self.fixture, **changes))

    def test_newer_rewind_wins_and_matching_positions_have_one_label(self):
        older = replace(self.local, at=self.now - timedelta(minutes=1), position=240)
        self.assertEqual(self.view(trakt=older), ProgressView('resume', 'Resume at 2:00 · Local'))
        self.assertEqual(self.view(local=older, trakt=self.local), ProgressView('resume', 'Resume at 2:00 · Trakt'))
        self.assertEqual(self.view(trakt=self.local), ProgressView('resume', 'Resume at 2:00 · Local and Trakt'))
        self.assertEqual(self.view(local=None), ProgressView('empty'))

    def test_conflict_and_media_review_never_display_a_preselected_position(self):
        for view, expected in ((self.view(trakt=replace(self.local, position=300)), 'conflict'),
                               (self.view(edition='different'), 'review_media'),
                               (self.view(duration=700), 'review_media')):
            self.assertEqual(view.state, expected)
            self.assertNotRegex(view.label, 'private-cut|viewer|[0-9]')

    def test_foreign_progress_or_wrong_identity_cannot_label_a_card(self):
        for change in (dict(account='other'), dict(generation=2), dict(identity=EPISODE),
                       dict(verified=False), dict(identity=dict(MOVIE, trakt_id=43))):
            self.assertEqual(self.view(local=replace(self.local, **change)), ProgressView('unavailable'))
        for title in (Title('show', 42, 'Film'), Title('movie', 43, 'Film')):
            self.assertEqual(progress_for(self.catalogue, title, self.fixture), ProgressView('unavailable'))
        other = replace(self.local, account='other')
        self.assertEqual(self.view(account='other', local=other), ProgressView('unavailable'))

    def test_disconnect_during_projection_returns_no_status(self):
        self.owner.side_effect = [('viewer', 1), ('other', 1)]
        self.assertEqual(self.view(), ProgressView('unavailable'))
        self.owner.side_effect = None
        self.assertEqual(self.view(), ProgressView('unavailable'))

    def test_next_requires_completion_and_a_reconciled_aired_pair(self):
        activity = replace(self.local, identity=EPISODE)
        series = [row(EPISODE, True, 31), row(NEXT, False, 32)]
        snapshot = replace(self.fixture, identity=EPISODE, local=activity, successor=NEXT, series=series)

        def show(view):
            return progress_for(self.catalogue, self.show, view)

        self.assertEqual(show(snapshot), ProgressView('resume', 'S2E3 · Resume at 2:00 · Local'))
        completed = replace(snapshot, local=replace(activity, completed=True, position=None))
        self.assertEqual(show(completed), ProgressView('next', 'Next · S3E1'))
        self.assertEqual(show(replace(completed, successor=None, series=None)),
                         ProgressView('completed', 'S2E3 · Completed'))
        for change in (dict(watched=True, aired_unwatched=False),
                       dict(release_at=self.now + timedelta(days=1)), dict(show_id=99),
                       dict(playable=True), dict(last_played=self.now + timedelta(seconds=1), progress=12)):
            altered = [series[0], dict(series[1], **change)]
            self.assertEqual(show(replace(completed, series=altered)), ProgressView('unavailable'))
        self.assertEqual(show(replace(completed, series=None)), ProgressView('unavailable'))

    def test_next_is_withdrawn_when_final_profile_probe_observes_new_completion(self):
        activity = replace(self.local, identity=EPISODE, completed=True, position=None)
        series = [row(EPISODE, True, 31), row(NEXT, False, 32)]
        snapshot = replace(self.fixture, identity=EPISODE, local=activity, successor=NEXT, series=series)

        def probe():
            if self.owner.call_count == 2:
                series[1].update(watched=True, aired_unwatched=False)
            return 'viewer', 1

        self.owner.reset_mock()
        self.owner.side_effect = probe
        self.assertEqual(progress_for(self.catalogue, self.show, snapshot), ProgressView('unavailable'))

"""Read an actual Video fixture stop on a reopened, saved Home movie."""
from dataclasses import replace
from datetime import timedelta
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock

import test_local_restart as video
from tools.resume_choice import Activity
from tools.skin_details import open_details
from tools.skin_local_progress import saved_movie_progress
from tools.skin_playlists import Playlist, PlaylistCatalogue, PlaylistError, Title
from tools.skin_progress import ProgressView
from tools.skin_restart import SavedHome
from tools.skin_view import home_window
from tools.widget_completion import WidgetCompletion


DENIED = ProgressView('unavailable')
LATER = video.NOW + timedelta(minutes=1)


class SavedMovieProgressTests(TestCase):
    def setUp(self):
        case = self.video = video.LocalRestartTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        self.scope = case.owner
        movie = Title('movie', case.movie.identity['trakt_id'], 'Private movie')
        self.pin = Playlist(1, 'Private', video.ACCOUNT, True, (movie, Title('show', 20, 'Series')))
        home = SavedHome(case.path, self.catalogue())
        home.rows.pin(1)
        home.save()
        case.start(position=127)
        case.stop()
        self.assertTrue(case.save())
        self.catalog = self.catalogue()
        self.home = SavedHome(case.path, self.catalog)
        self.select()
        self.restart = case.reopen_checkpoint()
        self.read = Mock(wraps=case.reopen().widget_list)
        self.grant = dict(authorized=True, generation=4, fixture=video.FILE, identity=case.movie.identity)

    def catalogue(self):
        return PlaylistCatalogue(*self.scope, [self.pin], lambda: self.scope)

    def select(self, kind='movie', control=202):
        rows = self.home.rows
        title = next(item for item in self.pin.items if item.kind == kind)
        self.selection = open_details(rows, home_window(rows, control), 1, kind, title.id)

    def view(self, **changes):
        options = dict(home_scope=lambda: self.scope,
                       snapshot=self.video.preferences.widget_snapshot, read_list=self.read,
                       grant=self.grant, edition=video.CUT, duration=7200, as_of=video.NOW)
        return saved_movie_progress(self.home, self.selection, self.restart, **dict(options, **changes))

    def during_read(self, change):
        read = self.restart.read
        observed = []

        def observe(*args):
            pause = read(*args)
            change()
            observed.append(pause)
            return pause

        self.restart.read = observe
        self.assertEqual(self.view(), DENIED)
        # Exceptions inside a fixture reader also produce a denial. Prove
        # that the change ran successfully with a genuine pause in hand.
        self.assertEqual(len(observed), 1)
        self.assertIsNotNone(observed[0])

    def test_only_the_checkpoint_projects_progress_and_a_new_stop_replaces_it(self):
        self.assertEqual(self.view(), ProgressView('resume', 'Resume at 2:07 · Local'))
        self.read.assert_called_once_with(self.video.ref)
        self.select(control=201)
        self.assertEqual(self.view(duration=7000), ProgressView('review_media', 'Check edition and duration'))
        self.video.start(position=68)
        self.video.stop()
        later = video.NOW + timedelta(minutes=2)
        self.assertTrue(self.video.save(later))
        self.assertEqual(self.view(as_of=later), ProgressView('resume', 'Resume at 1:08 · Local'))

    def activity(self):
        return Activity(*self.scope, self.video.movie.identity, video.CUT, 7200, LATER, 40, True)

    def test_compare_rewind_without_changing_the_saved_stop_or_fetching_another_list(self):
        probe = Mock(return_value=self.activity())
        self.restart.read = Mock(wraps=self.restart.read)
        before = self.restart._path.read_bytes()
        self.assertEqual(self.view(as_of=LATER, read_trakt=probe), ProgressView('resume', 'Resume at 0:40 · Trakt'))
        self.assertEqual(probe.call_count, 2)
        self.read.assert_called_once_with(self.video.ref)
        self.restart.read.assert_called_once()
        self.assertEqual(self.restart._path.read_bytes(), before)
        self.assertEqual(self.view(), ProgressView('resume', 'Resume at 2:07 · Local'))

    def test_saved_movie_reconciles_observations_before_showing_a_position(self):
        remote = self.activity()
        local = ProgressView('resume', 'Resume at 2:07 · Local')
        conflict = ProgressView('conflict', 'Choose a resume position')
        review = ProgressView('review_media', 'Check edition and duration')
        for item, expected in (
                (None, local),
                (replace(remote, at=video.NOW - timedelta(seconds=1), position=800), local),
                (replace(remote, position=127), ProgressView('resume', 'Resume at 2:07 · Local and Trakt')),
                (replace(remote, at=video.NOW), conflict),
                (replace(remote, at=None), conflict),
                (replace(remote, edition='other'), review),
                (replace(remote, duration=7100), review),
                (replace(remote, position=None, completed=True), ProgressView('completed', 'Completed'))):
            with self.subTest(expected=expected):
                self.assertEqual(self.view(as_of=LATER, read_trakt=lambda: item), expected)

    def test_completed_movie_can_show_a_new_rewatch_without_reviving_retired_position(self):
        case = self.video
        case.start(position=None)
        review = WidgetCompletion(case.menu, exclusive=lambda: True, played_through=lambda *_: True,
                                  unmodified=lambda *_: True, outcome=lambda *_: 'scrobble')
        self.assertEqual(review.report(case.handle), ('recorded', False))
        self.assertEqual(case.handle.sample(7000, 7200)(), video.EventResult.ACCEPTED)
        self.assertEqual(case.handle.callback('onPlayBackEnded')(), video.EventResult.ACCEPTED)
        self.assertEqual(review.report(case.handle, local_stop=case.restart, edition=video.CUT, at=LATER),
                         ('watched', False))
        self.assertTrue(review.local_retired)
        self.restart = case.reopen_checkpoint()
        self.assertEqual(self.view(as_of=LATER), DENIED)
        probe = Mock(return_value=replace(self.activity(), at=video.NOW))
        self.assertEqual(self.view(as_of=LATER, read_trakt=probe), ProgressView('completed', 'Completed'))
        later = LATER + timedelta(minutes=1)
        probe.return_value = replace(self.activity(), at=later)
        self.assertEqual(self.view(as_of=later, read_trakt=probe), ProgressView('resume', 'Resume at 0:40 · Trakt'))
        self.assertIsNone(case.load())

    def test_missing_exact_local_evidence_never_probes_activity(self):
        probe = Mock(return_value=self.activity())
        self.assertEqual(self.view(edition='different', read_trakt=probe), DENIED)
        probe.assert_not_called()

    def test_withdrawn_video_selection_blocks_final_activity_probe(self):
        probe = Mock(return_value=self.activity())
        result = self.video.view
        changes = []

        def guard():
            result['guard']()
            if probe.called and not changes:
                self.video.preferences.save(video.ACCOUNT, [])
                changes.append(True)

        self.assertEqual(self.view(as_of=LATER, read_trakt=probe,
                                   read_list=lambda _: dict(result, guard=guard)), DENIED)
        self.assertEqual(changes, [True])
        probe.assert_called_once_with()

    def test_changed_or_invalid_activity_withdraws_the_label_even_when_local_would_win(self):
        item = replace(self.activity(), at=video.NOW - timedelta(seconds=1))
        for changed in (None, replace(item, position=41), replace(item, verified=1),
                        replace(item, generation=4.0), replace(item, account='synthetic-b'),
                        replace(item, at=video.NOW.replace(tzinfo=None)), TimeoutError()):
            probe = Mock(side_effect=[item, changed])
            self.assertEqual(self.view(read_trakt=probe), DENIED)
            self.assertEqual(probe.call_count, 2)
        failed = Mock(side_effect=TimeoutError())
        self.assertEqual(self.view(read_trakt=failed), DENIED)
        failed.assert_called_once_with()

    def test_wrong_grant_or_card_never_reaches_the_checkpoint(self):
        self.restart.read = Mock()
        for mismatch in (dict(authorized=1), dict(generation=5), dict(identity=dict(kind='movie', trakt_id=11)),
                         dict(fixture='https://media.example/one.mp4')):
            self.assertEqual(self.view(grant=dict(self.grant, **mismatch)), DENIED)
        self.select('show', 201)
        self.assertEqual(self.view(), DENIED)
        self.restart.read.assert_not_called()

    def test_matching_title_cannot_reuse_a_different_file_edition_or_owner(self):
        self.assertEqual(self.view(edition='other'), DENIED)
        self.assertEqual(self.view(grant=dict(self.grant, fixture='/homefx-rehearsal/other.mkv')), DENIED)
        self.video.owner = ('synthetic-b', 4)
        self.assertEqual(self.view(), DENIED)
        self.video.owner = (video.ACCOUNT, 5)
        self.assertEqual(self.view(), DENIED)

    def test_hidden_saved_pin_cannot_be_reopened_by_an_unsaved_edit(self):
        self.home.rows.hide(1)
        self.home.save()
        self.home.rows.pin(1)
        self.select()
        self.assertEqual(self.view(), DENIED)
        self.read.assert_not_called()

    def test_second_movie_page_survives_back_and_rechecks_order_before_read(self):
        prefix = tuple(Title('movie', i, 'Other') for i in range(100, 120))
        extra = Title('movie', 120, 'Last')
        self.pin = replace(self.pin, items=prefix + self.pin.items + (extra,))
        self.video.items[:0] = [dict(type='movie', movie=dict(ids=dict(trakt=t.id), title=t.title))
                                for t in prefix]
        self.video.items.append(dict(type='movie', movie=dict(ids=dict(trakt=120), title='Last')))
        self.home = SavedHome(self.video.path, self.catalogue())
        rows = self.home.rows
        with self.assertRaises(PlaylistError):
            open_details(rows, home_window(rows, 202), 1, 'movie', 10)
        for control in (201, 202):
            window = home_window(rows, control, first=1, count=1, page=2)
            self.selection = open_details(rows, window, 1, 'movie', 10)
            self.assertEqual(self.selection.return_focus(rows), (window, 0, 0))
            self.assertEqual(self.view(), ProgressView('resume', 'Resume at 2:07 · Local'))
        self.assertEqual(self.read.call_count, 2)
        self.video.items[-3:] = reversed(self.video.items[-3:])
        self.read = Mock(wraps=self.video.reopen().widget_list)
        self.restart.read = Mock()
        self.assertEqual(self.view(), DENIED)
        self.restart.read.assert_not_called()

    def test_missing_page_cannot_redirect_to_a_first_page_card(self):
        rows = self.home.rows
        for page in (True, 0, 101, 2.0):
            self.assertEqual(home_window(rows, 202, first=1, count=1, page=page).state, 'invalid')
        self.assertEqual(home_window(rows, 202, page=2).state, 'invalid')
        self.assertEqual(home_window(rows, 202, first=1, count=1, page=2).state, 'selection_lost')

    def test_ordered_movie_page_must_match_before_read(self):
        self.video.items.append(dict(type='movie', movie=dict(ids=dict(trakt=99), title='Extra')))
        self.restart.read = Mock()
        self.assertEqual(self.view(), DENIED)
        self.restart.read.assert_not_called()

    def test_identical_saved_pin_in_a_second_directory_cannot_read_first_profile(self):
        with TemporaryDirectory() as directory:
            self.home = SavedHome(directory, self.catalogue())
            self.home.rows.pin(1)
            self.home.save()
            self.select()
            self.restart.read = Mock()
            self.assertEqual(self.view(), DENIED)
            self.restart.read.assert_not_called()
            self.read.assert_not_called()

    def test_profile_switch_in_final_video_guard_suppresses_position(self):
        result = self.video.view
        original = result['guard']
        self.restart.read = Mock(wraps=self.restart.read)
        calls = []

        def guard():
            original()
            if self.restart.read.called:
                calls.append(True)
                if len(calls) == 2:
                    self.scope = ('synthetic-b', 4)

        self.assertEqual(self.view(read_list=lambda _: dict(result, guard=guard)), DENIED)
        self.assertEqual(len(calls), 2)

    def test_invalid_pure_scope_prevents_private_read(self):
        self.restart.read = Mock()
        self.assertEqual(self.view(home_scope=lambda: (video.ACCOUNT, 4.0)), DENIED)
        self.restart.read.assert_not_called()

    def test_account_change_during_read_clears_the_entire_display(self):
        self.during_read(lambda: setattr(self, 'scope', ('synthetic-b', 4)))

    def test_checkpoint_generation_change_during_read(self):
        self.during_read(lambda: setattr(self.video, 'owner', (video.ACCOUNT, 5)))

    def test_withdrawn_local_grant_during_read(self):
        self.during_read(lambda: self.grant.update(authorized=False))

    def test_initial_profile_probe_cannot_switch_the_requested_file(self):
        self.grant['fixture'] = '/homefx-rehearsal/other.mkv'

        def switch():
            self.grant['fixture'] = video.FILE
            return self.scope

        self.catalog._probe = switch
        self.assertEqual(self.view(), DENIED)
        self.read.assert_not_called()

    def test_video_result_changed_after_read_drops_the_status(self):
        self.read = Mock(return_value=self.video.view)
        self.during_read(lambda: self.video.view['items'].pop(0))

    def test_last_video_guard_can_still_revoke_the_home_pin(self):
        result = self.video.view
        original = result['guard']
        self.restart.read = Mock(wraps=self.restart.read)

        def guard():
            original()
            if self.restart.read.called:
                self.catalog.revoke(1)

        self.assertEqual(self.view(read_list=lambda _: dict(result, guard=guard)), DENIED)
        self.assertFalse(self.catalog._retains(1))

    def test_home_probe_can_invalidate_video_even_when_the_pin_is_unchanged(self):
        result = self.video.view
        original = result['guard']
        self.restart.read = Mock(wraps=self.restart.read)
        disconnected = []

        def disconnect():
            if not disconnected:
                self.video.store.disconnect()
                disconnected.append(True)
            return self.scope

        def guard():
            original()
            if self.restart.read.called:
                self.catalog._probe = disconnect

        self.assertEqual(self.view(read_list=lambda _: dict(result, guard=guard)), DENIED)
        self.assertTrue(disconnected)

    def test_home_unpin_during_read(self):
        self.during_read(lambda: self.home.rows.unpin(1))

    def test_saved_revision_changes_in_another_editor_even_with_identical_pins(self):
        other = SavedHome(self.video.path, self.catalogue())
        self.during_read(other.save)

    def test_video_selection_removed_during_read(self):
        self.during_read(lambda: self.video.preferences.save(video.ACCOUNT, []))

    def test_refresh_during_read_with_matching_identity_invalidates_old_view(self):
        self.pin = replace(self.pin, name='New name')
        self.during_read(lambda: self.home.refresh(self.catalogue()))

    def test_stop_replaced_during_read_discards_the_old_position(self):
        def rewind():
            self.video.start(position=30)
            self.video.stop()
            self.assertTrue(self.video.save(video.NOW + timedelta(seconds=5)))

        self.during_read(rewind)

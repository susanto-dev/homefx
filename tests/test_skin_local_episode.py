"""Reopen a measured Video episode stop on an explicitly selected Home episode."""
from dataclasses import replace
from datetime import timedelta
from unittest import TestCase
from unittest.mock import Mock

import test_local_restart as video
import test_selected_next_ui as series
from tools.episode_origin import EpisodeOrigin
from tools.resume_choice import Activity
from tools.skin_details import open_details
from tools.skin_episodes import SeriesSnapshot, choose_episode
from tools.skin_local_progress import saved_episode_progress
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_progress import ProgressView
from tools.skin_restart import SavedHome
from tools.skin_view import home_window


DENIED = ProgressView('unavailable')


class SavedEpisodeProgressTests(TestCase):
    def setUp(self):
        case = self.video = video.LocalRestartTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        data = series.SelectedNextUITests()
        data.watched = False
        case.intercept = data.series
        route = case.ref, case.view['items'][1]['item_ref'], 1, 'all'
        self.origin = EpisodeOrigin(route, case.library.widget_episodes(*route), 1)
        self.scope = case.owner
        self.pin = Playlist(1, 'Private', video.ACCOUNT, True,
                            (Title('movie', 10, 'Movie'), Title('show', 20, 'Series')))
        home = self.open_home()
        home.rows.pin(1)
        home.save()
        self.save_stop(127, video.NOW)

        self.home = self.open_home()
        self.restart = case.reopen_checkpoint()
        self.restart.read = Mock(wraps=self.restart.read)
        library = case.reopen()
        self.read = Mock(wraps=library.widget_list)
        self.snapshot = SeriesSnapshot(*self.scope, video.NOW, library.series_view(20, now=video.NOW))
        self.series = Mock(return_value=self.snapshot)
        self.grant = dict(authorized=True, generation=4, fixture=video.FILE, identity=self.origin.identity)
        self.select()

    def open_home(self):
        return SavedHome(self.video.path, PlaylistCatalogue(*self.scope, [self.pin], lambda: self.scope))

    def save_stop(self, position, at):
        self.video.start(origin=self.origin, position=position)
        self.video.stop()
        self.assertTrue(self.video.save(at))

    def select(self, control=203, index=1):
        rows = self.home.rows
        self.selection = open_details(rows, home_window(rows, control), 1, 'show', 20)
        self.episode = choose_episode(rows, self.selection, self.series, lambda _: index)
        self.assertIsNotNone(self.episode)

    def view(self, **changes):
        options = dict(episode=self.episode, home_scope=lambda: self.scope,
                       snapshot=self.video.preferences.widget_snapshot, read_list=self.read,
                       grant=self.grant, edition=video.CUT, duration=7200, as_of=video.NOW)
        return saved_episode_progress(self.home, self.selection, self.restart, **dict(options, **changes))

    def test_series_page_filters_before_slicing_and_restores_focus(self):
        prefix = tuple(Title('show', i, 'Other') for i in range(100, 120))
        self.pin = replace(self.pin, items=prefix + self.pin.items)
        self.video.items[:0] = [dict(type='show', show=dict(ids=dict(trakt=t.id), title=t.title))
                                for t in prefix]
        self.home = self.open_home()
        rows = self.home.rows
        for control, index in ((201, 1), (203, 0)):
            window = home_window(rows, control, first=1, count=1, page=2)
            self.selection = open_details(rows, window, 1, 'show', 20)
            self.episode = choose_episode(rows, self.selection, self.series, lambda _: 1)
            self.assertEqual(self.view(), ProgressView('resume', 'S1E2 · Resume at 2:07 · Local'))
            self.assertEqual(self.selection.return_focus(rows), (window, 0, index))
        self.assertEqual(self.read.call_count, 2)

    def test_measured_stop_on_series_and_mixed_cards_then_a_rewind(self):
        self.assertEqual(self.view(), ProgressView('resume', 'S1E2 · Resume at 2:07 · Local'))
        self.read.assert_called_once_with(self.video.ref)
        self.select(control=201)
        self.assertEqual(self.view(duration=7000), ProgressView('review_media', 'S1E2 · Check edition and duration'))
        later = video.NOW + timedelta(minutes=1)
        self.save_stop(68, later)
        self.assertEqual(self.view(as_of=later), ProgressView('resume', 'S1E2 · Resume at 1:08 · Local'))

    def test_compare_only_the_chosen_episode_on_a_mixed_card(self):
        self.select(control=201)
        later = video.NOW + timedelta(minutes=1)
        pause = Activity(*self.scope, self.origin.identity, video.CUT, 7200, later, 40, True)
        probe = Mock(return_value=pause)
        self.assertEqual(self.view(as_of=later, read_trakt=probe),
                         ProgressView('resume', 'S1E2 · Resume at 0:40 · Trakt'))
        self.read.assert_called_once_with(self.video.ref)
        self.restart.read.assert_called_once()
        self.assertEqual(probe.call_count, 2)
        probe.return_value = replace(pause, identity=dict(self.origin.identity, episode=1))
        self.assertEqual(self.view(as_of=later, read_trakt=probe), DENIED)
        probe.return_value = replace(pause, position=None, completed=True)
        self.assertEqual(self.view(as_of=later, read_trakt=probe), ProgressView('completed', 'S1E2 · Completed'))

    def test_correction_during_final_series_read_discards_the_old_suggestion(self):
        later = video.NOW + timedelta(minutes=1)
        pause = Activity(*self.scope, self.origin.identity, video.CUT, 7200, later, 40, True)
        probe = Mock(return_value=pause)

        def correct():
            if probe.called:
                probe.return_value = replace(pause, position=None, completed=True)
            return self.snapshot

        self.series.side_effect = correct
        self.assertEqual(self.view(as_of=later, read_trakt=probe), DENIED)
        self.assertEqual(probe.call_count, 2)
        self.assertTrue(probe.return_value.completed)

    def test_replaced_episode_cannot_project_independent_activity(self):
        probe = Mock(return_value=Activity(*self.scope, self.origin.identity, video.CUT, 7200, video.NOW, 40, True))
        self.snapshot.series[1].update(trakt_id=99, id='trakt:episode:99')
        self.select()
        self.assertEqual(self.view(read_trakt=probe), DENIED)
        self.restart.read.assert_called_once()
        probe.assert_not_called()

    def test_never_infer_an_episode_from_a_grant_or_reuse_another_card_choice(self):
        original = self.episode
        self.select()
        for invalid in (None, self.origin.identity, original):
            self.assertEqual(self.view(episode=invalid), DENIED)
        self.select(index=0)
        self.assertEqual(self.view(), DENIED)
        self.restart.read.assert_not_called()
        self.read.assert_not_called()

    def test_replacement_id_at_same_coordinates_needs_its_own_stop(self):
        self.snapshot.series[1].update(trakt_id=99, id='trakt:episode:99')
        self.assertEqual(self.view(), DENIED)
        self.restart.read.assert_not_called()
        self.select()
        self.assertEqual(self.view(), DENIED)
        self.restart.read.assert_called_once()

    def test_picker_with_later_clock_cannot_make_a_future_episode_visible(self):
        later = video.NOW + timedelta(minutes=1)
        self.snapshot.series[1].update(release_at=later)
        self.series.return_value = replace(self.snapshot, as_of=later)
        self.select()
        self.assertEqual(self.view(), DENIED)
        self.restart.read.assert_not_called()

    def test_changed_series_generation_cannot_read_a_stop(self):
        self.series.return_value = replace(self.snapshot, generation=5)
        self.assertEqual(self.view(), DENIED)
        self.restart.read.assert_not_called()

    def test_changed_video_show_page_cannot_read_a_stop(self):
        self.video.items.append(dict(type='show', show=dict(ids=dict(trakt=99), title='Extra')))
        self.assertEqual(self.view(), DENIED)
        self.restart.read.assert_not_called()

    def test_saved_pin_hidden_in_another_editor(self):
        other = self.open_home()
        other.rows.hide(1)
        other.save()
        self.assertEqual(self.view(), DENIED)
        self.read.assert_not_called()

    def test_final_series_read_can_withdraw_saved_video_access(self):
        withdrawn = []

        def withdraw():
            if self.restart.read.called:
                self.video.preferences.save(video.ACCOUNT, [])
                withdrawn.append(True)
            return self.snapshot

        self.series.side_effect = withdraw
        self.assertEqual(self.view(), DENIED)
        self.restart.read.assert_called_once()
        self.assertTrue(withdrawn)

    def test_last_video_guard_can_change_the_retained_series(self):
        result = self.video.view
        calls = []

        def guard():
            result['guard']()
            if self.restart.read.called:
                calls.append(True)
                if len(calls) == 2:
                    self.snapshot.series[1].update(watched=True, aired_unwatched=False)

        self.assertEqual(self.view(read_list=lambda _: dict(result, guard=guard)), DENIED)
        self.assertEqual(len(calls), 2)

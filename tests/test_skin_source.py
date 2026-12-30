"""Explicit offline Home selection to the local recorder. No real playback."""
from datetime import datetime, timezone
from unittest import TestCase
from unittest.mock import Mock

from test_native_series import row
from tools.skin_details import open_details
from tools.skin_episodes import SeriesSnapshot, choose_episode
from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_source import SkinSource
from tools.skin_view import home_window


MOVIE = dict(kind='movie', trakt_id=8)
EPISODE = dict(kind='episode', show_trakt_id=8, season=2, episode=3)
FILE = '/homefx-rehearsal/one.mkv'
SECOND = '/homefx-rehearsal/two.mp4'


def local(identity, path=FILE):
    return dict(identity=identity.copy(), authorized=True, fixture=path, generation=4)


class SkinSourceTests(TestCase):
    def setUp(self):
        self.scope = ('viewer', 4)
        self.stop = False
        titles = Title('movie', 8, 'Sample'), Title('show', 8, 'Private')
        self.listing = Playlist(5, 'Favorites', 'viewer', True, titles)
        self.catalogue = self.snapshot()
        self.rows = HomeRows(self.catalogue)
        self.rows.pin(5)
        window = home_window(self.rows, 201)
        self.movie = open_details(self.rows, window, 5, 'movie', 8)
        self.show = open_details(self.rows, window, 5, 'show', 8)
        self.source = SkinSource(self.rows, lambda: self.stop)
        self.picker = Mock(return_value=0)

    def snapshot(self):
        return PlaylistCatalogue('viewer', 4, [self.listing], lambda: self.scope)

    def choose(self, **changes):
        args = dict(selection=self.movie, identity=MOVIE.copy(), requested=True,
                    local=[local(MOVIE)], picker=self.picker)
        return self.source.choose(**dict(args, **changes))

    def test_record_only_the_chosen_file_and_wait_for_terminal_callback(self):
        self.assertEqual(self.choose(requested=1), 'ignored')
        self.picker.assert_not_called()
        self.picker.return_value = 1
        self.assertEqual(self.choose(local=[local(MOVIE), local(MOVIE, SECOND)]), 'accepted')
        self.picker.assert_called_once_with((('local', 'local', 0), ('local', 'local', 1)), (), False)
        callbacks = self.source.local_callbacks
        self.assertEqual(self.choose(), 'busy')
        self.assertEqual(self.source.recorded, (SECOND,))
        callbacks.callback('onPlayBackStopped')()
        self.picker.return_value = 0
        self.assertEqual(self.choose(), 'accepted')
        self.assertIsNot(self.source.local_callbacks, callbacks)
        self.assertEqual(self.source.recorded, (SECOND, FILE))

    def test_no_picker_for_implied_episode_unrelated_title_or_unverified_file(self):
        for change in (dict(selection=self.show), dict(selection=self.show, identity=EPISODE, local=[local(EPISODE)]),
                       dict(identity=dict(MOVIE, trakt_id=9)), dict(local=[local(EPISODE)]),
                       dict(local=[dict(local(MOVIE), authorized=1)]), dict(local=[dict(local(MOVIE), generation=5)]),
                       dict(local=[local(MOVIE, 'https://media.example/movie.mp4')]), dict(local=[])):
            self.assertNotEqual(self.choose(**change), 'accepted')
        self.picker.assert_not_called()
        self.assertEqual(self.source.recorded, ())

    def test_back_and_invalid_choices_have_no_fallback_even_with_one_source(self):
        for answer in (-1, False, 'search', None, 1):
            self.picker.return_value = answer
            self.assertNotEqual(self.choose(), 'accepted')
        self.assertEqual(self.source.recorded, ())

    def test_revoke_inside_picker_retires_the_choice(self):
        def revoke(*_):
            self.catalogue.revoke(5)
            return 0

        self.assertNotEqual(self.choose(picker=revoke), 'accepted')
        self.assertEqual(self.source.recorded, ())

    def test_same_generation_profile_switch_inside_picker_never_records(self):
        def swap(*_):
            self.scope = ('other', 4)
            return 0

        self.assertNotEqual(self.choose(picker=swap), 'accepted')
        self.assertEqual(self.source.recorded, ())

    def test_reentry_cancellation_mutation_and_refresh_cannot_dispatch(self):
        nested = []
        fixtures = [local(MOVIE)]

        def interrupt(*_):
            nested.append(self.choose())
            self.stop = True
            return 0

        def withdraw(*_):
            fixtures[0]['authorized'] = False
            return 0

        def refresh(*_):
            self.rows.refresh(self.snapshot())
            return 0

        self.assertEqual(self.choose(picker=interrupt), 'cancelled')
        self.assertEqual(nested, ['busy'])
        self.stop = False
        self.assertNotEqual(self.choose(local=fixtures, picker=withdraw), 'accepted')
        self.assertNotEqual(self.choose(picker=refresh), 'accepted')
        self.assertEqual(self.source.recorded, ())

    def test_only_explicit_current_episode_can_reach_the_local_recorder(self):
        series = [row(EPISODE, False, 44)]
        view = SeriesSnapshot('viewer', 4, datetime(2026, 12, 1, tzinfo=timezone.utc), series)
        choice = choose_episode(self.rows, self.show, lambda: view, lambda _: 0)
        self.assertIsNotNone(choice)
        args = dict(selection=self.show, identity=choice, local=[local(EPISODE)])

        def replace_episode(*_):
            series[0]['trakt_id'] = 45
            return 0

        self.assertNotEqual(self.choose(**args, picker=replace_episode), 'accepted')
        self.assertEqual(self.source.recorded, ())
        read = Mock(return_value=view)
        args['identity'] = choose_episode(self.rows, self.show, read, lambda _: 0)
        read.reset_mock()
        self.assertEqual(self.choose(**args), 'accepted')
        self.assertLessEqual(read.call_count, 4)
        self.assertEqual(self.source.recorded, (FILE,))

    def test_episode_withdrawal_at_recorder_is_uncertain_without_replay(self):
        series = [row(EPISODE, False, 44)]
        view = SeriesSnapshot('viewer', 4, datetime(2026, 12, 1, tzinfo=timezone.utc), series)
        read = Mock(return_value=view)
        choice = choose_episode(self.rows, self.show, read, lambda _: 0)
        withdrawn = SeriesSnapshot('viewer', 4, view.as_of, [])
        read.side_effect = [view, view, view, withdrawn]
        self.assertEqual(self.choose(selection=self.show, identity=choice, local=[local(EPISODE)]),
                         'start_uncertain')
        self.assertEqual(self.source.recorded, ())
        self.assertEqual(self.choose(), 'busy')

    def test_final_shutdown_poll_cannot_replace_episode_before_picker_or_recorder(self):
        for boundary in (2, 4):
            with self.subTest(boundary=boundary):
                view = SeriesSnapshot('viewer', 4, datetime(2026, 12, 1, tzinfo=timezone.utc),
                                      [row(EPISODE, False, 44)])
                read = Mock(return_value=view)
                choice = choose_episode(self.rows, self.show, read, lambda _: 0)
                read.reset_mock()
                self.picker.reset_mock()

                def poll():
                    if read.call_count == boundary:
                        view.series[0]['trakt_id'] = 45
                    return False

                self.source = SkinSource(self.rows, poll)
                result = self.choose(selection=self.show, identity=choice, local=[local(EPISODE)])
                self.assertNotEqual(result, 'accepted')
                self.assertEqual(self.picker.call_count, int(boundary == 4))
                self.assertEqual(read.call_count, boundary)
                self.assertEqual(self.source.recorded, ())

    def test_cancel_during_episode_read_before_menu_or_record(self):
        for stop_at in (2, 4):
            with self.subTest(stop_at=stop_at):
                self.stop = False
                self.picker.reset_mock()
                view = SeriesSnapshot('viewer', 4, datetime(2026, 12, 1, tzinfo=timezone.utc),
                                      [row(EPISODE, False, 44)])
                calls = 0

                def read():
                    nonlocal calls
                    calls += 1
                    if armed and calls == stop_at:
                        self.stop = True
                    return view

                armed = False
                choice = choose_episode(self.rows, self.show, read, lambda _: 0)
                armed = True
                calls = 0
                self.stop = False
                result = self.choose(selection=self.show, identity=choice, local=[local(EPISODE)])
                self.assertNotEqual(result, 'accepted')
                self.assertTrue(self.stop)
                self.assertEqual(self.picker.call_count, int(stop_at == 4))
                self.assertEqual(self.source.recorded, ())

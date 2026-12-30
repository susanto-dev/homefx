"""Private synthetic stops must remain exact across recorder replacement."""
from datetime import timedelta
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

import test_trakt_episode_filter as episodes
from test_widget_resume import ACCOUNT, FILE, NOW
from tools.episode_origin import EpisodeOrigin
from tools.list_origin import ListOrigin
from tools.local_restart import LocalRestart
from tools.native_playback import EventResult
from tools.resume_choice import Activity
from tools.widget_source import WidgetSource
from widget_fixtures import WidgetDirectoryFixture


CUT = 'synthetic-edition'


class LocalRestartTests(WidgetDirectoryFixture, TestCase):
    def setUp(self):
        super().setUp()
        root = TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.path = Path(root.name)
        self.owner = (ACCOUNT, 4)
        self.restart = self.reopen_checkpoint()
        self.ref = self.library.widget_sources()['items'][0]['ref']
        self.view = self.library.widget_list(self.ref)
        self.movie = ListOrigin(self.ref, self.view, 0)
        self.calls.clear()

    def reopen_checkpoint(self):
        return LocalRestart(self.path, lambda: self.owner)

    def start(self, *, origin=None, fixture=FILE, position=2700):
        self.generation = 4
        self.menu = WidgetSource(4, lambda: False, lambda: self.generation, account=ACCOUNT)

        def read(title):
            return [dict(identity=title, fixture=fixture, authorized=True, generation=4)]

        local = fixture.startswith('/')
        self.assertEqual(self.menu.discover(origin or self.movie, requested=True, local=read, supplied=read,
                         cloud=self.fail, scope='local' if local else 'supplied', picker=lambda *_: 0), 'accepted')
        self.handle = self.menu.local_callbacks if local else self.menu.media_callbacks
        self.assertEqual(self.handle.callback('onAVStarted')(), EventResult.ACCEPTED)
        if position is not None:
            self.assertEqual(self.handle.sample(position, 7200)(), EventResult.ACCEPTED)

    def stop(self):
        self.assertEqual(self.handle.callback('onPlayBackStopped')(), EventResult.ACCEPTED)

    def save(self, at=NOW):
        return self.restart.save(self.menu, self.handle, edition=CUT, at=at)

    def load(self, **changes):
        opts = dict(account=ACCOUNT, generation=4, identity=self.movie.identity, fixture=FILE, edition=CUT)
        return self.reopen_checkpoint().read(**dict(opts, **changes))

    def test_only_complete_tagged_stop_reopens_exact_activity_without_raw_fields(self):
        self.start()
        stop = self.handle.callback('onPlayBackStopped')
        self.assertFalse(self.save())
        self.assertEqual(stop(), EventResult.ACCEPTED)
        self.assertTrue(self.save())
        self.assertTrue(self.save())
        self.assertEqual(self.load(), Activity(ACCOUNT, 4, self.movie.identity, CUT, 7200, NOW, 2700, True))
        for file in self.path.iterdir():
            for value in (ACCOUNT, FILE, CUT, 'trakt_id', 'movie'):
                self.assertNotIn(value.encode(), file.read_bytes())
        self.assertEqual(self.calls, [])

    def test_mismatch_never_returns_another_title_file_or_edition(self):
        self.start()
        self.stop()
        self.assertTrue(self.save())
        for change in (dict(account='another'), dict(generation=5), dict(generation=True),
                       dict(identity=dict(kind='movie', trakt_id=99)), dict(fixture='/homefx-rehearsal/b.mkv'),
                       dict(edition='other'), dict(episode_id=10), dict(fixture='https://media.example/one.mkv')):
            self.assertIsNone(self.load(**change))

    def test_episode_id_replacement_at_identical_coordinates_is_not_a_match(self):
        data = episodes.EpisodeFilterTests()
        self.addCleanup(data.doCleanups)
        data.setUp()
        ref = data.ref, data.item, 1, 'aired_unwatched'
        origin = EpisodeOrigin(ref, data.library.widget_episodes(*ref), 0)
        ident = origin._item[-1]
        self.start(position=120)
        self.stop()
        self.assertTrue(self.save())
        self.start(origin=origin)
        self.stop()
        self.assertTrue(self.save())
        self.assertEqual(self.load().position, 120)
        self.assertIsNone(self.load(identity=origin.identity))
        self.assertIsNone(self.load(identity=origin.identity, episode_id=ident + 1))
        self.assertEqual(self.load(identity=origin.identity, episode_id=ident).position, 2700)

    def test_end_empty_or_full_sample_and_nonlocal_recordings_have_no_stop_checkpoint(self):
        self.start()
        self.assertEqual(self.handle.callback('onPlayBackEnded')(), EventResult.ACCEPTED)
        self.assertFalse(self.save())
        for options in (dict(position=None), dict(position=0), dict(position=7200),
                        dict(fixture='https://media.example/one.mkv')):
            self.start(**options)
            self.stop()
            self.assertFalse(self.save())
        self.assertIsNone(self.load())

    def test_equal_timestamp_conflict_or_older_save_cannot_replace_current_stop(self):
        self.start()
        self.stop()
        self.assertTrue(self.save())
        self.start(position=1500)
        self.stop()
        self.assertFalse(self.save())
        self.assertFalse(self.save(NOW - timedelta(seconds=1)))
        self.assertFalse(self.save(NOW.replace(tzinfo=None)))
        self.assertEqual(self.load().position, 2700)
        self.assertTrue(self.save(NOW + timedelta(seconds=1)))
        self.assertEqual(self.load().position, 1500)

    def test_changed_profile_cannot_read_or_replace_another_checkpoint(self):
        self.start()
        self.stop()
        self.assertTrue(self.save())
        self.owner = ('synthetic-b', 4)
        self.assertIsNone(self.load(account='synthetic-b'))
        self.assertFalse(self.save(NOW + timedelta(seconds=2)))
        self.owner = (ACCOUNT, 4)
        self.assertEqual(self.load().at, NOW)

    def test_reentrant_view_probe_cannot_reopen_or_rewrite_the_same_checkpoint(self):
        self.start()
        self.stop()
        self.assertTrue(self.save())
        self.start(position=3000)
        self.stop()
        guard = self.movie._guard
        nested = []

        def enter():
            nested.append(self.save())
            nested.append(self.restart.read(ACCOUNT, 4, self.movie.identity, FILE, CUT))
            return guard()

        self.movie._guard = enter
        self.assertTrue(self.save(NOW + timedelta(seconds=1)))
        self.assertEqual(nested, [False, None, False, None])
        self.assertEqual(self.load().position, 3000)

    def test_generation_switch_in_last_row_guard_keeps_previous_stop(self):
        self.start()
        self.stop()
        self.assertTrue(self.save())
        self.start(position=3200)
        self.stop()
        guard = self.movie._guard
        checks = []

        def switch():
            checks.append(True)
            if len(checks) == 2:
                self.generation = 5
            return guard()

        self.movie._guard = switch
        self.assertFalse(self.save(NOW + timedelta(seconds=1)))
        self.assertEqual(self.generation, 5)
        self.assertEqual(self.load().position, 2700)

    def test_cancellation_in_last_row_guard_vetoes_save(self):
        self.start()
        self.stop()
        guard = self.movie._guard
        checks = []

        def observe():
            checks.append(True)
            return guard()

        self.movie._guard = observe
        self.menu._cancelled = lambda: len(checks) >= 2
        self.assertFalse(self.save())
        self.assertTrue(self.menu._cancelled())
        self.assertIsNone(self.load())

    def test_withdrawn_list_cannot_overwrite_previous_stop_during_owner_check(self):
        self.start()
        self.stop()
        self.assertTrue(self.save())
        self.start(position=3100)
        self.stop()

        def withdraw():
            self.preferences.save(ACCOUNT, [])
            return 4

        self.menu._current = withdraw
        self.assertFalse(self.save(NOW + timedelta(seconds=1)))
        self.assertFalse(self.movie.valid())
        self.assertEqual(self.load().position, 2700)
        self.assertEqual(self.calls, [])

    def test_lost_access_in_final_view_probe_prevents_replacement(self):
        self.start()
        self.stop()
        guard = self.movie._guard

        def switch():
            self.owner = ('synthetic-b', 4)
            return guard()

        self.movie._guard = switch
        self.assertFalse(self.save())
        self.owner = (ACCOUNT, 4)
        self.assertIsNone(self.load())

    def test_late_callback_file_change_or_consumed_return_binding_vetoes_stop(self):
        self.start()
        self.stop()
        self.handle.callback('onPlayBackPaused')
        self.assertFalse(self.save())
        self.start()
        self.stop()
        self.menu._local.items[-1] = '/homefx-rehearsal/replacement.mkv'
        self.assertFalse(self.save())
        self.start()
        self.stop()
        self.menu.take_focus(self.handle, self.ref, self.view)
        self.assertFalse(self.save())

    def test_independent_title_clocks_and_rewind_survive_interleaved_recorders(self):
        self.items.insert(1, {'type': 'movie', 'movie': {'ids': {'trakt': 11}, 'title': 'Other'}})
        other = ListOrigin(self.ref, self.reopen().widget_list(self.ref), 1)
        self.start()
        self.stop()
        self.assertTrue(self.save())
        first = self.restart
        self.restart = self.reopen_checkpoint()
        self.start(origin=other, position=1200)
        self.stop()
        self.assertTrue(self.save(NOW - timedelta(minutes=2)))
        self.restart = first
        self.start(position=100)
        self.stop()
        self.assertTrue(self.save(NOW + timedelta(minutes=1)))
        self.assertEqual(self.load().position, 100)
        self.assertEqual(self.load(identity=other.identity).position, 1200)
        self.owner = ('synthetic-b', 4)
        self.assertIsNone(self.load(account=self.owner[0], identity=other.identity))
        self.owner = (ACCOUNT, 4)
        self.assertEqual(self.load(identity=other.identity).position, 1200)

    def test_single_slot_upgrade_keeps_exact_match_and_rejects_delayed_stop(self):
        self.start()
        self.stop()
        self.assertTrue(self.save())
        path = self.restart._path
        legacy = json.loads(path.read_text())[1][0][1]
        path.write_text(json.dumps(legacy))
        self.assertEqual(self.load().position, 2700)
        self.assertIsNone(self.load(edition='other'))
        self.assertFalse(self.save(NOW - timedelta(minutes=1)))
        self.assertEqual(json.loads(path.read_text()), legacy)
        self.assertTrue(self.save())
        self.assertEqual(self.load().position, 2700)
        self.assertEqual(json.loads(path.read_text())[0], 'v2')

    def test_full_private_profile_preserves_all_titles_and_allows_a_rewind(self):
        self.items[1:] = [{'type': 'movie', 'movie': {'ids': {'trakt': 11 + i}, 'title': f'Movie {i}'}}
                          for i in range(32)]
        view = self.reopen().widget_list(self.ref)
        movies = [ListOrigin(self.ref, view, i) for i in range(33)]
        for i, movie in enumerate(movies):
            self.start(origin=movie, position=100 + i)
            self.stop()
            self.assertEqual(self.save(), i < 32)
        self.assertIsNone(self.load(identity=movies[-1].identity))
        self.start(origin=movies[0], position=40)
        self.stop()
        self.assertTrue(self.save(NOW + timedelta(minutes=1)))
        self.assertEqual(self.load().position, 40)
        for i in range(1, 32):
            self.assertEqual(self.load(identity=movies[i].identity).position, 100 + i)

    def test_lost_entry_cannot_silently_erase_another_pause(self):
        self.start()
        self.stop()
        self.assertTrue(self.save())
        path = self.restart._path
        data = json.loads(path.read_text())
        data[1].clear()
        path.write_text(json.dumps(data))
        self.assertIsNone(self.load())
        self.assertFalse(self.save(NOW + timedelta(minutes=1)))

    def test_damage_to_sample_or_missing_file_cannot_be_silently_replaced(self):
        self.start()
        self.stop()
        self.assertTrue(self.save())
        path = self.restart._path
        row = json.loads(path.read_text())
        row[1][0][1][5] += 1
        path.write_text(json.dumps(row))
        self.assertIsNone(self.load())
        self.assertFalse(self.save(NOW + timedelta(seconds=1)))
        path.unlink()
        self.assertIsNone(self.load())
        self.assertFalse(self.save(NOW + timedelta(seconds=1)))

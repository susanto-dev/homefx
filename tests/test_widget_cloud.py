"""Saved Video items can rehearse one existing synthetic download without resolution."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock

import test_trakt_episode_filter as episodes
from test_debrid_readiness import ACCOUNT, DebridFixture, download_page
from widget_fixtures import WidgetDirectoryFixture
from tools.cloud_handoff import CloudFixture
from tools.direct_restart import DirectRestart
from tools.episode_origin import EpisodeOrigin
from tools.list_origin import ListOrigin
from tools.native_playback import EventResult
from tools.source_grants import FixtureRecorder
from tools.widget_source import WidgetSource


class _Movie(WidgetDirectoryFixture, TestCase):
    pass


class WidgetCloudTests(DebridFixture, TestCase):
    def setUp(self):
        super().setUp()
        self.data = _Movie()
        self.addCleanup(self.data.doCleanups)
        self.data.setUp()
        self.ref = self.data.library.widget_sources()['items'][0]['ref']
        self.movie = ListOrigin(self.ref, self.data.library.widget_list(self.ref), 0)
        self.data.calls.clear()
        profile = TemporaryDirectory()
        self.addCleanup(profile.cleanup)
        self.session = self.open().session
        self.provider = DirectRestart(Path(profile.name), self.session)
        self.generation = self.initial.generation
        self.owner = object()
        self.rights = Mock(return_value=True)
        self.cloud = CloudFixture(FixtureRecorder(), self.owner, lambda: self.owner, self.rights)
        self.source = self.build(self.provider, self.cloud)
        self.confirm = Mock(return_value=(True, True))
        self.before = len(self.network.sockets)

    def build(self, provider, fixture):
        return WidgetSource(self.generation, lambda: False, lambda: self.generation,
                            provider=provider, cloud_fixture=fixture)

    def tearDown(self):
        for sock in self.network.sockets[self.before:]:
            self.assertTrue(b''.join(sock.sent).startswith(b'GET /rest/1.0/'))
        self.assertEqual((self.source.recorded, self.source.media_recorded), ((), ()))
        self.assertIsNone(self.cloud.player.confirm)
        super().tearDown()

    def discover(self, origin=None, *, scope='cloud', **kwargs):
        def existing(title):
            self.row = dict(identity=title, fixture='cloud:42', authorized=True, generation=self.generation)
            return [self.row]

        options = dict(local=self.fail, supplied=self.fail, cloud=self.fail, picker=lambda *_: 0,
                       confirm_cloud=self.confirm, requested=True)
        options[scope] = existing
        options.update(kwargs)
        return self.source.discover(origin or self.movie, scope=scope, **options)

    def load(self):
        self.network.responses.extend([ACCOUNT, download_page([1, 42], 2), download_page([42, 1], 2)])

    def test_movie_reordered_focus_waits_for_matching_terminal_delivery(self):
        self.load()
        self.assertEqual(self.discover(), 'accepted')
        self.confirm.assert_called_once_with(self.movie.identity, 'cloud:42', 100)
        self.assertEqual(self.source.cloud_recorded, ('https://cdn.example/private/42',))
        self.assertEqual(self.data.calls, [])
        handle = self.source.cloud_callbacks
        guard = self.movie._guard
        self.movie._guard = Mock(wraps=guard)
        handle.callback('onAVStarted')()
        stop = handle.callback('onPlayBackStopped')
        self.data.items.reverse()
        fresh = self.data.reopen().widget_list(self.ref)
        self.assertIsNone(self.source.take_focus(handle, self.ref, fresh))
        self.assertEqual(self.discover(), 'busy')
        stop()
        self.movie._guard.assert_not_called()
        self.assertEqual(self.source.take_focus(handle, self.ref, fresh), 1)
        self.assertIsNone(self.source.take_focus(handle, self.ref, fresh))
        self.assertEqual(self.provider.recovery(), 'idle')

    def test_supplied_episode_reference_follows_changed_progress(self):
        self.load()
        data = episodes.EpisodeFilterTests()
        self.addCleanup(data.doCleanups)
        data.setUp()
        route = data.ref, data.item, 1, 'aired_unwatched'
        origin = EpisodeOrigin(route, data.library.widget_episodes(*route), 0)
        self.assertEqual(self.discover(origin, scope='supplied'), 'accepted')
        self.confirm.assert_called_once_with(origin.identity, 'cloud:42', 100)
        handle = self.source.cloud_callbacks
        handle.callback('onAVStarted')()
        handle.callback('onPlayBackEnded')()
        data.pauses.clear()
        data.library.clear()
        fresh = data.library.widget_episodes(*route)
        index = self.source.take_focus(handle, route, fresh)
        self.assertIn(index, range(1, len(fresh['items'])))
        self.assertEqual(fresh['items'][index]['episode'], 3)

    def test_access_loss_between_download_pages_stops_traversal(self):
        self.network.responses.extend([ACCOUNT, download_page(range(1, 101), 101)])
        request = self.session._api

        def revoke(*args):
            result = request(*args)
            if len(self.network.calls) - self.before == 2:
                self.data.reopen().select_lists([])
            return result

        self.session._api = revoke
        self.assertNotEqual(self.discover(), 'accepted')
        self.assertEqual(len(self.network.calls) - self.before, 2)
        self.confirm.assert_not_called()
        self.assertEqual(self.source.cloud_recorded, ())

    def test_replaced_movie_in_cloud_dialog_stops_before_readback(self):
        self.network.responses.extend([ACCOUNT, download_page([1, 42], 2)])

        def replace(metadata, *_):
            metadata['trakt_id'] += 1
            return True, True

        self.confirm.side_effect = replace
        self.assertNotEqual(self.discover(), 'accepted')
        self.confirm.assert_called_once()
        self.assertEqual(len(self.network.calls) - self.before, 2)
        self.assertIsNone(self.source.cloud_callbacks)
        self.assertEqual(self.source.cloud_recorded, ())

    def test_confirmation_grant_loss_blocks_readback_and_reentry(self):
        self.network.responses.extend([ACCOUNT, download_page([42], 1)])
        nested = []

        def revoke(*args):
            nested.append(self.discover())
            self.row['authorized'] = False
            return True, True

        self.confirm.side_effect = revoke
        self.assertNotEqual(self.discover(), 'accepted')
        self.assertEqual(nested, ['busy'])
        self.assertEqual(len(self.network.calls) - self.before, 2)
        self.confirm.assert_called_once()
        self.assertEqual(self.source.cloud_recorded, ())

    def test_last_readiness_probe_can_withdraw_rights_despite_recorder_mutation(self):
        self.load()
        status = self.provider.status

        def withdraw():
            if len(self.network.calls) - self.before == 3:
                self.rights.return_value = False
            return status()

        self.provider.status = withdraw
        self.cloud.player.confirm = lambda: True
        try:
            self.assertEqual(self.discover(), 'start_uncertain')
            self.assertEqual(self.source.cloud_recorded, ())
        finally:
            self.cloud.player.confirm = None

    def test_last_authorization_cannot_switch_video_account_before_recording(self):
        self.load()

        def switch(*_):
            if self.source.cloud_callbacks is not None and self.source._preparing is None:
                self.source._account = 'synthetic-b'
            return True

        self.rights.side_effect = switch
        self.assertNotEqual(self.discover(), 'accepted')
        self.assertEqual(self.source._account, 'synthetic-b')
        self.assertEqual(self.source.cloud_recorded, ())

    def test_last_authorization_cannot_transfer_recording(self):
        self.load()
        original = self.source._sink

        def switch(*_):
            if self.source.cloud_callbacks is not None and self.source._preparing is None:
                self.source._sink = FixtureRecorder()
            return True

        self.rights.side_effect = switch
        self.assertNotEqual(self.discover(), 'accepted')
        self.assertIsNot(original, self.source._sink)
        self.assertEqual(original.items, [])
        self.assertIsNone(original.confirm)
        self.assertEqual(self.source.cloud_recorded, ())

    def test_owner_change_after_stop_prevents_focus(self):
        self.load()
        self.assertEqual(self.discover(), 'accepted')
        handle = self.source.cloud_callbacks
        handle.callback('onAVStarted')()
        handle.callback('onPlayBackEnded')()
        self.owner = object()
        fresh = self.data.reopen().widget_list(self.ref)
        self.assertIsNone(self.source.take_focus(handle, self.ref, fresh))

    def test_cloud_requires_exact_offline_dependencies_and_explicit_confirmation(self):
        other = CloudFixture(Mock(), self.owner, lambda: self.owner, self.rights)
        for provider, fixture in ((None, self.cloud), (self.provider, None),
                                  (self.session, self.cloud), (self.provider, other)):
            with self.assertRaises(ValueError):
                self.build(provider, fixture)
        self.assertNotEqual(self.discover(confirm_cloud=None), 'accepted')
        self.assertEqual(len(self.network.sockets), self.before)
        self.assertEqual(self.source.cloud_recorded, ())

    def test_last_provider_clock_can_withdraw_movie_after_readiness(self):
        self.check_final_withdrawal()
        self.assertFalse(self.movie.valid())

    def test_final_movie_probe_cannot_record_after_provider_disconnect(self):
        self.check_final_withdrawal(self.session.disconnect)
        self.assertEqual(self.snapshot().state, 'disconnected')

    def test_final_movie_probe_cannot_retire_its_own_guard_and_record(self):
        self.check_final_withdrawal(lambda: setattr(self.movie, '_guard', None))
        self.assertFalse(self.movie.valid())

    def test_final_movie_probe_cannot_change_the_video_generation_and_record(self):
        def change():
            self.generation += 1

        self.check_final_withdrawal(change)
        self.assertNotEqual(self.generation, self.initial.generation)

    def test_last_membership_read_cannot_change_the_video_generation_and_record(self):
        calls = 0

        def change():
            nonlocal calls
            calls += 1
            if calls == 2:
                self.generation += 1

        self.check_final_withdrawal(change)
        self.assertNotEqual(self.generation, self.initial.generation)

    def test_video_owner_can_withdraw_saved_row_after_provider_check(self):
        armed = False

        def arm():
            nonlocal armed
            armed = True

        def current_video():
            nonlocal armed
            if armed:
                armed = False
                self.data.reopen().select_lists([])
            return self.generation

        self.source._current = current_video
        self.check_final_withdrawal(during_provider=arm)
        self.assertFalse(self.movie.valid())

    def check_final_withdrawal(self, during_view=None, *, during_provider=None):
        self.load()
        current = self.provider.current_generation
        recover = self.provider.recovery
        ready = False

        def recovery(**kwargs):
            nonlocal ready
            result = recover(**kwargs)
            ready = self.source.cloud_callbacks is not None and self.source._preparing is None
            return result

        def withdraw():
            result = current()
            if ready:
                if during_provider is not None:
                    during_provider()
                elif during_view is not None:
                    guard = self.movie._guard

                    def leave():
                        during_view()
                        return guard()

                    self.movie._guard = leave
                else:
                    self.data.reopen().select_lists([])
            return result

        self.provider.recovery = recovery
        self.provider.current_generation = withdraw
        self.assertEqual(self.discover(), 'start_uncertain')
        self.assertEqual(self.source.cloud_recorded, ())
        self.assertEqual(len(self.network.calls) - self.before, 3)

    def test_final_provider_status_can_withdraw_the_saved_video_selection(self):
        self.load()
        status = self.provider.status

        def withdraw():
            if len(self.network.calls) - self.before == 3:
                self.data.reopen().select_lists([])
            return status()

        self.provider.status = withdraw
        self.assertEqual(self.discover(), 'start_uncertain')
        self.assertFalse(self.movie.valid())
        self.assertEqual(self.source.cloud_recorded, ())
        self.assertEqual(len(self.network.calls) - self.before, 3)

    def test_error_at_cloud_recorder_guard_prevents_dispatch_without_new_reads(self):
        guard = self.movie._guard
        for deliver in (False, True):
            with self.subTest(deliver=deliver):
                self.cloud = CloudFixture(FixtureRecorder(), self.owner, lambda: self.owner, self.rights)
                self.source = self.build(self.provider, self.cloud)
                self.load()
                events = []
                before = len(self.network.calls)

                def fail():
                    guard()
                    handle = self.source.cloud_callbacks
                    # Preparation also polls this view. Wait for the recorder.
                    if self.source._preparing is None and handle is not None and not events:
                        event = handle.callback('onPlayBackError')
                        events.append(event() if deliver else handle.terminal_captured)

                self.movie._guard = fail
                status = self.discover()
                self.assertEqual(events, [EventResult.ACCEPTED if deliver else True])
                self.assertEqual(self.source.cloud_recorded, ())
                self.assertNotEqual(status, 'accepted')
                self.assertEqual(len(self.network.calls) - before, 3)
                self.assertEqual(self.provider.recovery(), 'idle')
        self.assertEqual(self.data.calls, [])

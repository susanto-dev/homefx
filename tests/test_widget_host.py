"""A supported synthetic link needs a separate, exact-view recording action."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock

import test_trakt_episode_filter as episodes
from test_debrid_readiness import ACCOUNT, DebridFixture
from test_direct_journey import RESOLVED, SOURCE
from test_direct_readiness_journey import YES
from test_widget_cloud import _Movie
from tools.cloud_handoff import CloudFixture
from tools.direct_restart import DirectRestart
from tools.episode_origin import EpisodeOrigin
from tools.list_origin import ListOrigin
from tools.source_grants import FixtureRecorder
from tools.widget_source import WidgetSource


class WidgetHostTests(DebridFixture, TestCase):
    def setUp(self):
        super().setUp()
        self.data = _Movie()
        self.addCleanup(self.data.doCleanups)
        self.data.setUp()
        self.ref = self.data.library.widget_sources()['items'][0]['ref']
        self.view = self.data.library.widget_list(self.ref)
        self.movie = ListOrigin(self.ref, self.view, 0)
        self.data.calls.clear()
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.session = self.open().session
        self.provider = DirectRestart(Path(folder.name), self.session)
        self.owner = object()
        self.cancelled = False
        self.cloud = CloudFixture(FixtureRecorder(), self.owner, lambda: self.owner, self.fail)
        self.source = WidgetSource(self.initial.generation, lambda: self.cancelled,
                                   lambda: self.initial.generation, provider=self.provider, cloud_fixture=self.cloud)
        self.confirm = Mock(return_value=YES.copy())
        self.before = len(self.network.sockets)

    def requests(self):
        return [b' '.join(b''.join(sock.sent).split()[:2]) for sock in self.network.sockets[self.before:]]

    def tearDown(self):
        self.assertEqual((self.source.recorded, self.source.media_recorded, self.source.cloud_recorded),
                         ((), (), ()))
        super().tearDown()

    def choose(self, origin=None, picker=lambda *_: 0, **changes):
        def supplied(title):
            self.row = dict(identity=title, fixture=SOURCE, authorized=True, generation=self.initial.generation)
            return [self.row]

        options = dict(requested=True, scope='supplied', picker=picker, local=self.fail, cloud=self.fail,
                       supplied=supplied, confirm_host=self.confirm)
        return self.source.discover(origin or self.movie, **dict(options, **changes))

    def prepare(self, origin=None):
        self.network.responses.append(ACCOUNT)
        self.assertEqual(self.choose(origin), 'ready')
        self.assertIsNotNone(self.source.host_ticket)
        return self.source.host_ticket

    def play(self, ticket, origin=None):
        return self.source.play_host(ticket, origin or self.movie, requested=True)

    def test_movie_requires_separate_action_and_records_only_title_until_tagged_stop(self):
        ticket = self.prepare()
        self.confirm.assert_called_once_with(self.movie.identity)
        self.assertEqual(self.requests(), [b'GET /rest/1.0/user'])
        self.assertEqual(self.source.host_recorded, ())
        self.assertEqual(self.source.play_host(ticket, self.movie, requested=1), 'ignored')
        self.network.responses.append(RESOLVED)
        self.assertEqual(self.play(ticket), 'accepted')
        self.assertIsNone(self.source.host_ticket)
        self.assertEqual(self.play(ticket), 'unavailable')
        self.assertEqual(self.source.host_recorded, (self.movie.identity,))
        self.source.host_recorded[0].clear()
        self.assertEqual(self.source.host_recorded, (self.movie.identity,))
        self.assertEqual(self.data.calls, [])
        handle = self.source.host_callbacks
        handle.callback('onAVStarted')()
        stop = handle.callback('onPlayBackStopped')
        self.assertEqual(self.choose(), 'busy')
        self.assertIsNone(self.source.take_focus(handle, self.ref, self.view))
        stop()
        self.data.items.reverse()
        fresh = self.data.reopen().widget_list(self.ref)
        self.assertEqual(self.source.take_focus(handle, self.ref, fresh), 1)
        self.assertIsNone(self.source.take_focus(handle, self.ref, fresh))
        self.assertEqual(self.requests(), [b'GET /rest/1.0/user', b'POST /rest/1.0/unrestrict/link'])

    def test_episode_action_binds_exact_origin_even_for_identical_views(self):
        data = episodes.EpisodeFilterTests()
        self.addCleanup(data.doCleanups)
        data.setUp()
        route = data.ref, data.item, 1, 'aired_unwatched'
        view = data.library.widget_episodes(*route)
        first, second = EpisodeOrigin(route, view, 0), EpisodeOrigin(route, view, 0)
        ticket = self.prepare(first)
        self.assertEqual(self.play(ticket, second), 'unavailable')
        self.assertEqual(self.play(ticket, first), 'unavailable')
        ticket = self.prepare(second)
        self.network.responses.append(RESOLVED)
        self.assertEqual(self.play(ticket, second), 'accepted')
        self.assertEqual(self.source.host_recorded, (second.identity,))
        handle = self.source.host_callbacks
        handle.callback('onAVStarted')()
        handle.callback('onPlayBackEnded')()
        self.owner = object()
        self.assertIsNone(self.source.take_focus(handle, route, view))

    def test_supersession_back_and_confirmation_reentry(self):
        nested = []

        def confirm(title):
            nested.append(self.choose())
            nested.append(self.play(None))
            return YES.copy()

        self.confirm.side_effect = confirm
        first = self.prepare()
        second = self.prepare()
        self.assertEqual(nested, ['busy'] * 4)
        self.assertEqual(self.play(first), 'unavailable')
        self.assertIs(self.source.host_ticket, second)
        self.assertEqual(self.choose(picker=lambda *_: -1), 'cancelled')
        self.assertEqual(self.play(second), 'unavailable')
        self.assertEqual(self.requests(), [b'GET /rest/1.0/user'] * 2)

    def test_grant_revocation_and_cancellation_each_spend_one_choice(self):
        ticket = self.prepare()
        self.row['authorized'] = False
        self.assertEqual(self.play(ticket), 'unavailable')
        self.row['authorized'] = True
        self.assertEqual(self.play(ticket), 'unavailable')
        ticket = self.prepare()
        self.cancelled = True
        self.assertEqual(self.play(ticket), 'unavailable')
        self.cancelled = False
        self.assertEqual(self.play(ticket), 'unavailable')
        ticket = self.prepare()
        self.owner = object()
        self.assertEqual(self.play(ticket), 'unavailable')
        self.assertEqual(self.requests(), [b'GET /rest/1.0/user'] * 3)

    def test_pending_ticket_cannot_follow_a_same_generation_profile_change(self):
        ticket = self.prepare()
        self.source._account = 'synthetic-b'
        self.assertEqual(self.play(ticket), 'unavailable')
        self.source._account = None
        self.assertEqual(self.play(ticket), 'unavailable')
        self.assertIsNone(self.source.host_ticket)
        self.assertEqual(self.requests(), [b'GET /rest/1.0/user'])
        self.assertEqual(self.source.host_recorded, ())

    def test_origin_loss_during_status_probe_vetoes_resolution(self):
        ticket = self.prepare()
        status = self.provider.status

        def revoke():
            result = status()
            self.data.reopen().select_lists([])
            return result

        self.provider.status = revoke
        self.assertEqual(self.play(ticket), 'unavailable')
        self.assertEqual(self.requests(), [b'GET /rest/1.0/user'])

    def test_withdrawal_inside_synthetic_resolution_never_dispatches_or_retries(self):
        ticket = self.prepare()
        self.network.responses.append(RESOLVED)
        api = self.session._api
        nested = []

        def revoke(*args):
            result = api(*args)
            nested.append(self.play(ticket))
            self.row.clear()
            return result

        self.session._api = revoke
        self.assertNotEqual(self.play(ticket), 'accepted')
        self.assertEqual(nested, ['busy'])
        self.assertEqual(self.play(ticket), 'unavailable')
        self.assertEqual(self.requests(), [b'GET /rest/1.0/user', b'POST /rest/1.0/unrestrict/link'])
        self.assertEqual(self.source.host_recorded, ())

    def test_no_confirmation_or_refusal_never_falls_back(self):
        self.assertEqual(self.choose(confirm_host=None), 'unavailable')
        self.assertEqual(self.requests(), [])
        self.network.responses.append(ACCOUNT)
        self.confirm.return_value = dict(YES, host_supported=1)
        self.assertEqual(self.choose(), 'declined')
        self.assertIsNone(self.source.host_ticket)
        self.assertEqual(self.requests(), [b'GET /rest/1.0/user'])

    def _terminal_before_record(self, deliver):
        ticket = self.prepare()
        self.network.responses.append(RESOLVED)
        status = self.provider.status
        captured = []

        def interrupt():
            result = status()
            handle = self.source.host_callbacks
            if handle is not None and not captured:
                stop = handle.callback('onPlayBackStopped')
                captured.append(stop)
                if deliver:
                    stop()
            return result

        self.provider.status = interrupt
        result = self.play(ticket)
        self.assertEqual(len(captured), 1)
        self.assertEqual(self.source.host_recorded, ())
        self.assertEqual(result, 'start_uncertain')
        self.assertEqual(self.play(ticket), 'unavailable')
        handle = self.source.host_callbacks
        if not deliver:
            self.assertEqual(self.choose(), 'busy')
            captured[0]()
        self.assertTrue(handle.terminal_accepted)
        self.assertIsNone(self.source.take_focus(handle, self.ref, self.view))
        self.assertEqual(self.choose(picker=lambda *_: -1), 'cancelled')
        self.assertEqual(self.requests(), [b'GET /rest/1.0/user', b'POST /rest/1.0/unrestrict/link'])

    def test_view_disconnect_after_final_provider_check_vetoes_host_recording(self):
        ticket = self.prepare()
        self.network.responses.append(RESOLVED)
        guard = self.movie._guard
        original = self.provider.recovery
        checked = False

        def recovery(**kwargs):
            nonlocal checked
            checked = self.source.host_callbacks is not None
            return original(**kwargs)

        current = self.provider.current_generation
        armed = False

        def check_generation():
            nonlocal armed
            result = current()
            if checked:
                armed = True
            return result

        def view():
            nonlocal armed
            if armed:
                armed = False
                self.session.disconnect()
            return guard()

        self.provider.recovery = recovery
        self.provider.current_generation = check_generation
        self.movie._guard = view
        self.assertEqual(self.play(ticket), 'start_rejected')
        self.assertEqual(self.snapshot().state, 'disconnected')
        self.assertEqual(self.source.host_recorded, ())
        self.assertEqual(self.play(ticket), 'unavailable')
        self.assertEqual(self.requests(), [b'GET /rest/1.0/user', b'POST /rest/1.0/unrestrict/link'])

    def test_queued_stop_during_final_host_probe_prevents_recording(self):
        self._terminal_before_record(deliver=False)

    def test_delivered_stop_during_final_host_probe_prevents_recording(self):
        self._terminal_before_record(deliver=True)

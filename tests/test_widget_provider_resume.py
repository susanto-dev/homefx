"""Guard provider resume against route aliasing and stale saved Video views."""
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock

from test_debrid_readiness import ACCOUNT, DebridFixture, download_page
from test_widget_cloud import _Movie
from test_widget_resume import NOW, STALE
from tools.cloud_handoff import CloudFixture
from tools.direct_restart import DirectRestart
from tools.list_origin import ListOrigin
from tools.native_playback import EventResult
from tools.resume_choice import Activity
from tools.source_grants import FixtureRecorder
from tools.widget_resume import WidgetProgress, observe_landing, resume_local, resume_provider
from tools.widget_source import WidgetSource


PROFILE = 'synthetic-a'
KEY = '/homefx-rehearsal/42.mkv'


class WidgetProviderResumeTests(DebridFixture, TestCase):
    def setUp(self):
        super().setUp()
        self.data = _Movie()
        self.addCleanup(self.data.doCleanups)
        self.data.setUp()
        ref = self.data.library.widget_sources()['items'][0]['ref']
        self.movie = ListOrigin(ref, self.data.library.widget_list(ref), 0)
        self.data.calls.clear()
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.provider = DirectRestart(Path(folder.name), self.open().session)
        self.generation = self.initial.generation
        self.owner = object()
        self.rights = Mock(return_value=True)
        cloud = CloudFixture(FixtureRecorder(), self.owner, lambda: self.owner, self.rights)
        self.source = WidgetSource(self.generation, lambda: False, lambda: self.generation,
                                   account=PROFILE, provider=self.provider, cloud_fixture=cloud)
        self.expected = len(self.network.calls)
        self.read = Mock(side_effect=lambda: self.view)
        self.prompt = Mock(return_value=0)

    def tearDown(self):
        self.assertEqual(len(self.network.calls), self.expected)
        self.assertEqual(self.data.calls, [])
        self.assertEqual(self.provider.recovery(), 'idle')
        super().tearDown()

    def start(self, route='direct'):
        if route == 'cloud':
            self.network.responses.extend([ACCOUNT, download_page([42], 1), download_page([42], 1)])
            self.expected += 3
        fixture = {'cloud': 'cloud:42', 'direct': 'https://media.example/42.mkv', 'local': KEY}[route]
        title = self.movie.identity

        def rows(_):
            return [dict(identity=title, authorized=True, generation=self.generation, fixture=fixture)]

        scope = 'supplied' if route == 'direct' else route
        result = self.source.discover(self.movie, requested=True, local=rows, supplied=rows, cloud=rows,
                                      scope=scope, picker=lambda *_: 0, confirm_cloud=lambda *_: (True, True))
        self.assertEqual(result, 'accepted')
        self.handle = {'direct': self.source.media_callbacks, 'cloud': self.source.cloud_callbacks,
                       'local': self.source.local_callbacks}[route]
        self.assertEqual(self.handle.callback('onAVStarted')(), EventResult.ACCEPTED)
        remote = Activity(PROFILE, self.generation, title, 'cut', 7200, NOW, 2400, True)
        self.view = WidgetProgress(PROFILE, self.generation, title, KEY, 'cut', 7200, NOW,
                                   trakt=remote, route=route if route != 'local' else None)

    def decide(self, action=resume_provider):
        return action(self.source, self.handle, started_ns=0, as_of=NOW, read=self.read, prompt=self.prompt)

    def sample(self):
        self.assertEqual(self.handle.sample(2400, 7200)(), EventResult.ACCEPTED)

    def test_verified_trakt_only_and_independent_landing_without_tracks_or_new_gets(self):
        for route in ('direct', 'cloud'):
            self.start(route)
            self.read.reset_mock()
            self.assertEqual(self.decide(), ('resume', 2400))
            self.assertEqual(self.prompt.call_args.args[0].options, (('trakt', 2400),))
            self.assertNotIn('42.mkv', repr(self.prompt.call_args))
            self.assertIsNone(self.source.provider_active(self.handle).snapshot().position)
            self.sample()
            self.assertTrue(observe_landing(self.source, self.handle, 1))
            self.assertFalse(observe_landing(self.source, self.handle, 2))
            self.assertEqual(self.read.call_count, 3)
            self.handle.callback('onPlayBackStopped')()

    def test_shared_key_never_transfers_evidence_between_routes(self):
        for route, wrong, action in (('direct', None, resume_provider), ('cloud', 'direct', resume_provider),
                                      ('local', 'cloud', resume_local)):
            self.start(route)
            self.view = replace(self.view, route=wrong)
            self.assertEqual(self.decide(action), STALE)
            self.handle.callback('onPlayBackStopped')()
        self.prompt.assert_not_called()

    def test_local_bookmark_unverified_or_wrong_file_rejected_before_prompt(self):
        for change in (lambda v: dict(local=v.trakt), lambda v: dict(trakt=replace(v.trakt, verified=1)),
                       lambda v: dict(fixture='/homefx-rehearsal/43.mkv'), lambda v: dict(trakt=None)):
            self.start()
            self.view = replace(self.view, **change(self.view))
            self.assertEqual(self.decide(), STALE)
            self.handle.callback('onPlayBackStopped')()
        self.prompt.assert_not_called()

    def test_cloud_rights_lost_in_dialog_blocks_progress_reread_and_reentry(self):
        self.start('cloud')
        nested = []

        def withdraw(*_):
            nested.append(self.decide())
            self.rights.return_value = False
            return 0

        self.prompt.side_effect = withdraw
        self.assertEqual(self.decide(), STALE)
        self.assertEqual(nested, [STALE])
        self.read.assert_called_once()
        self.assertFalse(observe_landing(self.source, self.handle, 1))

    def test_deselection_on_final_generation_probe_hides_private_progress(self):
        self.check_withdrawal('read')

    def test_deselection_on_final_generation_probe_hides_resume_prompt(self):
        self.check_withdrawal('prompt')

    def check_withdrawal(self, boundary):
        # Calibrate the boundary on a fresh recording, independent of probe count.
        probe = Mock(return_value=self.generation)
        entered = []
        self.source = WidgetSource(self.generation, lambda: False, probe, account=PROFILE)
        self.start()
        if boundary == 'read':
            self.read.side_effect = lambda: entered.append(probe.call_count) or self.view
        else:
            self.prompt.side_effect = lambda *_: entered.append(probe.call_count) or 0
        self.assertEqual(self.decide(), ('resume', 2400))
        self.handle.callback('onPlayBackStopped')()

        def withdraw():
            if probe.call_count == entered[0]:
                self.data.preferences.save(PROFILE, [])
            return self.generation

        probe.reset_mock()
        probe.side_effect = withdraw
        self.read.reset_mock()
        self.prompt.reset_mock()
        self.source = WidgetSource(self.generation, lambda: False, probe, account=PROFILE)
        self.start()
        self.assertEqual(self.decide(), STALE)
        self.assertFalse(self.movie.valid())
        self.assertEqual(self.read.call_count, int(boundary == 'prompt'))
        self.prompt.assert_not_called()

    def test_local_landing_rejects_withdrawal_during_last_owner_probe(self):
        self.check_landing_withdrawal('local', resume_local)

    def test_direct_landing_rejects_withdrawal_during_last_owner_probe(self):
        self.check_landing_withdrawal('direct', resume_provider)

    def check_landing_withdrawal(self, route, action):
        probe = Mock(return_value=self.generation)

        def prepare():
            self.source = WidgetSource(self.generation, lambda: False, probe, account=PROFILE)
            self.start(route)
            self.assertEqual(self.decide(action), ('resume', 2400))
            self.sample()
            probe.reset_mock()

        prepare()
        self.assertTrue(observe_landing(self.source, self.handle, 1))
        last = probe.call_count
        self.assertEqual(self.handle.callback('onPlayBackStopped')(), EventResult.ACCEPTED)

        def withdraw():
            if probe.call_count == last:
                self.data.preferences.save(PROFILE, [])
            return self.generation

        prepare()
        probe.side_effect = withdraw
        accepted = observe_landing(self.source, self.handle, 1)
        self.assertFalse(self.movie.valid())
        self.assertFalse(accepted)
        self.assertFalse(observe_landing(self.source, self.handle, 2))

    def test_local_landing_rejects_swapped_selection_player(self):
        self.check_swapped_adapter('local')

    def test_direct_landing_rejects_swapped_file_reader(self):
        self.check_swapped_adapter('direct')

    def test_direct_reader_replacement_rejects_the_next_sample(self):
        self.start('direct')
        self.assertEqual(self.decide(resume_provider), ('resume', 2400))
        session = self.source._menu._resume_session(self.handle, True)
        other = FixtureRecorder()
        other.items = self.source._media.items.copy()
        session._player._read_file = other.getPlayingFile
        self.assertEqual(self.handle.sample(2400, 7200)(), EventResult.STALE)
        self.assertFalse(observe_landing(self.source, self.handle, 1))

    def test_cloud_landing_rejects_swapped_adapter_receiver(self):
        self.check_swapped_adapter('cloud')

    def check_swapped_adapter(self, route):
        self.start(route)
        action = resume_local if route == 'local' else resume_provider
        self.assertEqual(self.decide(action), ('resume', 2400))
        session = self.source._menu._resume_session(self.handle, route != 'local')
        player = {'local': self.source._local, 'direct': self.source._media, 'cloud': self.source._sink}[route]
        other = FixtureRecorder()
        other.items = player.items.copy()
        if route == 'local':
            session.current._player = other
        elif route == 'direct':
            # Even an accepted sample cannot verify landing after replacement.
            self.sample()
            session._player._read_file = other.getPlayingFile
        else:
            session._player._player = other
        if route == 'cloud':
            self.assertEqual(self.handle.sample(2400, 7200)(), EventResult.STALE)
        elif route == 'local':
            self.sample()
        self.assertFalse(observe_landing(self.source, self.handle, 1))
        self.assertFalse(observe_landing(self.source, self.handle, 2))

    def test_local_landing_rejects_replaced_session_player(self):
        self.check_replaced_recorder('local')

    def test_direct_landing_rejects_replaced_media_player(self):
        self.check_replaced_recorder('direct')

    def test_cloud_landing_rejects_replaced_fixture_player(self):
        self.check_replaced_recorder('cloud')

    def test_cloud_landing_rejects_changed_reader_in_final_view_probe(self):
        self.check_replaced_recorder('cloud', reader=True)

    def check_replaced_recorder(self, route, *, reader=False):
        guard = self.movie._guard
        probes = Mock(wraps=guard)

        def prepare():
            if route == 'local':
                # A replay on the same recorder would also offer its local stop.
                self.source = WidgetSource(self.generation, lambda: False, lambda: self.generation, account=PROFILE)
            self.start(route)
            action = resume_local if route == 'local' else resume_provider
            self.assertEqual(self.decide(action), ('resume', 2400))
            self.sample()
            probes.reset_mock()
            self.movie._guard = probes

        # Calibrate the final saved-view check on the same route.
        prepare()
        self.assertTrue(observe_landing(self.source, self.handle, 1))
        last = probes.call_count
        self.assertEqual(self.handle.callback('onPlayBackStopped')(), EventResult.ACCEPTED)
        prepare()
        menu = self.source._menu
        player = {'local': self.source._local, 'direct': self.source._media, 'cloud': self.source._sink}[route]
        other = FixtureRecorder()
        other.items = player.items.copy()

        def swap():
            guard()
            if probes.call_count == last:
                if reader:
                    menu._cloud._player._read_file = other.getPlayingFile
                elif route == 'local':
                    menu._local._player = other
                elif route == 'direct':
                    menu._media_player = other
                else:
                    menu._cloud_fixture = replace(menu._cloud_fixture, player=other)

        probes.side_effect = swap
        accepted = observe_landing(self.source, self.handle, 1)
        if reader:
            self.assertIs(menu._cloud._player._read_file.__self__, other)
        elif route == 'cloud':
            self.assertIs(menu._cloud_fixture.player, other)
        else:
            self.assertIs(menu._local._player if route == 'local' else menu._media_player, other)
        self.assertFalse(accepted)
        self.assertFalse(observe_landing(self.source, self.handle, 2))

    def test_deselection_after_direct_offer_blocks_landing_read(self):
        self.start()
        self.assertEqual(self.decide(), ('resume', 2400))
        self.data.preferences.save(PROFILE, [])
        self.sample()
        self.assertFalse(observe_landing(self.source, self.handle, 1))
        self.assertEqual(self.read.call_count, 2)

    def test_landing_rechecks_route_and_is_spent_even_on_mismatch(self):
        self.start('cloud')
        self.assertEqual(self.decide(), ('resume', 2400))
        self.sample()
        self.view = replace(self.view, route='direct')
        self.assertFalse(observe_landing(self.source, self.handle, 1))
        self.view = replace(self.view, route='cloud')
        self.assertFalse(observe_landing(self.source, self.handle, 2))
        self.assertEqual(self.read.call_count, 3)

    def test_late_account_change_invalidates_offer_and_retained_verifier(self):
        self.start()
        guard = self.movie._guard

        def switch():
            guard()
            if self.source._menu._landing is not None:
                self.source._account = 'synthetic-b'

        self.movie._guard = switch
        self.assertEqual(self.decide(), STALE)
        self.assertEqual(self.source._account, 'synthetic-b')
        self.movie._guard = guard
        self.source._account = PROFILE
        self.sample()
        self.assertFalse(observe_landing(self.source, self.handle, 1))
        self.assertEqual(self.read.call_count, 2)

    def test_final_landing_probe_cannot_accept_an_extra_queued_sample(self):
        self.start('cloud')
        self.assertEqual(self.decide(), ('resume', 2400))
        self.sample()
        guard = self.movie._guard
        after_read = []

        def capture():
            guard()
            if self.read.call_count == 3:
                after_read.append(True)
                if len(after_read) == 2:
                    self.handle.sample(2410, 7200)

        self.movie._guard = capture
        self.assertFalse(observe_landing(self.source, self.handle, 1))
        self.assertEqual(self.handle.sequence, 3)

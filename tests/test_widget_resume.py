"""R9C and independent samples from synthetic selected-list Video recorders."""
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from unittest import TestCase
from unittest.mock import Mock

import test_trakt_episode_filter as episodes
from widget_fixtures import WidgetDirectoryFixture
from tools.episode_origin import EpisodeOrigin
from tools.list_origin import ListOrigin
from tools.native_playback import EventResult
from tools.resume_choice import Activity
from tools.widget_resume import WidgetProgress, observe_landing, resume_local
from tools.widget_source import WidgetSource
from resources.lib.trakt_auth import TokenSet


NOW = datetime(2026, 12, 29, tzinfo=timezone.utc)
FILE = '/homefx-rehearsal/one.mkv'
ACCOUNT = 'synthetic-a'
STALE = ('stale', None)


class WidgetResumeTests(WidgetDirectoryFixture, TestCase):
    def setUp(self):
        super().setUp()
        self.ref = self.library.widget_sources()['items'][0]['ref']
        self.origin = ListOrigin(self.ref, self.library.widget_list(self.ref), 0)
        self.generation = 4
        self.read = Mock(side_effect=lambda: self.view)
        self.prompt = Mock(return_value=0)
        self.calls.clear()

    def start(self, *, account=ACCOUNT, fixture=FILE, replay=False):
        if not replay:
            self.menu = WidgetSource(4, lambda: self.abort, lambda: self.generation, account=account)
        title = self.origin.identity
        rows = [dict(authorized=True, generation=4, fixture=fixture, identity=title)]
        route = 'local' if fixture.startswith('/') else 'supplied'
        self.assertEqual(self.menu.discover(self.origin, requested=True, scope=route,
                         local=lambda _: rows, supplied=lambda _: rows, cloud=None, picker=lambda *_: 0), 'accepted')
        self.handle = self.menu.local_callbacks if route == 'local' else self.menu.media_callbacks
        self.assertEqual(self.handle.callback('onAVStarted')(), EventResult.ACCEPTED)
        remote = Activity(account, 4, title, 'cut', 7200, NOW, 2400, True)
        self.view = WidgetProgress(account, 4, title, fixture, 'cut', 7200, NOW, trakt=remote)

    def test_same_file_replacement_before_offer_cannot_read_progress(self):
        self.start()
        session = self.menu._menu._local
        other = type(self.menu._local)()
        other.items = self.menu._local.items.copy()
        self.menu._local = session.current._player = session._player = other
        session.current._playing_file = session._playing_file = other.getPlayingFile
        self.assertEqual(self.decide(), STALE)
        self.read.assert_not_called()
        self.prompt.assert_not_called()
        self.assertEqual(self.handle.callback('onPlayBackStopped')(), EventResult.ACCEPTED)

    def test_detached_session_at_landing_cannot_reread_progress_or_retry(self):
        self.start()
        self.assertEqual(self.decide(), ('resume', 2400))
        self.sample(2400)
        selection = self.menu._menu._local.current
        owner, selection._session = selection._session, None
        self.assertFalse(observe_landing(self.menu, self.handle, 1))
        self.assertEqual(self.read.call_count, 2)
        selection._session = owner
        self.assertFalse(observe_landing(self.menu, self.handle, 2))

    def test_matching_replacement_profile_cannot_reuse_previous_recording(self):
        self.start()
        self.menu._account = self.menu._menu._resume_account = 'synthetic-b'
        self.view = replace(self.view, account='synthetic-b',
                            trakt=replace(self.view.trakt, account='synthetic-b'))
        self.assertEqual(self.decide(), STALE)
        self.read.assert_not_called()
        self.prompt.assert_not_called()
        self.assertEqual(self.handle.callback('onPlayBackStopped')(), EventResult.ACCEPTED)

    def replay(self, fixture=FILE):
        self.start()
        self.sample(3900)
        self.assertEqual(self.handle.callback('onPlayBackStopped')(), EventResult.ACCEPTED)
        self.start(fixture=fixture, replay=True)
        self.view = replace(self.view, local=replace(self.view.trakt, at=NOW - timedelta(hours=1), position=3900))

    def sample(self, position):
        self.assertEqual(self.handle.sample(position, 7200)(), EventResult.ACCEPTED)

    def decide(self):
        return resume_local(self.menu, self.handle, started_ns=0, as_of=NOW, read=self.read, prompt=self.prompt)

    def test_cancellation_in_last_view_check_prevents_progress_read(self):
        self.check_cancel(self.read)

    def test_cancellation_in_last_view_check_prevents_resume_prompt(self):
        self.check_cancel(self.prompt)

    def test_generation_switch_in_last_view_check_prevents_progress_read(self):
        self.check_cancel(self.read, switch=True)

    def test_generation_switch_in_last_view_check_prevents_resume_prompt(self):
        self.check_cancel(self.prompt, switch=True)

    def check_cancel(self, boundary, switch=False):
        self.start()
        original = self.origin._guard
        guard = Mock(wraps=original)
        self.origin._guard = guard
        entered = []
        boundary.side_effect = lambda *_: entered.append(guard.call_count) or (
            self.view if boundary is self.read else 0)
        self.assertEqual(self.decide(), ('resume', 2400))
        self.start()
        guard.reset_mock()
        boundary.reset_mock()
        if switch:
            def change_profile():
                if guard.call_count >= entered[0]:
                    self.generation = 5
                return original()
            guard.side_effect = change_profile
        else:
            self.menu._cancelled = lambda: guard.call_count >= entered[0]
        self.assertEqual(self.decide(), STALE)
        self.assertTrue(self.generation == 5 if switch else self.menu._cancelled())
        boundary.assert_not_called()

    def test_failed_cancellation_probe_at_final_decision_is_stale(self):
        self.check_failed_probe(landing=False)

    def test_failed_cancellation_probe_consumes_landing_check(self):
        self.check_failed_probe(landing=True)

    def check_failed_probe(self, *, landing):
        guard = Mock(wraps=self.origin._guard)
        self.origin._guard = guard

        def prepare():
            self.start()
            if landing:
                self.assertEqual(self.decide(), ('resume', 2400))
                self.sample(2400)
            guard.reset_mock()

        def verify():
            return observe_landing(self.menu, self.handle, 1) if landing else self.decide()

        prepare()
        self.assertEqual(verify(), True if landing else ('resume', 2400))
        target = guard.call_count
        prepare()

        def unavailable():
            if guard.call_count == target:
                raise RuntimeError
            return False

        self.menu._cancelled = unavailable
        self.assertEqual(verify(), False if landing else STALE)
        self.menu._cancelled = lambda: False
        self.assertFalse(observe_landing(self.menu, self.handle, 2))

    def test_movie_newer_trakt_rewind_after_measured_stop_needs_separate_landing(self):
        self.replay()
        self.assertEqual(self.decide(), ('resume', 2400))
        self.assertEqual(self.prompt.call_args.args[0].options, (('trakt', 2400),))
        self.assertIsNone(self.menu._menu._local.current.snapshot().position)
        self.sample(2400)
        self.assertTrue(observe_landing(self.menu, self.handle, 1))
        self.assertFalse(observe_landing(self.menu, self.handle, 2))
        self.assertEqual(self.read.call_count, 3)
        self.assertEqual(self.menu.recorded, (FILE, FILE))
        self.assertFalse(self.calls)

    def test_episode_correction_during_prompt_invalidates_answer_and_nested_dialog(self):
        data = episodes.EpisodeFilterTests()
        self.addCleanup(data.doCleanups)
        data.setUp()
        route = data.ref, data.item, 1, 'aired_unwatched'
        self.origin = EpisodeOrigin(route, data.library.widget_episodes(*route), 0)
        self.start(account='synthetic-account')
        nested = []

        def change(*_):
            nested.append(self.decide())
            self.view = replace(self.view, trakt=replace(self.view.trakt, completed=True, position=None))
            return 0

        self.prompt.side_effect = change
        self.assertEqual(self.decide(), STALE)
        self.assertEqual(nested, [STALE])
        self.sample(2400)
        self.assertFalse(observe_landing(self.menu, self.handle, 1))

    def test_exact_profile_file_progress_and_horizon_before_any_prompt(self):
        for mismatch in (dict(generation=5), dict(generation=True), dict(account='another'),
                         dict(as_of=NOW - timedelta(minutes=1)), dict(fixture='/homefx-rehearsal/other.mkv'),
                         dict(identity=dict(kind='movie', trakt_id=11)), dict(duration=False)):
            with self.subTest(change=mismatch):
                self.start()
                self.view = replace(self.view, **mismatch)
                self.assertEqual(self.decide(), STALE)
        self.prompt.assert_not_called()

    def test_displayed_progress_cannot_substitute_for_measured_bookmark(self):
        self.start()
        self.view = replace(self.view, local=self.view.trakt)
        self.assertEqual(self.decide(), STALE)
        self.replay()
        self.view = replace(self.view, local=replace(self.view.local, position=3901))
        self.assertEqual(self.decide(), STALE)
        self.replay('/homefx-rehearsal/two.mkv')
        self.assertEqual(self.decide(), STALE)
        self.prompt.assert_not_called()

    def test_tied_clock_requires_explicit_choice_and_newer_completion_suppresses_pause(self):
        self.replay()
        self.view = replace(self.view, local=replace(self.view.local, at=NOW))
        self.assertEqual(self.decide(), ('resume', 3900))
        self.assertEqual(self.prompt.call_args.args[0].state, 'ask')
        self.replay()
        self.view = replace(self.view, trakt=replace(self.view.trakt, completed=True, position=None))
        self.assertEqual(self.decide(), ('completed', None))
        self.prompt.assert_called_once()

    def test_account_change_in_read_never_exposes_progress_to_prompt(self):
        self.start()

        def replace_account():
            self.store.install(TokenSet('synthetic-b', 'synthetic-other', 10000))
            return self.view

        self.read.side_effect = replace_account
        self.assertEqual(self.decide(), STALE)
        self.prompt.assert_not_called()

    def test_lost_selection_before_landing_rejects_matching_sample(self):
        self.start()
        self.assertEqual(self.decide(), ('resume', 2400))
        self.reopen().select_lists([])
        self.sample(2400)
        self.assertFalse(observe_landing(self.menu, self.handle, 1))
        self.assertEqual(self.read.call_count, 2)

    def test_changed_edition_needs_review_and_a_fresh_match_at_landing(self):
        self.start()
        self.view = replace(self.view, edition='alternate')
        self.prompt.return_value = ('confirm', 0)
        self.assertEqual(self.decide(), ('resume', 2400))
        self.sample(2400)
        self.view = replace(self.view, fixture='/homefx-rehearsal/two.mkv')
        self.assertFalse(observe_landing(self.menu, self.handle, 1))

    def test_direct_source_anonymous_profile_and_queued_stop_never_read_progress(self):
        self.start(fixture='https://media.example/one.mp4')
        self.assertEqual(self.decide(), STALE)
        self.start(account=None)
        self.assertEqual(self.decide(), STALE)
        self.start()
        self.handle.callback('onPlayBackStopped')
        self.assertEqual(self.decide(), STALE)
        self.read.assert_not_called()
        self.prompt.assert_not_called()

    def test_final_access_veto_retires_pending_landing_even_after_recovery(self):
        self.start()
        active = self.menu.active
        self.menu.active = lambda handle: self.menu._menu._landing is None and active(handle)
        self.assertEqual(self.decide(), STALE)
        self.prompt.assert_called_once()
        self.menu.active = active
        self.sample(2400)
        self.assertFalse(observe_landing(self.menu, self.handle, 1))
        self.assertEqual(self.read.call_count, 2)

    def test_beginning_rejects_nonzero_sample_without_retry(self):
        self.start()
        self.prompt.return_value = 'beginning'
        self.assertEqual(self.decide(), ('beginning', None))
        self.sample(20)
        self.assertFalse(observe_landing(self.menu, self.handle, 1))
        self.sample(0)
        self.assertFalse(observe_landing(self.menu, self.handle, 2))
        self.assertEqual(self.decide(), STALE)
        self.prompt.assert_called_once()

    def test_withdrawal_in_last_generation_check_blocks_private_read_and_prompt(self):
        self.start()
        probe = Mock(return_value=4)
        self.menu._current = probe
        boundaries = {}

        def read():
            boundaries.setdefault('read', probe.call_count)
            return self.view

        def prompt(*_):
            boundaries.setdefault('prompt', probe.call_count)
            return 0

        self.read.side_effect = read
        self.prompt.side_effect = prompt
        self.assertEqual(self.decide(), ('resume', 2400))
        for name in ('read', 'prompt'):
            with self.subTest(boundary=name):
                self.preferences.save(ACCOUNT, ['trakt-list:1'])
                self.origin = ListOrigin(self.ref, self.reopen().widget_list(self.ref), 0)
                self.start()
                self.read.reset_mock()
                self.prompt.reset_mock()
                probe.reset_mock()

                def withdraw():
                    if probe.call_count == boundaries[name]:
                        self.preferences.save(ACCOUNT, [])
                    return 4

                probe.side_effect = withdraw
                self.menu._current = probe
                self.assertEqual(self.decide(), STALE)
                self.assertEqual(self.read.call_count, int(name == 'prompt'))
                self.prompt.assert_not_called()

    def test_sample_captured_during_final_guard_vetoes_read_or_prompt(self):
        for boundary in ('read', 'prompt'):
            for delivered in (True, False):
                with self.subTest(boundary=boundary, delivered=delivered):
                    self.origin = ListOrigin(self.ref, self.library.widget_list(self.ref), 0)
                    self.start()
                    self.read.reset_mock()
                    self.prompt.reset_mock()
                    guard = self.origin._guard
                    probes = []

                    def capture():
                        guard()
                        probes.append(self.read.call_count)
                        if len(probes) == (2 if boundary == 'read' else 4):
                            sample = self.handle.sample(25, 7200)
                            if delivered:
                                self.assertEqual(sample(), EventResult.ACCEPTED)

                    self.origin._guard = capture
                    self.assertEqual(self.decide(), STALE)
                    self.assertEqual(self.handle.sequence, 2)
                    self.assertEqual(self.read.call_count, int(boundary == 'prompt'))
                    self.prompt.assert_not_called()

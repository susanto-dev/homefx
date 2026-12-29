"""Restart after a single host resolution against a fabricated provider."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from test_account_assembly_workflows import response
from test_debrid_readiness import ACCOUNT, THROTTLED, DebridFixture
from test_direct_journey import EPISODE, MEDIA, RESOLVED, SOURCE
from test_direct_readiness_journey import YES
from tools.direct_restart import DirectRestart
from tools.direct_session import DirectRecordingSession
from resources.lib.playback import PlaybackResult


class DirectRestartTests(DebridFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)
        self.player = Mock(return_value=True)
        self.confirm = Mock(return_value=YES)
        self.restart()

    def restart(self):
        self.provider = DirectRestart(self.path, self.open().session)
        self.session = DirectRecordingSession(self.provider, self.player, lambda: False)

    def prepare(self):
        self.network.responses.append(ACCOUNT)
        state, selection, generation = self.session.prepare(EPISODE, SOURCE, self.confirm)
        self.assertEqual(state, 'ready')
        return selection, EPISODE, generation

    def assert_blocked(self, state):
        before = len(self.network.calls)
        self.restart()
        self.assertEqual(self.provider.recovery(), state)
        self.confirm.reset_mock()
        self.assertEqual(self.session.prepare(EPISODE, SOURCE, self.confirm), ('unavailable', None, None))
        self.confirm.assert_not_called()
        self.assertEqual(len(self.network.calls), before)
        self.player.assert_not_called()

    def test_shutdown_during_post_journal_status_stops_remaining_steps(self):
        for stage in (2, 3, 4):
            with self.subTest(stage=stage):
                self.restart()
                read = self.provider._read_row
                clock = self.provider._session._clock
                reads, cancelled = [], []

                def inspect():
                    row = read()
                    reads.append(True)
                    return row

                def tick():
                    if len(reads) == stage:
                        cancelled.append(True)
                    return clock()

                def poll():
                    return bool(cancelled)

                if stage > 2:
                    self.network.responses.append(ACCOUNT)
                self.confirm.reset_mock()
                before = len(self.network.calls)
                session = DirectRecordingSession(self.provider, self.player, poll)
                with patch.object(self.provider, '_read_row', inspect), patch.object(
                        self.provider._session, '_clock', tick):
                    state, _, _ = session.prepare(EPISODE, SOURCE, self.confirm)
                self.assertTrue(cancelled)
                self.assertEqual(state, 'cancelled')
                self.assertEqual(len(self.network.calls) - before, int(stage > 2))
                self.assertEqual(self.confirm.call_count, int(stage == 4))

    def test_account_change_during_final_shutdown_poll_withdraws_approval(self):
        reads = []
        read = self.provider._read_row

        def inspect():
            row = read()
            reads.append(True)
            return row

        def cancel():
            if len(reads) == 4:
                self.login('replacement')
            return False

        self.network.responses.append(ACCOUNT)
        session = DirectRecordingSession(self.provider, self.player, cancel)
        with patch.object(self.provider, '_read_row', inspect):
            state, selection, generation = session.prepare(EPISODE, SOURCE, self.confirm)
        self.assertEqual(len(reads), 4)
        self.assertEqual((state, selection is None, generation), ('changed', True, None))
        self.player.assert_not_called()

    def test_cancellation_while_reading_journal_blocks_each_remaining_prepare_step(self):
        # Readiness, account entry, pre-confirmation and post-confirmation.
        for stop_at in range(1, 5):
            with self.subTest(stop_at=stop_at):
                self.restart()
                reads = []
                read = self.provider._read_row

                def inspect():
                    row = read()
                    reads.append(True)
                    return row

                session = DirectRecordingSession(self.provider, self.player, lambda: len(reads) >= stop_at)
                before = len(self.network.calls)
                self.confirm.reset_mock()
                if stop_at >= 3:
                    self.network.responses.append(ACCOUNT)
                with patch.object(self.provider, '_read_row', inspect):
                    result = session.prepare(EPISODE, SOURCE, self.confirm)
                self.assertEqual(result, ('cancelled', None, None))
                self.assertEqual(len(self.network.calls) - before, int(stop_at >= 3))
                self.assertEqual(self.confirm.call_count, int(stop_at == 4))
                self.assertEqual(self.provider.recovery(), 'idle')
                self.player.assert_not_called()

    def test_cancel_after_reservation_but_before_post_releases_only_unsent_request(self):
        reserved = []
        save = self.provider._save

        def reserve(row):
            save(row)
            if row[0] == 'v2':
                reserved.append(True)

        self.session = DirectRecordingSession(self.provider, self.player, lambda: bool(reserved))
        selection = self.prepare()
        before = len(self.network.calls)
        with patch.object(self.provider, '_save', reserve):
            self.assertEqual(self.session.play_with_recovery(*selection), (PlaybackResult.CANCELLED, None))
        self.assertEqual(reserved, [True])
        self.assertEqual(self.session.play(*selection), PlaybackResult.SOURCE_MISSING)
        self.assertEqual(len(self.network.calls), before)
        self.restart()
        self.assertEqual(self.provider.recovery(), 'idle')
        self.player.assert_not_called()

    def test_cancellation_after_post_cannot_clear_a_lost_reply(self):
        endpoint = self.provider._session
        self.session = DirectRecordingSession(self.provider, self.player, lambda: endpoint.data_revision > 0)
        selection = self.prepare()
        before = len(self.network.calls)
        self.network.responses.append(RESOLVED[:-5])
        self.assertEqual(self.session.play_with_recovery(*selection), (PlaybackResult.RESOLVE_FAILED, 'uncertain'))
        self.assertGreater(endpoint.data_revision, 0)
        self.assertEqual(len(self.network.calls), before + 1)
        self.assert_blocked('uncertain')

    def test_uncertain_resolution_survives_reopen_and_account_replacement_without_replay(self):
        selection = self.prepare()
        before = len(self.network.calls)
        self.network.responses.append(RESOLVED[:-5])
        self.assertEqual(self.session.play_with_recovery(*selection), (PlaybackResult.RESOLVE_FAILED, 'uncertain'))
        self.assertEqual(len(self.network.calls), before + 1)
        self.assert_blocked('uncertain')
        self.assertEqual(self.session.play(*selection), PlaybackResult.SOURCE_MISSING)
        self.assertEqual(len(self.network.calls), before + 1)
        for path in self.path.iterdir():
            for marker in (SOURCE, MEDIA, 'synthetic-access', 'unrelated.mkv'):
                self.assertNotIn(marker.encode(), path.read_bytes())
        self.login('replacement')
        self.assert_blocked('stale')

    def test_process_loss_after_submission_blocks_an_already_prepared_competing_choice(self):
        selection = self.prepare()
        first, endpoint = self.session, self.provider._session
        self.restart()
        competing = self.prepare()
        second = self.session
        before = len(self.network.calls)
        self.network.responses.append(RESOLVED)
        original = endpoint.unrestrict

        def stop(*args, **kwargs):
            original(*args, **kwargs)
            raise SystemExit()

        with patch.object(endpoint, 'unrestrict', stop), self.assertRaises(SystemExit):
            first.play(*selection)
        self.assert_blocked('uncertain')
        self.assertEqual(second.play(*competing), PlaybackResult.RESOLVE_FAILED)
        self.assertEqual(len(self.network.calls), before + 1)
        self.player.assert_not_called()

    def test_definitive_throttle_and_success_retire_marker_without_automatic_retry(self):
        selection = self.prepare()
        self.network.responses.append(THROTTLED)
        self.assertEqual(self.session.play_with_recovery(*selection), (PlaybackResult.RESOLVE_FAILED, 'throttled'))
        self.restart()
        self.assertEqual(self.provider.recovery(), 'idle')
        self.fixture.tick[0] += 121
        selection = self.prepare()
        self.network.responses.append(RESOLVED)
        self.player.side_effect = TimeoutError()
        self.assertEqual(self.session.play_with_recovery(*selection), (PlaybackResult.START_UNCERTAIN, None))
        self.assertEqual(self.provider.recovery(), 'idle')
        self.player.assert_called_once_with(MEDIA, EPISODE, 0)

    def test_failed_cleanup_after_success_does_not_deliver_or_replay_the_link(self):
        selection = self.prepare()
        before = len(self.network.calls)
        save = self.provider._save

        def interrupt(row):
            if row == ['v1']:
                raise OSError()
            save(row)

        self.network.responses.append(RESOLVED)
        with patch.object(self.provider, '_save', interrupt):
            self.assertEqual(self.session.play_with_recovery(*selection),
                             (PlaybackResult.RESOLVE_FAILED, 'uncertain'))
        self.assertEqual(len(self.network.calls), before + 1)
        self.assert_blocked('uncertain')

    def test_late_result_cannot_clear_another_reservation_on_the_same_grant(self):
        selection = self.prepare()
        before = len(self.network.calls)
        self.network.responses.append(RESOLVED)
        provider = self.provider
        original = provider._session.unrestrict
        replaced = []

        def replace(*args, **kwargs):
            result = original(*args, **kwargs)
            marker = provider._read_row()
            marker[-1] = 'a' * 32 if marker[-1] != 'a' * 32 else 'b' * 32
            provider._save(marker)
            replaced.append(marker)
            return result

        with patch.object(provider._session, 'unrestrict', replace):
            self.assertEqual(self.session.play_with_recovery(*selection),
                             (PlaybackResult.RESOLVE_FAILED, 'uncertain'))
        self.assertEqual(len(self.network.calls), before + 1)
        self.assertEqual(replaced, [provider._read_row()])
        self.assert_blocked('uncertain')

    def test_unclassified_provider_error_does_not_expose_details_or_clear_reservation(self):
        selection = self.prepare()
        with patch.object(self.provider._session, 'unrestrict', side_effect=OSError('private')):
            self.assertEqual(self.session.play_with_recovery(*selection),
                             (PlaybackResult.RESOLVE_FAILED, 'uncertain'))
        self.assert_blocked('uncertain')

    def test_missing_marker_and_failed_write_are_not_permission_to_post(self):
        selection = self.prepare()
        before = len(self.network.calls)
        with patch.object(self.provider, '_save', side_effect=OSError()):
            self.assertEqual(self.session.play(*selection), PlaybackResult.RESOLVE_FAILED)
        self.assertEqual(len(self.network.calls), before)
        self.provider._path.unlink()
        self.assert_blocked('unavailable')

    def test_pending_resolution_during_prompt_invalidates_the_open_choice(self):
        first = self.session
        selection = self.prepare()
        self.restart()
        before = len(self.network.calls)
        self.network.responses.extend([ACCOUNT, RESOLVED[:-5]])
        outcomes = []

        def confirm(_):
            outcomes.append(first.play_with_recovery(*selection))
            return YES

        self.assertEqual(self.session.prepare(EPISODE, SOURCE, confirm), ('unavailable', None, None))
        self.assertEqual(outcomes, [(PlaybackResult.RESOLVE_FAILED, 'uncertain')])
        self.assertEqual(len(self.network.calls), before + 2)
        self.assert_blocked('uncertain')

    def test_pending_resolution_during_account_read_prevents_prompt(self):
        first = self.session
        selection = self.prepare()
        self.restart()
        before = len(self.network.calls)
        self.network.responses.extend([ACCOUNT, RESOLVED[:-5]])
        outcomes = []
        account = self.provider._session.account
        self.confirm.reset_mock()

        def competing_read(**kwargs):
            result = account(**kwargs)
            outcomes.append(first.play_with_recovery(*selection))
            return result

        with patch.object(self.provider._session, 'account', competing_read):
            self.assertEqual(self.session.prepare(EPISODE, SOURCE, self.confirm), ('unavailable', None, None))
        self.confirm.assert_not_called()
        self.assertEqual(outcomes, [(PlaybackResult.RESOLVE_FAILED, 'uncertain')])
        self.assertEqual(len(self.network.calls), before + 2)
        self.assert_blocked('uncertain')

    def test_definitive_reauth_survives_restart_and_requires_fresh_confirmation(self):
        selection = self.prepare()
        before = len(self.network.calls)
        self.network.responses.append(response({'error': 'private'}, 401))
        self.assertEqual(self.session.play_with_recovery(*selection), (PlaybackResult.RESOLVE_FAILED, 'reauth'))
        self.restart()
        self.assertEqual(self.provider.recovery(), 'idle')
        self.assertEqual(self.session.prepare(EPISODE, SOURCE, self.confirm), ('disconnected', None, None))
        self.assertEqual(len(self.network.calls), before + 1)
        self.login('replacement')
        self.restart()
        before = len(self.network.calls)
        self.assertEqual(self.provider.recovery(expected_generation=selection[2]), 'stale')
        self.assertEqual(self.session.play(*selection), PlaybackResult.SOURCE_MISSING)
        self.assertEqual(len(self.network.calls), before)
        fresh = self.prepare()
        self.assertNotEqual(fresh[2], selection[2])
        self.assertEqual(self.confirm.call_count, 2)
        self.assertEqual(len(self.network.calls), before + 1)
        self.player.assert_not_called()

    def test_pending_resolution_blocks_saved_cloud_but_allows_explicit_local_choice(self):
        from test_widget_cloud import _Movie
        from tools.cloud_handoff import CloudFixture
        from tools.list_origin import ListOrigin
        from tools.source_grants import FixtureRecorder
        from tools.widget_source import WidgetSource

        selection = self.prepare()
        self.network.responses.append(RESOLVED[:-5])
        self.assertEqual(self.session.play_with_recovery(*selection), (PlaybackResult.RESOLVE_FAILED, 'uncertain'))
        self.restart()
        before = len(self.network.calls)
        data = _Movie()
        self.addCleanup(data.doCleanups)
        data.setUp()
        ref = data.library.widget_sources()['items'][0]['ref']
        origin = ListOrigin(ref, data.library.widget_list(ref), 0)
        owner = object()
        fixture = CloudFixture(FixtureRecorder(), owner, lambda: owner, lambda *_: True)
        menu = WidgetSource(selection[2], lambda: False, lambda: selection[2],
                            provider=self.provider, cloud_fixture=fixture)

        def reader(key):
            return lambda title: [dict(identity=title, authorized=True, generation=selection[2], fixture=key)]

        local = Mock(side_effect=reader('/homefx-rehearsal/file.mkv'))
        confirm = Mock(return_value=(True, True))
        options = dict(requested=True, picker=lambda *_: 0, local=local, supplied=None,
                       cloud=reader('cloud:42'), confirm_cloud=confirm)
        self.assertEqual(menu.discover(origin, scope='cloud', **options), 'unavailable')
        local.assert_not_called()
        confirm.assert_not_called()
        self.assertEqual(menu.cloud_recorded, ())
        self.assertEqual(menu.discover(origin, scope='local', **options), 'accepted')
        self.assertEqual(menu.recorded, ('/homefx-rehearsal/file.mkv',))
        self.assertEqual(len(self.network.calls), before)
        self.assertEqual(self.provider.recovery(), 'uncertain')

"""Embedded streams from synthetic saved Video links and existing downloads only."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock

from test_debrid_readiness import ACCOUNT, DebridFixture, download_page
from test_widget_cloud import _Movie
from test_widget_subtitles import assert_replaced_recorder_veto, assert_terminal_veto
from tools.cloud_handoff import CloudFixture
from tools.direct_restart import DirectRestart
from tools.list_origin import ListOrigin
from tools.source_grants import FixtureRecorder
from tools.widget_source import WidgetSource
from tools.widget_subtitles import TrackRecorder, search_subtitles, select_subtitle


class WidgetProviderTrackTests(DebridFixture, TestCase):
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
        self.cloud = CloudFixture(FixtureRecorder(), self.owner, lambda: self.owner, self.rights)
        self.source = WidgetSource(self.generation, lambda: False, lambda: self.generation,
                                   provider=self.provider, cloud_fixture=self.cloud,
                                   media_tracks=['secret.srt', 'id'], cloud_tracks=['ENG', 'en', 'en'])
        self.expected = len(self.network.calls)

    def tearDown(self):
        self.assertEqual(len(self.network.calls), self.expected)
        self.assertEqual(self.data.calls, [])
        super().tearDown()

    def choose(self, cloud=False):
        fixture = 'cloud:42' if cloud else 'https://media.example/42.mkv'
        if cloud:
            self.network.responses.extend([ACCOUNT, download_page([42], 1), download_page([42], 1)])
            self.expected += 3

        def supplied(identity):
            return [dict(identity=identity, authorized=True, generation=self.generation, fixture=fixture)]

        status = self.source.discover(self.movie, requested=True, supplied=supplied, scope='supplied',
                                      local=self.fail, cloud=self.fail, picker=lambda *_: 0,
                                      confirm_cloud=lambda *_: (True, True))
        self.assertEqual(status, 'accepted')
        handle = self.source.cloud_callbacks if cloud else self.source.media_callbacks
        self.assertIsNone(self.source.track_player(handle))
        handle.callback('onAVStarted')()
        self.assertIs(type(self.source.track_player(handle)), TrackRecorder)
        return handle

    def test_same_fixture_basename_never_shares_controls_or_opens_search(self):
        direct = self.choose()
        direct.callback('onPlayBackPaused')()
        picker = Mock(return_value=1)
        self.assertEqual(select_subtitle(self.source, direct, picker, requested=True), 'selected')
        picker.assert_called_once_with(('1. Unknown', '2. id'))
        self.assertEqual(self.source._media.selected, [1])
        self.rights.assert_not_called()
        dialog = Mock()
        self.assertEqual(search_subtitles(self.source, direct, dialog, requested=True), 'stale')
        direct.callback('onPlayBackStopped')()
        cloud = self.choose(cloud=True)
        self.assertEqual(select_subtitle(self.source, direct, dialog, requested=True), 'stale')
        self.assertEqual(search_subtitles(self.source, cloud, dialog, requested=True), 'stale')
        dialog.assert_not_called()
        choose = Mock(return_value=2)
        self.assertEqual(select_subtitle(self.source, cloud, choose, requested=True, preferred='en'), 'selected')
        choose.assert_called_once_with(('1. eng', '2. en (preferred)', '3. en (preferred)'))
        self.assertEqual(self.source._sink.selected, [2])
        self.assertEqual(self.source._media.selected, [1])
        self.assertIs(type(self.cloud.player), FixtureRecorder)
        self.assertIsNone(self.cloud.player.confirm)

    def test_picker_cannot_redirect_the_direct_file_probe(self):
        handle = self.choose()

        def replace(other):
            self.source._menu._media._player._read_file = other.getPlayingFile

        assert_replaced_recorder_veto(self, self.source, handle, replace)

    def test_picker_cannot_replace_the_cloud_recorder(self):
        handle = self.choose(cloud=True)

        def replace(other):
            self.source._menu._cloud._player._player = other

        assert_replaced_recorder_veto(self, self.source, handle, replace)

    def test_direct_file_change_is_terminal_for_controls_even_after_restoration(self):
        handle = self.choose()
        player = self.source.track_player(handle)
        original = player.items[-1]

        def replace(_):
            player.items[-1] = 'https://other.example/42.mkv'
            return 1

        self.assertEqual(select_subtitle(self.source, handle, replace, requested=True), 'stale')
        player.items[-1] = original
        self.assertIsNone(self.source.track_player(handle))
        self.assertEqual(player.selected, [])

    def test_cloud_file_spoof_after_dialog_cannot_redirect_selection(self):
        handle = self.choose(cloud=True)
        player = self.source.track_player(handle)
        original = player.items[-1]

        def replace(_):
            player.items[-1] = 'https://cdn.example/private/43'
            player.getPlayingFile = lambda: original
            return 0

        self.assertEqual(select_subtitle(self.source, handle, replace, requested=True), 'stale')
        self.assertIsNone(self.source.track_player(handle))
        self.assertEqual(player.selected, [])

    def test_direct_guard_cannot_replace_stream_recorder(self):
        handle = self.choose()
        player = self.source.track_player(handle)
        other = TrackRecorder(player.tracks.copy())
        other.items = player.items.copy()
        guard = self.movie._guard

        def redirect():
            self.source._media = other
            return guard()

        self.movie._guard = redirect
        picker = Mock()
        self.assertEqual(select_subtitle(self.source, handle, picker, requested=True), 'stale')
        picker.assert_not_called()
        self.assertEqual((player.selected, other.selected), ([], []))

    def test_cloud_owner_replacement_during_dialog_blocks_choice(self):
        handle = self.choose(cloud=True)

        def replace(_):
            self.owner = object()
            return 0

        self.assertEqual(select_subtitle(self.source, handle, replace, requested=True), 'stale')
        self.assertIsNone(self.source.track_player(handle))
        self.assertEqual(self.source._sink.selected, [])

    def test_cloud_rights_withdrawal_from_saved_view_after_dialog_vetoes_setter(self):
        handle = self.choose(cloud=True)
        guard = self.movie._guard
        picked = False

        def choose(_):
            nonlocal picked
            picked = True
            return 1

        def revoke():
            if picked:
                self.rights.return_value = False
            return guard()

        self.movie._guard = revoke
        self.assertEqual(select_subtitle(self.source, handle, choose, requested=True), 'stale')
        self.assertEqual(self.source._sink.selected, [])
        self.rights.assert_called_with(self.movie.identity, 'cloud:42')

    def test_captured_cloud_stop_before_delivery_ends_access(self):
        handle = self.choose(cloud=True)
        stop = handle.callback('onPlayBackStopped')
        picker = Mock()
        self.assertEqual(select_subtitle(self.source, handle, picker, requested=True), 'stale')
        picker.assert_not_called()
        stop()
        self.assertIsNone(self.source.track_player(handle))

    def test_direct_withdrawal_on_final_generation_probe_blocks_track_change(self):
        self.check_withdrawal(cloud=False)

    def test_cloud_withdrawal_on_final_generation_probe_blocks_track_change(self):
        self.check_withdrawal(cloud=True)

    def test_video_generation_switch_on_last_saved_row_check_blocks_direct_track(self):
        self.check_withdrawal(cloud=False, field='_guard', revoke='generation')

    def test_video_generation_switch_on_last_saved_row_check_blocks_cloud_track(self):
        self.check_withdrawal(cloud=True, field='_guard', revoke='generation')

    def test_last_saved_row_check_cannot_transfer_cloud_track_to_new_owner(self):
        self.check_withdrawal(cloud=True, field='_guard', revoke='owner')

    def test_last_saved_row_check_cannot_apply_track_after_cloud_rights_loss(self):
        self.check_withdrawal(cloud=True, field='_guard', revoke='rights')

    def test_last_saved_row_check_cannot_apply_track_with_invalidated_guard(self):
        self.check_withdrawal(cloud=False, field='_guard', revoke='guard')

    def check_withdrawal(self, *, cloud, field='_current', revoke='row'):
        handle = self.choose(cloud)
        player = self.source.track_player(handle)
        probe = Mock()
        target = self.movie if field == '_guard' else self.source
        original = getattr(target, field)
        setattr(target, field, probe)
        last = None

        def calibrate():
            nonlocal last
            if not player.selected:
                last = probe.call_count
            return original()

        # Locate the last probe before the recorder appends the first choice.
        probe.side_effect = calibrate
        self.assertEqual(select_subtitle(self.source, handle, lambda _: 0, requested=True), 'selected')
        self.assertEqual(player.selected, [0])

        def withdraw():
            if probe.call_count == last:
                if revoke == 'generation':
                    self.generation += 1
                elif revoke == 'guard':
                    self.movie._guard = None
                elif revoke == 'owner':
                    self.owner = object()
                elif revoke == 'rights':
                    self.rights.return_value = False
                else:
                    self.data.preferences.save('synthetic-a', [])
            return original()

        probe.reset_mock()
        probe.side_effect = withdraw
        picker = Mock(return_value=1)
        result = select_subtitle(self.source, handle, picker, requested=True)
        picker.assert_called_once()
        self.assertEqual(self.movie.valid(), revoke in ('owner', 'rights', 'generation'))
        self.assertEqual(player.selected, [0])
        self.assertEqual(result, 'stale')

    def test_origin_loss_during_direct_picker_blocks_choice(self):
        handle = self.choose()

        def revoke(_):
            self.data.preferences.save('synthetic-a', [])
            return 0

        self.assertEqual(select_subtitle(self.source, handle, revoke, requested=True), 'stale')
        self.assertEqual(self.source._media.selected, [])

    def test_account_generation_change_in_direct_picker_blocks_choice(self):
        handle = self.choose()

        def switch(_):
            self.generation += 1
            return 1

        self.assertEqual(select_subtitle(self.source, handle, switch, requested=True), 'stale')
        self.assertEqual(self.source._media.selected, [])

    def test_no_cloud_controls_without_guarded_provider_and_exact_external_recorder(self):
        with self.assertRaises(ValueError):
            WidgetSource(1, lambda: False, lambda: 1, cloud_tracks=['en'])
        wrong = CloudFixture(TrackRecorder([]), self.owner, lambda: self.owner, self.rights)
        with self.assertRaises(ValueError):
            WidgetSource(1, lambda: False, lambda: 1, provider=self.provider, cloud_fixture=wrong,
                         cloud_tracks=['en'])

    def test_terminal_capture_after_setter_probe_blocks_direct_and_cloud_tracks(self):
        for cloud in (False, True):
            for deliver in (False, True):
                with self.subTest(cloud=cloud, deliver=deliver):
                    assert_terminal_veto(self, self.source, self.choose(cloud), deliver=deliver)

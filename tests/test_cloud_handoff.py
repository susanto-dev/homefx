"""An explicit existing download travels through the synthetic source menu only."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from test_cloud_selection import TITLE, REFERENCE
from test_debrid_readiness import ACCOUNT, DebridFixture, download_page
from tools.cloud_handoff import CloudFixture
from tools.cloud_selection import CloudReads
from tools.direct_restart import DirectRestart
from tools.native_playback import EventResult
from tools.source_discovery import SourceDiscovery
from tools.source_handoff import SourceHandoff

URL = 'https://cdn.example/private/42'


class CloudHandoffTests(DebridFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.title = TITLE.copy()
        self.owner, self.generation = object(), self.initial.generation
        self.player, self.local = Mock(), Mock()
        self.player.play.return_value = self.local.play.return_value = None
        self.player.getPlayingFile.return_value = URL
        self.rights = Mock(return_value=True)
        self.confirm = Mock(return_value=(True, True))
        self.cancelled = False
        self.search = Mock()
        self.provider = self.open().session
        self.install(self.provider)
        self.before = len(self.network.sockets)

    def install(self, provider, menu_type=SourceHandoff):
        fixture = CloudFixture(self.player, self.owner, lambda: self.owner, self.rights)
        self.menu = menu_type(self.generation, lambda: self.cancelled, lambda: self.generation,
                                  provider=provider, local_player=self.local, cloud_fixture=fixture)

    def choose(self, picker=lambda *_: 0, origin='cloud'):
        row = dict(identity=TITLE.copy(), fixture=REFERENCE, generation=self.initial.generation, authorized=True)
        return self.menu.choose(self.title, local=[], supplied=[row] if origin == 'supplied' else [],
                                cloud=[row] if origin == 'cloud' else [], picker=picker,
                                confirm_cloud=self.confirm, reviewed=True, configured=True,
                                enabled=True, search=self.search)

    def tearDown(self):
        self.search.assert_not_called()
        for sock in self.network.sockets[self.before:]:
            self.assertTrue(b''.join(sock.sent).startswith(b'GET /rest/1.0/'))
        super().tearDown()

    def load(self):
        self.network.responses.extend([ACCOUNT, download_page([1, 42], 2), download_page([42, 1], 2)])

    def test_timed_menu_uses_cloud_confirmation_and_blocks_reads_while_active(self):
        self.install(self.provider, SourceDiscovery)
        self.load()
        rows = Mock(return_value=[dict(identity=TITLE.copy(), fixture=REFERENCE,
                                       generation=self.generation, authorized=True)])
        empty = Mock(return_value=[])
        options = dict(local=empty, supplied=empty, cloud=rows, picker=lambda *_: 0,
                       confirm_cloud=self.confirm, search=self.search,
                       reviewed=True, configured=True, enabled=True)
        self.assertEqual(self.menu.choose(self.title, **options), ('accepted', None))
        self.assertEqual(set(self.menu.waits_ns), {'local', 'supplied', 'cloud'})
        self.assertEqual(self.menu.choose(self.title, **options), ('busy', None))
        self.assertEqual(empty.call_count, 2)
        rows.assert_called_once_with(TITLE)
        self.player.play.assert_called_once_with(item=URL)

    def test_timed_menu_rejects_title_replacement_during_cloud_confirmation(self):
        self.install(self.provider, SourceDiscovery)
        self.network.responses.extend([ACCOUNT, download_page([1, 42], 2)])

        def replace(*args):
            self.title.clear()
            return True, True

        row = dict(identity=TITLE.copy(), fixture=REFERENCE, generation=self.generation, authorized=True)
        result = self.menu.choose(self.title, local=lambda _: [], supplied=lambda _: [row],
                                  cloud=lambda _: [], picker=lambda *_: 0, confirm_cloud=replace)
        self.assertEqual(result, ('unavailable', None))
        self.player.play.assert_not_called()

    def test_existing_download_needs_only_three_gets_and_owns_callback_during_dispatch(self):
        self.load()
        picker = Mock(return_value=0)
        events = []

        def record(*, item):
            events.append(self.choose())
            events.append(self.menu.cloud_callbacks.callback('onAVStarted')())

        self.player.play.side_effect = record
        self.assertEqual(self.choose(picker), ('accepted', None))
        self.assertEqual(events, [('busy', None), EventResult.ACCEPTED])
        picker.assert_called_once_with((('cloud', 'cloud', 0),), (), True)
        self.confirm.assert_called_once_with(TITLE, REFERENCE, 100)
        self.assertEqual(len(self.network.calls) - self.before, 3)
        self.assertNotIn('cdn.example', repr((self.menu, self.confirm.call_args, picker.call_args)))
        self.player.play.assert_called_once_with(item=URL)
        self.assertEqual(self.choose(), ('busy', None))
        self.player.getPlayingFile.return_value = URL + '1'
        self.assertEqual(self.menu.cloud_callbacks.sample(40, 100)(), EventResult.STALE)

    def test_recycling_the_menu_row_after_dispatch_preserves_progress_and_releases_the_menu(self):
        self.load()
        self.assertEqual(self.choose(), ('accepted', None))
        handle = self.menu.cloud_callbacks
        self.title.clear()
        self.assertEqual(handle.callback('onAVStarted')(), EventResult.ACCEPTED)
        self.assertEqual(handle.sample(40, 100)(), EventResult.ACCEPTED)
        self.assertEqual(self.choose(), ('busy', None))
        handle.callback('onPlayBackStopped')()
        self.assertTrue(handle.terminal_accepted)
        self.title.update(TITLE)
        self.assertEqual(self.choose(lambda *_: -1)[0], 'cancelled')
        self.assertEqual(len(self.network.calls) - self.before, 3)
        self.player.play.assert_called_once_with(item=URL)

    def test_same_url_on_another_reader_cannot_confirm_delayed_cloud_progress(self):
        self.load()
        self.assertEqual(self.choose(), ('accepted', None))
        handle = self.menu.cloud_callbacks
        self.assertEqual(handle.callback('onAVStarted')(), EventResult.ACCEPTED)
        delayed = handle.sample(40, 100)
        original = self.player.getPlayingFile
        self.player.getPlayingFile = Mock(return_value=URL)
        self.assertEqual(delayed(), EventResult.STALE)
        self.player.getPlayingFile.assert_not_called()
        self.player.getPlayingFile = original
        self.assertEqual(handle.callback('onPlayBackEnded')(), EventResult.STALE)
        self.assertEqual(handle.callback('onPlayBackStopped')(), EventResult.ACCEPTED)
        self.assertEqual(self.choose(lambda *_: -1)[0], 'cancelled')
        self.assertEqual(len(self.network.calls) - self.before, 3)

    def test_reader_switch_inside_cloud_probe_invalidates_av_start(self):
        self.load()
        self.assertEqual(self.choose(origin='supplied'), ('accepted', None))

        def switch():
            self.player.getPlayingFile = Mock(return_value=URL)
            return URL

        self.player.getPlayingFile.side_effect = switch
        self.assertEqual(self.menu.cloud_callbacks.callback('onAVStarted')(), EventResult.STALE)
        self.player.getPlayingFile.assert_not_called()

    def test_cloud_rights_still_guard_samples_after_the_menu_closes(self):
        self.load()
        self.assertEqual(self.choose(origin='supplied'), ('accepted', None))
        handle = self.menu.cloud_callbacks
        self.assertEqual(handle.callback('onAVStarted')(), EventResult.ACCEPTED)
        self.rights.return_value = False
        self.assertEqual(handle.sample(40, 100)(), EventResult.TERMINAL)
        self.assertEqual(len(self.network.calls) - self.before, 3)

    def test_supplied_reference_uncertain_dispatch_never_falls_back_or_replays(self):
        self.load()
        self.player.play.side_effect = TimeoutError
        self.assertEqual(self.choose(origin='supplied'), ('start_uncertain', None))
        local = dict(identity=TITLE, fixture='/homefx-rehearsal/one.mkv', generation=self.generation, authorized=True)
        self.assertEqual(self.menu.choose(TITLE, local=[local], supplied=[], cloud=[], picker=lambda *_: 0),
                         ('busy', None))
        self.local.play.assert_not_called()
        self.assertEqual(self.choose(), ('busy', None))
        self.player.play.assert_called_once_with(item=URL)
        self.assertEqual(self.menu.cloud_callbacks.callback('onPlayBackStopped')(), EventResult.ACCEPTED)
        self.assertEqual(self.choose(lambda *_: -1), ('cancelled', None))

    def test_picker_cannot_switch_profile_even_when_generation_repeats(self):
        self.assertEqual(self.choose(lambda *_: setattr(self, 'owner', object()) or 0), ('cancelled', None))
        self.confirm.assert_not_called()
        self.player.play.assert_not_called()

    def test_refresh_margin_during_picker_or_confirmation_never_refreshes(self):
        def expire(*_):
            self.fixture.tick[0] = 3550
            return 0

        self.assertEqual(self.choose(expire), ('changed', None))
        self.fixture.tick[0] = 3500
        self.network.responses.extend([ACCOUNT, download_page([42], 1)])
        self.confirm.side_effect = lambda *_: expire() or (True, True)
        self.assertEqual(self.choose(), ('unavailable', None))
        self.player.play.assert_not_called()

    def test_title_change_during_confirmation_stops_before_readback(self):
        self.network.responses.extend([ACCOUNT, download_page([42], 1)])
        self.confirm.side_effect = lambda *_: self.title.update(episode=4) or (True, True)
        self.assertEqual(self.choose(), ('unavailable', None))
        self.player.play.assert_not_called()

    def test_approval_cannot_authorize_a_replaced_file(self):
        self.network.responses.extend([ACCOUNT, download_page([42], 1), download_page([43], 1)])
        self.assertEqual(self.choose(), ('unavailable', None))
        self.player.play.assert_not_called()

    def test_cancellation_must_be_explicitly_false_and_rights_explicitly_true(self):
        for state in (None, 0, True):
            self.cancelled = state
            self.assertNotEqual(self.choose()[0], 'accepted')
        self.cancelled = False
        self.network.responses.extend([ACCOUNT, download_page([42], 1)])
        self.rights.return_value = 1
        self.assertEqual(self.choose(), ('unavailable', None))
        self.player.play.assert_not_called()

    def test_same_generation_owner_loss_after_readback_blocks_dispatch(self):
        self.load()

        request = self.provider._api

        def replace(*args):
            result = request(*args)
            if len(self.network.calls) - self.before == 3:
                self.owner = object()
            return result

        self.provider._api = replace
        self.assertEqual(self.choose(), ('unavailable', None))
        self.player.play.assert_not_called()

    def test_guarded_provider_passes_existing_download_without_resolution_checkpoint(self):
        with TemporaryDirectory() as name:
            provider = DirectRestart(Path(name), self.provider)
            self.install(provider)
            self.load()
            self.assertEqual(self.choose(), ('accepted', None))
            self.player.play.assert_called_once_with(item=URL)
            self.assertEqual(provider.recovery(), 'idle')
            self.assertEqual(len(self.network.calls) - self.before, 3)

    def test_expiry_inside_account_or_download_entry_never_claims_refresh(self):
        for method in ('account', 'downloads'):
            with self.subTest(method=method):
                self.fixture.tick[0] = 3500
                before = len(self.network.calls)
                if method == 'downloads':
                    self.network.responses.append(ACCOUNT)
                read = getattr(CloudReads, method)

                def expire(session, **kwargs):
                    self.fixture.tick[0] = 3550
                    return read(session, **kwargs)

                with patch.object(CloudReads, method, expire):
                    self.assertNotEqual(self.choose()[0], 'accepted')
                self.assertEqual(len(self.network.calls) - before, int(method == 'downloads'))
                self.assertEqual(self.snapshot().generation, self.initial.generation)
        self.player.play.assert_not_called()

    def test_refresh_margin_on_first_page_blocks_second_page_and_prompt(self):
        self.network.responses.extend([ACCOUNT, download_page(range(1, 101), 101)])
        request = self.provider._api

        def expire(*args):
            result = request(*args)
            if len(self.network.calls) - self.before == 2:
                self.fixture.tick[0] = 3550
            return result

        self.provider._api = expire
        self.assertEqual(self.choose(), ('unavailable', None))
        self.assertEqual(len(self.network.calls) - self.before, 2)
        self.assertEqual(self.snapshot().generation, self.initial.generation)
        self.confirm.assert_not_called()
        self.player.play.assert_not_called()

    def test_loss_of_rights_between_readback_pages_stops_private_reads(self):
        first = download_page(range(1, 101), 101)
        second = download_page([101], 101)
        request = self.provider._api

        for guarded in (False, True):
            with self.subTest(guarded=guarded), TemporaryDirectory() as name:
                provider = DirectRestart(Path(name), self.provider) if guarded else self.provider
                self.install(provider)
                self.network.responses.extend([ACCOUNT, first, second, first])
                self.rights.reset_mock()
                self.rights.return_value = True
                self.confirm.reset_mock()

                before_consent = []

                def consent(*_):
                    before_consent.append(self.rights.call_count)
                    return True, True

                def revoke(*args):
                    result = request(*args)
                    if self.confirm.called:
                        self.rights.return_value = False
                    return result

                self.confirm.side_effect = consent
                self.provider._api = Mock(side_effect=revoke)
                self.assertEqual(self.choose(), ('unavailable', None))
                self.confirm.assert_called_once_with(TITLE, REFERENCE, 100)
                self.assertEqual(before_consent, [0])
                self.rights.assert_called_with(TITLE, REFERENCE)
                self.assertEqual(self.provider._api.call_count, 4)
                self.player.play.assert_not_called()
                if guarded:
                    self.assertEqual(provider.recovery(), 'idle')

    def test_manual_cloud_tracks_use_the_correlated_file_without_search_or_another_get(self):
        self.load()
        self.assertEqual(self.choose(), ('accepted', None))
        events = self.menu.cloud_callbacks
        self.player.getAvailableSubtitleStreams.return_value = [URL + '?private', 'ENG']
        self.player.setSubtitleStream.return_value = None
        picker = Mock(return_value=1)
        self.assertEqual(self.menu.select_subtitle(events, picker, requested=True), 'stale')
        self.assertEqual(events.callback('onAVStarted')(), EventResult.ACCEPTED)
        self.assertEqual(self.menu.select_subtitle(events, picker, requested=1), 'ignored')
        self.player.getAvailableSubtitleStreams.assert_not_called()
        self.assertEqual(self.menu.search_local_subtitles(events, self.fail, requested=True), 'stale')
        self.assertEqual(self.menu.select_subtitle(events, picker, requested=True, preferred='eng'), 'selected')
        picker.assert_called_once_with(('1. Unknown', '2. eng (preferred)'))
        self.player.setSubtitleStream.assert_called_once_with(1)
        self.assertEqual(len(self.network.calls) - self.before, 3)

    def test_same_generation_owner_change_during_cloud_picker_vetoes_selection(self):
        self.load()
        self.assertEqual(self.choose(origin='supplied'), ('accepted', None))
        events = self.menu.cloud_callbacks
        self.assertEqual(events.callback('onAVStarted')(), EventResult.ACCEPTED)
        self.player.getAvailableSubtitleStreams.return_value = ['eng']

        def switch(_):
            self.owner = object()
            return 0

        self.assertEqual(self.menu.select_subtitle(events, switch, requested=True), 'stale')
        self.player.setSubtitleStream.assert_not_called()
        self.assertEqual(len(self.network.calls) - self.before, 3)

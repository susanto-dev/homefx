"""Explicit synthetic saves from Video and provider-free offline recording."""
from hashlib import sha256
from unittest import TestCase
from unittest.mock import Mock

import test_trakt_episode_filter as episodes
from widget_fixtures import WidgetDirectoryFixture
from tools.episode_origin import EpisodeOrigin
from tools.list_origin import ListOrigin, ShowOrigin
from tools.native_playback import EventResult
from tools.offline_download import DownloadStore, PrivateStorage
from tools.widget_download import WidgetDownloads
from tools.widget_source import WidgetSource


DATA = b'invented movie'
DIGEST = sha256(DATA).hexdigest()


class WidgetDownloadTests(WidgetDirectoryFixture, TestCase):
    def setUp(self):
        super().setUp()
        ref = self.library.widget_sources()['items'][0]['ref']
        view = self.library.widget_list(ref)
        self.movie, self.show = ListOrigin(ref, view, 0), ShowOrigin(ref, view, 1)
        self.owner, self.key = object(), object()
        self.storage = PrivateStorage(1024)
        self.grant = Mock(side_effect=lambda title, episode, key: key is self.key)
        self.confirm = Mock(return_value=True)
        self.picker = Mock(return_value=0)
        self.open_offline()
        self.calls.clear()

    def open_offline(self, account='synthetic-a', generation=4):
        self.source = WidgetSource(generation, lambda: self.abort, lambda: generation, account=account)
        self.store = DownloadStore(self.storage, self.owner, lambda: self.owner)
        self.menu = WidgetDownloads(self.source, self.store, authorized=self.grant)

    def save(self, origin=None, requested=True, chunks=(DATA,)):
        return self.menu.save(origin or self.movie, requested=requested, rights_key=self.key,
                              size=len(DATA), digest=DIGEST, chunks=chunks, confirm=self.confirm)

    def choose(self, row, requested=True):
        return self.menu.choose(row, requested=requested, picker=self.picker)

    def test_reopen_without_saved_view_and_explicit_play_only(self):
        self.assertEqual(self.save(), 'saved')
        self.confirm.assert_called_once_with(self.movie.identity, len(DATA))
        self.assertEqual(self.source.recorded, ())
        self.open_offline()
        self.movie._guard = Mock(side_effect=ValueError)
        row, = self.menu.titles()
        self.assertEqual(row, self.movie.identity)
        self.assertEqual(self.choose(row, 1), 'ignored')
        self.assertEqual(self.source.recorded, ())
        self.store.fixture = Mock(wraps=self.store.fixture)
        self.assertEqual(self.choose(row), 'accepted')
        self.store.fixture.assert_called_once()
        self.assertEqual(self.choose(row), 'busy')
        self.assertEqual(len(self.source.recorded), 1)
        self.assertNotIn(self.source.recorded[0], repr(self.picker.call_args))
        self.picker.assert_called_once()
        handle = self.source.local_callbacks
        self.assertEqual(handle.callback('onAVStarted')(), EventResult.ACCEPTED)
        self.assertEqual(handle.callback('onPlayBackStopped')(), EventResult.ACCEPTED)
        self.assertIsNone(self.source.take_focus(handle, None, None))
        self.movie._guard.assert_not_called()
        self.assertEqual(self.calls, [])

    def test_episode_uses_its_own_grant_and_whole_show_cannot_start(self):
        self.assertEqual(self.save(self.show), 'invalid')
        data = episodes.EpisodeFilterTests()
        self.addCleanup(data.doCleanups)
        data.setUp()
        self.storage = PrivateStorage(1024)
        self.open_offline('synthetic-account')
        route = data.ref, data.item, 1, 'aired_unwatched'
        origin = EpisodeOrigin(route, data.library.widget_episodes(*route), 0)
        data.calls.clear()
        self.assertEqual(self.save(origin), 'saved')
        row, = self.menu.titles()
        self.assertEqual(row, origin.identity)
        self.assertEqual(self.choose(row), 'accepted')
        self.grant.assert_called_with(origin.identity, 103, self.key)
        self.assertFalse(data.calls)

    def test_no_chunks_before_confirmation_or_after_withdrawal(self):
        reads = []

        def chunks():
            reads.append(True)
            yield DATA

        self.assertEqual(self.save(requested=1, chunks=chunks()), 'ignored')
        self.confirm.assert_not_called()
        self.confirm.return_value = 1
        self.assertEqual(self.save(chunks=chunks()), 'cancelled')
        self.confirm.side_effect = lambda *_: self.preferences.save('synthetic-a', []) or True
        self.assertNotEqual(self.save(chunks=chunks()), 'saved')
        self.assertEqual(reads, [])
        self.assertEqual(self.menu.titles(), ())

    def test_mid_transfer_view_loss_does_not_publish_partial_entry(self):
        def chunks():
            yield DATA[:5]
            self.preferences.save('synthetic-a', [])
            yield DATA[5:]

        self.assertNotEqual(self.save(chunks=chunks()), 'saved')
        self.assertEqual(self.menu.titles(), ())
        self.assertEqual(self.source.recorded, ())

    def test_same_storage_cannot_rebind_account_or_generation(self):
        self.assertEqual(self.save(), 'saved')
        for account, generation in (('synthetic-b', 4), ('synthetic-a', 5)):
            with self.assertRaises(ValueError):
                self.open_offline(account, generation)

    def test_withdrawal_during_picker_denies_dispatch_and_blocks_reentry(self):
        self.assertEqual(self.save(), 'saved')
        row, = self.menu.titles()
        nested = []

        def revoke(*_):
            nested.append(self.choose(row))
            self.key = object()
            return 0

        self.picker.side_effect = revoke
        self.assertNotEqual(self.choose(row), 'accepted')
        self.assertEqual(nested, ['busy'])
        self.assertEqual(self.source.recorded, ())
        self.assertEqual(self.menu.titles(), ())

    def test_old_or_modified_row_cannot_dispatch_and_remove_requires_exact_confirmation(self):
        self.assertEqual(self.save(), 'saved')
        old, = self.menu.titles()
        row, = self.menu.titles()
        self.assertEqual(self.choose(old), 'unavailable')
        row['trakt_id'] = 11
        self.assertEqual(self.choose(row), 'unavailable')
        self.picker.assert_not_called()
        row, = self.menu.titles()
        self.assertEqual(self.menu.remove(row, requested=True, confirm=lambda _: 1), 'cancelled')
        self.assertEqual(self.menu.remove(row, requested=True, confirm=lambda _: True), 'removed')
        self.assertEqual(self.menu.titles(), ())

    def test_revoked_copy_remains_removable_in_private_management_after_reopen(self):
        self.assertEqual(self.save(), 'saved')
        self.key = object()
        self.open_offline()
        self.assertEqual(self.menu.titles(), ())
        row, = self.menu.titles(manage=True)
        self.assertEqual(self.choose(row), 'unavailable')
        self.picker.assert_not_called()
        self.assertEqual(self.menu.remove(row, requested=True, confirm=lambda _: True), 'removed')
        self.assertEqual(self.menu.titles(manage=True), ())
        self.assertFalse(self.calls)

    def test_recorder_vetoes_grant_loss_after_picker_before_hashing(self):
        self.assertEqual(self.save(), 'saved')
        row, = self.menu.titles()
        play = self.source._local.play
        self.store.fixture = Mock(wraps=self.store.fixture)

        def revoke(*, item):
            self.key = object()
            return play(item=item)

        self.source._local.play = revoke
        self.assertNotEqual(self.choose(row), 'accepted')
        self.store.fixture.assert_not_called()
        self.assertEqual(self.source.recorded, ())

    def test_active_supplied_recording_blocks_offline_selection(self):
        self.assertEqual(self.save(), 'saved')
        row, = self.menu.titles()
        result = self.source.discover(self.movie, requested=True, scope='supplied',
            local=None, cloud=None, picker=lambda *_: 0,
            supplied=lambda title: [dict(identity=title, generation=4, authorized=True,
                                         fixture='https://media.example/demo.mp4')])
        self.assertEqual(result, 'accepted')
        self.assertEqual(self.choose(row), 'busy')
        self.picker.assert_not_called()
        self.assertEqual(self.source.recorded, ())

    def test_replaced_owner_cannot_prompt_or_probe_grant_even_with_same_generation(self):
        self.owner = object()
        self.assertEqual(self.save(), 'unavailable')
        self.assertIsNone(self.menu.titles(manage=True))
        self.grant.assert_not_called()
        self.confirm.assert_not_called()

    def test_stop_before_final_verification_blocks_offline_recording(self):
        self.assertEqual(self.save(), 'saved')
        for deliver in (False, True):
            with self.subTest(deliver=deliver):
                self.open_offline()
                row, = self.menu.titles()
                play = self.source._local.play
                observed = []

                def interrupt(*, item):
                    event = self.source.local_callbacks.callback('onPlayBackStopped')
                    observed.append(event() if deliver else 'queued')
                    return play(item=item)

                self.source._local.play = interrupt
                status = self.choose(row)
                self.assertEqual(observed, [EventResult.ACCEPTED if deliver else 'queued'])
                self.assertEqual(self.source.recorded, ())
                self.assertEqual(status, 'start_uncertain')

"""R5 discovery from Home with synthetic readers, a local clock and recorders."""
from unittest import TestCase
from unittest.mock import Mock

from test_skin_source import FILE, MOVIE, local
from tools.skin_details import open_details
from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_source import SkinSource
from tools.skin_view import home_window
from tools.source_discovery import DiscoveryTiming


MEDIA = 'https://media.example/one.mp4'
HOST = 'https://host.example/one'
CLOUD = 'cloud:one'


class SkinDiscoveryTests(TestCase):
    def setUp(self):
        self.owner = ('viewer', 4)
        cards = (Title('movie', 7, 'First'), Title('movie', 8, 'Selected'))
        listing = Playlist(5, 'Private', 'viewer', True, cards)
        self.catalogue = PlaylistCatalogue(*self.owner, [listing], lambda: self.owner)
        self.rows = HomeRows(self.catalogue)
        self.rows.pin(5)
        self.window = home_window(self.rows, 202)
        self.selection = open_details(self.rows, self.window, 5, 'movie', 8)
        self.now = 0
        self.source = SkinSource(self.rows, lambda: False, clock=lambda: self.now)
        self.reads = []
        self.local = [local(MOVIE)]
        self.supplied = [local(MOVIE, MEDIA)]
        self.cloud = [local(MOVIE, CLOUD)]
        self.picker = Mock(return_value=0)

    def reader(self, name, elapsed, items):
        def read(title):
            self.reads.append((name, title.copy()))
            title.clear()  # A reader never owns the next reader's title.
            self.now += elapsed
            return items
        return read

    def discover(self, **changes):
        args = dict(selection=self.selection, identity=MOVIE.copy(), requested=True,
                    local=self.reader('local', 3, self.local), supplied=self.reader('supplied', 5, self.supplied),
                    cloud=self.reader('cloud', 100, self.cloud), picker=self.picker)
        return self.source.discover(**dict(args, **changes))

    def assert_no_dispatch(self):
        self.assertEqual((self.source.recorded, self.source.media_recorded), ((), ()))
        self.assertEqual((self.source.timing.automatic_calls, self.source.timing.manual_calls), (0, 0))

    def test_combined_menu_pays_reader_waits_only_then_dispatches_explicit_second_choice(self):
        def choose(*_):
            self.now += 5000
            return 1

        self.picker.side_effect = choose
        self.assertEqual(self.discover(), 'accepted')
        self.assertEqual(self.reads, [('local', MOVIE), ('supplied', MOVIE), ('cloud', MOVIE)])
        labels = (('local', 'local', 0), ('supplied', 'direct', 1), ('cloud', 'cloud', 2))
        self.picker.assert_called_once_with(labels, (), False)
        self.assertEqual(self.source.timing, DiscoveryTiming(first_match_ns=3, first_personal_ns=108,
                                                            first_selectable_ns=108, total_ns=108))
        self.assertEqual(self.source.recorded, ())
        self.assertEqual(self.source.media_recorded, (MEDIA,))

    def test_local_scope_skips_every_other_reader_and_requires_explicit_choice(self):
        self.assertEqual(self.discover(requested=1), 'ignored')
        self.assertEqual(self.discover(scope='external'), 'invalid')
        self.assertEqual(self.reads, [])
        self.assertEqual(self.discover(scope='local'), 'accepted')
        self.assertEqual(self.reads, [('local', MOVIE)])
        self.picker.assert_called_once_with((('local', 'local', 0),), (), False)
        self.assertEqual(self.source.recorded, (FILE,))
        self.assertEqual(self.source.media_recorded, ())
        self.assertEqual(self.source.timing, DiscoveryTiming(3, 3, 3, 3))

    def test_supplied_only_stop_restores_exact_movie_once_after_delivery(self):
        self.assertEqual(self.discover(scope='supplied'), 'accepted')
        self.assertEqual(self.source.timing, DiscoveryTiming(5, 5, 5, 5))
        self.assertEqual(self.source.media_recorded, (MEDIA,))
        handle = self.source.media_callbacks
        handle.callback('onAVStarted')()
        stop = handle.callback('onPlayBackStopped')
        self.assertIsNone(self.source.take_focus(handle))
        self.assertEqual(self.discover(scope='local'), 'busy')
        self.assertEqual(self.reads, [('supplied', MOVIE)])
        stop()
        self.assertEqual(self.source.take_focus(handle), (self.window, 0, 1))
        self.assertIsNone(self.source.take_focus(handle))
        self.assertEqual(self.discover(scope='local'), 'accepted')
        self.assertIsNone(self.source.take_focus(handle))
        self.assertEqual(self.source.recorded, (FILE,))

    def test_host_and_cloud_choices_cannot_resolve_or_fall_back_to_local(self):
        self.supplied = [local(MOVIE, HOST)]
        for scope, route in (('supplied', 'host'), ('cloud', 'cloud')):
            self.reads.clear()
            self.picker.reset_mock()
            self.assertEqual(self.discover(scope=scope), 'unavailable')
            self.assertEqual(self.reads, [(scope, MOVIE)])
            self.picker.assert_called_once_with(((scope, route, 0),), (), False)
            self.assert_no_dispatch()
        self.picker.return_value = 1
        self.assertEqual(self.discover(), 'unavailable')
        self.assert_no_dispatch()

    def test_missing_or_failed_supplied_read_never_broadens_scope(self):
        self.supplied = []
        self.assertEqual(self.discover(scope='supplied'), 'empty')
        self.assertEqual(self.reads, [('supplied', MOVIE)])
        self.picker.assert_not_called()
        self.reads.clear()
        failed = Mock(side_effect=TimeoutError('private'))
        self.picker.return_value = -1
        self.assertEqual(self.discover(scope='supplied', supplied=failed), 'cancelled')
        failed.assert_called_once_with(MOVIE)
        self.picker.assert_called_once_with((), ('supplied',), False)
        self.assertEqual(self.reads, [])
        self.assert_no_dispatch()

    def test_reader_and_picker_reentry_cannot_open_another_menu(self):
        nested = []

        def reader(title):
            nested.append(self.discover(scope='local'))
            return self.supplied

        def picker(*_):
            nested.append(self.discover(scope='cloud'))
            return 0

        self.assertEqual(self.discover(scope='supplied', supplied=reader, picker=picker), 'accepted')
        self.assertEqual(nested, ['busy', 'busy'])
        self.assertEqual(self.reads, [])
        self.assertEqual(self.source.media_recorded, (MEDIA,))

    def test_later_reader_cannot_reuse_an_earlier_withdrawn_local_grant(self):
        def revoke(_):
            self.local[0]['authorized'] = False
            return []

        self.assertNotEqual(self.discover(cloud=revoke), 'accepted')
        self.assertFalse(self.local[0]['authorized'])
        self.picker.assert_not_called()
        self.assert_no_dispatch()

    def test_picker_cannot_replace_supplied_media_after_the_viewer_saw_it(self):
        def swap(*_):
            self.supplied[0]['fixture'] = 'https://media.example/other.mp4'
            return 0

        self.assertNotEqual(self.discover(scope='supplied', picker=swap), 'accepted')
        self.assertNotEqual(self.supplied[0]['fixture'], MEDIA)
        self.assert_no_dispatch()

    def test_revoked_card_in_picker_cannot_record(self):
        def revoke(*_):
            self.catalogue.revoke(5)
            return 0

        self.assertNotEqual(self.discover(scope='supplied', picker=revoke), 'accepted')
        self.assert_no_dispatch()

    def test_profile_change_in_first_reader_stops_the_remaining_checks(self):
        def replace(_):
            self.owner = ('another', 4)
            return self.local

        self.assertNotEqual(self.discover(local=replace), 'accepted')
        self.assertEqual(self.owner, ('another', 4))
        self.assertEqual(self.reads, [])
        self.picker.assert_not_called()
        self.assert_no_dispatch()

    def test_terminal_capture_or_recorder_replacement_during_last_check_vetoes_append(self):
        for scope in ('local', 'supplied'):
            for event in ('capture', 'deliver', 'replace'):
                with self.subTest(scope=scope, event=event):
                    self.check_dispatch(scope, event)

    def check_dispatch(self, scope, event):
        # Find the last cancellation check before the selected recorder appends.
        attr = '_recorder' if scope == 'local' else '_media'
        calls = 0
        interrupted = []

        def run(limit=None):
            nonlocal calls
            calls = 0

            def cancel():
                nonlocal calls
                handle = self.source.local_callbacks if scope == 'local' else self.source.media_callbacks
                if handle is not None and not recorder.items:
                    calls += 1
                    if calls == limit:
                        interrupted.append(handle)
                        if event == 'replace':
                            setattr(self.source, attr, type(recorder)())
                        else:
                            deliver = handle.callback('onPlayBackStopped')
                            if event == 'deliver':
                                deliver()
                return False

            self.source = SkinSource(self.rows, cancel)
            recorder = getattr(self.source, attr)
            return self.discover(scope=scope), recorder

        self.assertEqual(run()[0], 'accepted')
        result, original = run(calls)
        self.assertEqual(len(interrupted), 1)
        self.assertNotEqual(result, 'accepted')
        self.assertIsNone(original.confirm)
        self.assertEqual(original.items, [])
        self.assert_no_dispatch()
        self.assertIsNone(self.source.take_focus(interrupted[0]))

    def test_cancel_and_revoke_at_the_final_probes_block_both_boundaries(self):
        # Calibrate the last profile and cancellation probes before each UI
        # action, then interrupt the same journey precisely at those points.
        for scope in ('local', 'supplied'):
            for revoke in (False, True):
                with self.subTest(scope=scope, revoke=revoke):
                    self.check_boundaries(scope, revoke)

    def check_boundaries(self, scope, revoke):
        boundaries = []
        checks = 0

        def checking():
            nonlocal checks
            # The recorder accepts only a plain list under the capture lock.
            if not self.source.recorded and not self.source.media_recorded:
                checks += 1

        def picker(*_):
            boundaries.append(checks)
            return 0

        def run(limit):
            nonlocal checks
            boundaries.clear()

            def profile():
                if not revoke:
                    checking()
                return self.owner

            def cancelled():
                if not revoke:
                    return limit is not None and checks >= limit
                checking()
                if checks == limit:
                    catalogue.revoke(5)
                return False

            listing = Playlist(5, 'Private', 'viewer', True, (Title('movie', 8, 'Selected'),))
            catalogue = PlaylistCatalogue('viewer', 4, [listing], profile)
            self.rows = HomeRows(catalogue)
            self.rows.pin(5)
            self.selection = open_details(self.rows, home_window(self.rows, 202), 5, 'movie', 8)
            self.source = SkinSource(self.rows, cancelled)
            checks = 0
            return self.discover(scope=scope, picker=picker)

        self.assertEqual(run(None), 'accepted')
        before_pick, before_record = boundaries[0], checks
        self.assertNotEqual(run(before_pick), 'accepted')
        self.assertEqual(boundaries, [])
        self.assertNotEqual(run(before_record), 'accepted')
        self.assertEqual(boundaries, [before_pick])
        self.assert_no_dispatch()

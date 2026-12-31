"""Source Selection text and choices through the offline Home remote."""
from unittest import TestCase
from unittest.mock import Mock

from test_skin_discovery import CLOUD, HOST, MEDIA
from test_skin_source import FILE, MOVIE, SECOND, local
from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_remote import HomeRemote
from tools.skin_source import SkinSource
from tools.skin_source_picker import SourceMenu, source_picker


class SourcePickerTests(TestCase):
    def setUp(self):
        scope = ('viewer', 4)
        listing = Playlist(7, 'Private', 'viewer', True, (Title('movie', 8, 'Sample'),))
        rows = HomeRows(PlaylistCatalogue(*scope, [listing], lambda: scope))
        rows.pin(7)
        self.remote = HomeRemote(rows)
        self.card = self.remote.press('down')
        self.panel = self.remote.press('select').panel
        self.now = 0
        self.stop = False
        self.source = SkinSource(rows, lambda: self.stop, clock=lambda: self.now)
        self.prompt = Mock(return_value=-1)

    def reader(self, elapsed, *fixtures):
        def read(title):
            self.assertEqual(title, MOVIE)
            self.now += elapsed
            return [local(title, fixture) for fixture in fixtures]
        return read

    def request(self, **changes):
        readers = dict(local=self.reader(4_000_000, FILE, SECOND),
                       supplied=self.reader(6_000_000, HOST, CLOUD, MEDIA),
                       cloud=self.reader(90_000_000, CLOUD, 'cloud:two'))
        readers.update(changes)
        return self.remote.request_sources(self.panel, self.source, requested=True,
                                           picker=source_picker(self.source, self.prompt), **readers)

    def test_direct_choice_after_unavailable_links_maps_back_to_original_and_returns_focus(self):
        def select(menu):
            self.now += 8_000_000_000
            return 2

        self.prompt.side_effect = select
        self.assertEqual(self.request(), 'accepted')
        self.prompt.assert_called_once_with(SourceMenu(
            ('Local file 1', 'Local file 2', 'Supplied link 3'),
            ('Supplied host links unavailable here (1)', 'Supplied RD Cloud links unavailable here (1)',
             'RD Cloud items unavailable here (1)'),
            'First match in 4 ms · Sources checked in 100 ms'))
        self.assertEqual(self.source.timing.total_ns, 100_000_000)
        self.assertEqual(self.source.recorded, ())
        self.assertEqual(self.source.media_recorded, (MEDIA,))
        handle = self.source.media_callbacks
        handle.callback('onPlayBackStopped')()
        self.assertEqual(self.remote.take_focus(handle), self.card)

    def test_partial_failure_preserves_known_choices_and_never_displays_exception(self):
        self.prompt.return_value = 1
        failed = Mock(side_effect=TimeoutError('private locator'))
        self.assertEqual(self.request(supplied=failed, cloud=self.reader(0)), 'accepted')
        self.prompt.assert_called_once_with(SourceMenu(
            ('Local file 1', 'Local file 2'), ('Could not check supplied links',), 'Sources checked in 4 ms'))
        self.assertEqual(self.source.recorded, (SECOND,))
        self.assertEqual(self.source.media_recorded, ())

    def test_scoped_unavailable_and_failed_reads_leave_only_back(self):
        other = Mock()
        for reader, notice in ((self.reader(400, CLOUD), 'RD Cloud items unavailable here (1)'),
                               (self.reader(400, FILE), 'Could not check RD Cloud')):
            self.prompt.reset_mock()
            self.assertEqual(self.request(scope='cloud', local=other, supplied=other, cloud=reader), 'cancelled')
            self.prompt.assert_called_once_with(SourceMenu((), (notice,), 'Sources checked in <1 ms'))
        self.prompt.reset_mock()
        self.assertEqual(self.request(scope='cloud', local=other, supplied=other, cloud=self.reader(0)), 'empty')
        self.prompt.assert_not_called()
        other.assert_not_called()
        self.assertEqual((self.source.recorded, self.source.media_recorded), ((), ()))

    def test_nonplayable_matches_and_timeout_offer_no_implicit_selection(self):
        self.prompt.return_value = 0
        self.assertEqual(self.request(local=self.reader(3), supplied=self.reader(5, HOST),
                                      cloud=Mock(side_effect=TimeoutError('private'))), 'unavailable')
        self.prompt.assert_called_once_with(SourceMenu(
            (), ('Could not check RD Cloud', 'Supplied host links unavailable here (1)'),
            'Sources checked in <1 ms'))
        self.assertEqual((self.source.recorded, self.source.media_recorded), ((), ()))
        self.assertEqual((self.source.timing.automatic_calls, self.source.timing.manual_calls), (0, 0))

    def test_invalid_clock_never_claims_zero_wait_or_absence(self):
        self.assertEqual(self.request(scope='local', local=self.reader(-1, FILE)), 'cancelled')
        self.prompt.assert_called_once_with(SourceMenu(
            (), ('Could not check local media',), 'Source check time unavailable'))

    def test_back_errors_and_raw_direct_index_never_substitute_another_row(self):
        for answer in (-1, None, False, True, 4, -2, 'search'):
            self.prompt.return_value = answer
            expected = 'cancelled' if answer is None or answer == -1 else 'unavailable'
            self.assertEqual(self.request(), expected)
        self.prompt.side_effect = RuntimeError('private')
        self.assertEqual(self.request(), 'unavailable')
        self.assertEqual((self.source.recorded, self.source.media_recorded), ((), ()))
        self.assertEqual(self.remote.press('back'), self.card)

    def test_shutdown_during_explicit_single_choice_still_vetoes_dispatch(self):
        def shutdown(menu):
            self.stop = True
            return 0

        self.prompt.side_effect = shutdown
        self.assertEqual(self.request(scope='local', local=self.reader(0, FILE)), 'cancelled')
        self.prompt.assert_called_once_with(SourceMenu(('Local file 1',), (), 'Sources checked in 0 ms'))
        self.assertEqual((self.source.recorded, self.source.media_recorded), ((), ()))

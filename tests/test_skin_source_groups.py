"""Personal group choices on the synthetic tab bar, before any source reads."""
from datetime import datetime, timezone
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock

from test_native_series import row
from test_skin_discovery import CLOUD, MEDIA
from test_skin_source import EPISODE, FILE, MOVIE, local
from tools.skin_episodes import SeriesSnapshot
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_restart import SavedHome
from tools.skin_tabs import SkinTabs


class SourceGroupTests(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.owner = ('viewer', 4)
        titles = Title('movie', 8, 'Sample'), Title('show', 8, 'Sample Show')
        listing = Playlist(5, 'Private', 'viewer', True, titles)
        catalogue = PlaylistCatalogue(*self.owner, [listing], lambda: self.owner)
        self.editor = SavedHome(folder.name, catalogue)
        self.editor.rows.pin(5)
        self.cancelled = False
        self.tabs = SkinTabs(self.editor, cancelled=lambda: self.cancelled)
        self.video = self.tabs.video
        self.group = Mock(return_value=0)
        self.prompt = Mock(return_value=0)
        self.reads = []
        self.results = dict(local=FILE, supplied=MEDIA, cloud=CLOUD)

    def open(self, search=None):
        if search is None:
            self.card = self.tabs.press('down')
        else:
            self.tabs.press('right')
            self.tabs.press('right')
            self.tabs.press('down')
            self.tabs.active.edit(search, 'Sample')
            self.card = self.tabs.active.flush()
        self.panel = self.tabs.press('select').panel

    def read(self, group):
        def reader(title):
            self.reads.append((group, title))
            return [local(title, self.results[group])]
        return reader

    def request(self, **changes):
        options = dict(panel=self.panel, requested=True, group_prompt=self.group, prompt=self.prompt,
                       local=self.read('local'), supplied=self.read('supplied'), cloud=self.read('cloud'))
        return self.video.request(**dict(options, **changes))

    def check_return(self, result):
        status, handle = result
        self.assertEqual(status, 'accepted')
        handle.callback('onAVStarted')()
        handle.callback('onPlayBackStopped')()
        self.assertEqual(self.video.take_focus(handle), self.card)
        self.assertIsNone(self.video.take_focus(handle))

    def test_default_all_reads_in_order_without_group_prompt(self):
        self.open()
        self.check_return(self.request(group_prompt=None))
        self.group.assert_not_called()
        self.assertEqual(self.reads, [('local', MOVIE), ('supplied', MOVIE), ('cloud', MOVIE)])
        self.prompt.assert_called_once()
        self.assertEqual(self.prompt.call_args.args[0].choices, ('Local file 1', 'Supplied link 1'))

    def test_home_local_only_locks_remote_before_any_read(self):
        self.open()
        observed = []

        def choose(labels):
            observed.append((labels, self.reads.copy(), self.tabs.press('back').state,
                             self.tabs.active.press('back').state, self.request()))
            return 0

        self.group.side_effect = choose
        self.check_return(self.request())
        self.assertEqual(observed, [(('Local media', 'Supplied links', 'RD Cloud'), [],
                                     'busy', 'busy', ('busy', None))])
        self.assertEqual(self.reads, [('local', MOVIE)])
        self.assertEqual(self.video._source.recorded, (FILE,))
        self.prompt.assert_called_once()

    def test_search_supplied_only_and_separate_source_choice(self):
        self.open(402)
        self.group.return_value = 1
        self.prompt.return_value = -1
        self.assertIsNone(self.request()[1])
        self.assertEqual(self.video._source.media_recorded, ())
        self.assertIs(self.tabs.active.panel, self.panel)
        self.prompt.return_value = 0
        self.check_return(self.request())
        self.assertEqual(self.reads, [('supplied', MOVIE)] * 2)
        self.assertEqual(self.video._source.media_recorded, (MEDIA,))
        self.assertEqual((self.group.call_count, self.prompt.call_count), (2, 2))

    def test_unsupported_empty_or_failed_cloud_never_broadens_scope(self):
        self.open()
        self.group.return_value = 2
        self.prompt.return_value = -1
        self.assertIsNone(self.request()[1])
        self.assertEqual(self.reads, [('cloud', MOVIE)])
        menu = self.prompt.call_args.args[0]
        self.assertEqual((menu.choices, menu.notices), ((), ('RD Cloud items unavailable here (1)',)))
        self.prompt.reset_mock()
        self.reads.clear()

        empty = Mock(return_value=[])
        self.assertEqual(self.request(cloud=empty), ('empty', None))
        empty.assert_called_once_with(MOVIE)
        self.prompt.assert_not_called()

        failed = Mock(side_effect=TimeoutError)
        self.assertIsNone(self.request(cloud=failed)[1])
        failed.assert_called_once_with(MOVIE)
        self.prompt.assert_called_once()
        menu = self.prompt.call_args.args[0]
        self.assertEqual((menu.choices, menu.notices), ((), ('Could not check RD Cloud',)))
        self.assertEqual(self.reads, [])
        self.assertEqual((self.video._source.recorded, self.video._source.media_recorded), ((), ()))
        self.assertEqual(self.group.call_count, 3)

    def test_home_row_removed_during_group_choice_vetoes_reads(self):
        self.open()

        def remove(labels):
            self.editor.rows.unpin(5)
            return 0

        before = self.editor.rows.revision
        self.assertIsNone(self.request(group_prompt=remove)[1])
        self.assertIsNot(self.editor.rows.revision, before)
        self.prompt.assert_not_called()
        self.assertEqual(self.reads, [])

    def test_invalid_answers_back_and_shutdown_do_no_work(self):
        self.open()
        self.assertEqual(self.request(requested=1), ('ignored', None))
        self.assertEqual(self.request(scope='local'), ('invalid', None))
        self.assertEqual(self.request(group_prompt=True), ('invalid', None))
        self.cancelled = True
        self.assertEqual(self.request(), ('cancelled', None))
        self.cancelled = False
        self.group.assert_not_called()
        for answer in (True, 0.0, 'local', -2, 3, -1, None):
            self.group.return_value = answer
            self.assertEqual(self.request(), ('cancelled' if answer in (-1, None) else 'invalid', None))
        self.group.side_effect = RuntimeError('private')
        self.assertEqual(self.request(), ('unavailable', None))

        def cancel(labels):
            self.cancelled = True
            return 0

        self.group.side_effect = cancel
        self.assertEqual(self.request(), ('cancelled', None))
        self.prompt.assert_not_called()
        self.assertEqual(self.reads, [])

    def test_replaced_panel_or_profile_rejected_before_dialog(self):
        self.open()
        old = self.panel
        self.tabs.press('back')
        self.panel = self.tabs.press('select').panel
        self.assertEqual(self.request(panel=old), ('invalid', None))
        self.owner = ('viewer', 5)
        self.assertIsNone(self.request()[1])
        self.group.assert_not_called()
        self.prompt.assert_not_called()
        self.assertEqual(self.reads, [])

    def test_profile_changed_in_search_dialog_vetoes_reads(self):
        self.open(402)

        def switch(labels):
            self.owner = ('other', 4)
            return 1

        self.assertIsNone(self.request(group_prompt=switch)[1])
        self.assertEqual(self.owner, ('other', 4))
        self.prompt.assert_not_called()
        self.assertEqual(self.reads, [])

    def test_episode_must_remain_selected_and_available_across_dialog(self):
        self.open(403)
        self.assertEqual(self.request(), ('invalid', None))
        self.group.assert_not_called()
        view = SeriesSnapshot(*self.owner, datetime(2026, 12, 1, tzinfo=timezone.utc),
                              [row(EPISODE, False, 44)])
        self.assertTrue(self.tabs.active.choose_episode(self.panel, lambda: view, lambda _: 0))
        self.panel = self.tabs.active.panel

        def withdraw(labels):
            view.series.clear()
            return 0

        self.assertIsNone(self.request(group_prompt=withdraw)[1])
        self.assertEqual(view.series, [])
        self.prompt.assert_not_called()
        self.assertEqual(self.reads, [])

    def test_episode_withdrawn_between_group_and_reader_never_reaches_reader(self):
        self.open(403)
        view = SeriesSnapshot(*self.owner, datetime(2026, 12, 1, tzinfo=timezone.utc),
                              [row(EPISODE, False, 44)])
        self.assertTrue(self.tabs.active.choose_episode(self.panel, lambda: view, lambda _: 0))
        self.panel = self.tabs.active.panel
        calls = []

        def probe():
            if self.group.called:
                calls.append(1)
                if len(calls) == 4:
                    view.series.clear()
            return False

        self.video._source._cancelled = probe
        self.assertEqual(self.request(), ('cancelled', None))
        self.assertFalse(view.series)
        self.assertEqual(self.reads, [])
        self.prompt.assert_not_called()
        self.assertFalse(self.video._source.recorded)

    def test_current_episode_still_reaches_only_selected_reader(self):
        self.open(403)
        view = SeriesSnapshot(*self.owner, datetime(2026, 12, 1, tzinfo=timezone.utc),
                              [row(EPISODE, False, 44)])
        self.assertTrue(self.tabs.active.choose_episode(self.panel, lambda: view, lambda _: 0))
        self.panel = self.tabs.active.panel
        self.check_return(self.request())
        self.assertEqual(self.reads, [('local', EPISODE)])

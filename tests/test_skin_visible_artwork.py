"""Render only the card strip actually on screen after remote input."""
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from tools.skin_artwork import Artwork
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_restart import SavedHome
from tools.skin_tabs import SkinTabs


class VisibleArtworkTests(TestCase):
    def setUp(self):
        self.scope = ('viewer', 2)
        self.probe = Mock(side_effect=lambda: self.scope)
        self.items = tuple(Title('movie', i, f'Night {i}') for i in range(1, 24))
        self.catalogue = PlaylistCatalogue(*self.scope, [Playlist(1, 'Row', 'viewer', True, self.items)],
                                           self.probe)
        editor = SavedHome(self.enterContext(TemporaryDirectory()), self.catalogue)
        editor.rows.pin(1)
        self.tabs = SkinTabs(editor)
        self.press = self.tabs.press
        self.read = Mock(side_effect=lambda kind, key: key)
        self.cancelled = Mock(return_value=False)

    def render(self, view, first=0, count=4):
        return self.tabs.artwork(view, first=first, count=count, read=self.read, cancelled=self.cancelled)

    def search(self):
        for key in ('right', 'right', 'down'):
            self.press(key)
        self.tabs.active.edit(401, 'Night')
        return self.tabs.active.flush()

    def test_rapid_home_moves_only_load_final_strip_in_focus_order(self):
        old = self.press('down')
        for _ in range(10):
            view = self.press('right')
        self.assertEqual(self.render(old), Artwork('stale'))
        self.read.assert_not_called()
        with patch.object(self.catalogue, 'preview') as preview:
            self.probe.reset_mock()
            self.assertEqual(self.render(view, 8), Artwork('ready', (None,) * 8 + (9, 10, 11, 12) + (None,) * 8))
            self.assertEqual(self.probe.call_count, 20)
            self.assertEqual([c.args[1] for c in self.read.call_args_list], [11, 10, 12, 9])
            preview.assert_not_called()
        self.assertEqual(self.press('select').panel.title, 'Night 11')

    def test_short_final_page_and_explicit_results_never_rescan_or_wrap(self):
        self.search()
        self.press('down')
        self.press('select', fixture=self.items)
        view = self.tabs.active.jump(2)
        with (patch.object(self.catalogue, 'search_titles') as search,
              patch('tools.skin_unified_search._trakt_page') as lookup):
            self.assertEqual(self.render(view), Artwork('ready', (21, 22, 23)))
            self.assertEqual(self.read.call_count, 3)
            search.assert_not_called()
            lookup.assert_not_called()

    def test_invalid_range_and_offscreen_focus_cannot_fall_back_to_whole_page(self):
        view = self.search()
        for first, count in ((-1, 4), (1, 4), (0, 0), (0, 21), (False, 4), (0, True), (0, None)):
            self.assertEqual(self.render(view, first, count), Artwork('stale'))
        self.read.assert_not_called()
        self.assertEqual(self.render(view, count=1), Artwork('ready', (1,) + (None,) * 19))
        self.read.assert_called_once_with('movie', 1)

    def test_cancel_and_profile_loss_discard_partial_strip_without_losing_input_lock(self):
        view = self.search()
        self.cancelled.side_effect = [False, True]
        self.assertEqual(self.render(view), Artwork('cancelled'))
        self.read.assert_called_once()
        view = self.press('right')
        self.cancelled.side_effect = None
        nested = []

        def change(kind, key):
            nested.extend([self.press('back').state, self.render(view).state])
            self.scope = ('other', 3)
            return key

        self.read.side_effect = change
        self.assertEqual(self.render(view), Artwork('stale'))
        self.assertEqual(nested, ['busy', 'busy'])
        self.assertEqual(self.press('right').state, 'selection_lost')

    def deliver(self, ticket):
        return self.tabs.flush_artwork(ticket, read=self.read, cancelled=self.cancelled)

    def test_latest_home_viewport_wins_delayed_notifications_on_the_same_card(self):
        self.press('down')
        for _ in range(4):
            view = self.press('right')
        self.probe.reset_mock()
        tickets = [self.tabs.queue_artwork(view, first=i, count=5) for i in range(5)]
        self.assertTrue(all(ticket is not None for ticket in tickets))
        for ticket in reversed(tickets[:-1]):
            self.assertEqual(self.deliver(ticket), Artwork('stale'))
        self.read.assert_not_called()
        self.probe.assert_not_called()
        self.assertEqual(self.deliver(tickets[-1]), Artwork('ready', (None,) * 4 + tuple(range(5, 10)) + (None,) * 11))
        self.assertEqual(self.deliver(tickets[-1]), Artwork('stale'))
        self.assertEqual(self.read.call_count, 5)
        self.assertEqual(self.press('select').panel.title, 'Night 5')

    def test_search_scroll_reads_only_final_page_and_releases_edited_query(self):
        from weakref import ref
        import gc

        view = self.search()
        with patch.object(self.catalogue, 'search_titles', wraps=self.catalogue.search_titles) as scan:
            tickets = []
            for _ in range(22):
                view = self.press('right')
                tickets.append(self.tabs.queue_artwork(view, first=max(0, view.card - 3), count=4))
            for ticket in tickets[:-1]:
                self.assertEqual(self.deliver(ticket), Artwork('stale'))
            self.assertEqual(self.deliver(tickets[-1]), Artwork('ready', (21, 22, 23)))
            self.assertEqual(self.read.call_count, 3)
            scan.assert_called_once()
        self.read.reset_mock()
        ticket = self.tabs.queue_artwork(view, first=0, count=4)
        previous = ref(view)
        self.tabs.active.edit(401, 'other')
        del view
        gc.collect()
        self.assertIsNone(previous())
        self.assertEqual(self.deliver(ticket), Artwork('stale'))
        self.read.assert_not_called()

    def test_exit_immediate_render_and_cancellation_retire_pending_strip(self):
        view = self.press('down')
        ticket = self.tabs.queue_artwork(view, first=0, count=4)
        self.assertEqual(self.render(view).state, 'ready')
        self.assertEqual(self.deliver(ticket), Artwork('stale'))
        self.read.reset_mock()
        ticket = self.tabs.queue_artwork(view, first=0, count=4)
        self.cancelled.return_value = True
        self.assertEqual(self.deliver(ticket), Artwork('cancelled'))
        self.assertEqual(self.deliver(ticket), Artwork('stale'))
        ticket = self.tabs.queue_artwork(view, first=0, count=4)
        self.press('back')
        self.press('down')
        self.assertEqual(self.deliver(ticket), Artwork('stale'))
        self.read.assert_not_called()

    def test_queued_strip_checks_access_at_delivery_and_excludes_nested_events(self):
        view = self.search()
        ticket = self.tabs.queue_artwork(view, first=0, count=4)
        nested = []

        def withdraw(kind, key):
            nested.append((self.tabs.queue_artwork(view, first=0, count=1), self.deliver(ticket).state))
            self.catalogue.revoke(1)
            return key

        self.read.side_effect = withdraw
        self.assertEqual(self.deliver(ticket), Artwork('stale'))
        self.assertEqual(nested, [(None, 'busy')])
        self.read.assert_called_once()
        self.assertEqual(self.press('right').state, 'selection_lost')

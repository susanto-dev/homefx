"""Bound visible Home work and discard private labels across interrupted reads."""
from unittest import TestCase
from unittest.mock import patch

from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_view import home_window


class WindowTests(TestCase):
    def setUp(self):
        self.scope = ('viewer', 1)
        items = tuple(Title('show' if i % 2 else 'movie', i + 1, f'Title [B]{i}') for i in range(100))
        self.lists = [Playlist(i, f'Row {i}', 'viewer', True, items) for i in range(1, 101)]
        self.catalogue = self.snapshot()
        self.rows = HomeRows(self.catalogue)
        for row in self.lists:
            self.rows.pin(row.id)

    def snapshot(self):
        return PlaylistCatalogue('viewer', 1, self.lists, lambda: self.scope)

    def test_full_catalogue_only_opens_visible_pages_and_continues_by_id(self):
        with patch.object(self.catalogue, 'preview', wraps=self.catalogue.preview) as read:
            window = home_window(self.rows, 203)
            self.assertEqual([call.args[0] for call in read.call_args_list], [1, 2])
            self.assertEqual([len(row.cards) for row in window.rows], [20, 20])
            for row in window.rows:
                self.assertTrue(all(kind == 'show' and '[' not in label for kind, _, label in row.cards))
            self.rows.move(3, 99)
            last = home_window(self.rows, 203, first=window.next_id)
            self.assertEqual([row.list_id for row in last.rows], [3])
            self.assertIsNone(last.next_id)
            self.assertEqual(read.call_count, 3)

    def test_distant_window_resolves_only_visible_headers_and_continuation(self):
        self.rows.hide(92)
        original = self.catalogue._home_headers
        returned = []

        def project(*args):
            headers, missing = original(*args)
            returned.append([row.id for row in headers])
            return headers, missing

        with patch.object(self.catalogue, '_home_headers', side_effect=project):
            window = home_window(self.rows, 202, first=91, count=2)
        self.assertEqual(returned, [[91, 93, 94]])
        self.assertEqual(([row.list_id for row in window.rows], window.next_id), ([91, 93], 94))
        self.assertEqual(len(self.rows.home('movie')), 99)
        self.assertEqual(home_window(self.rows, 202, first=92).state, 'selection_lost')

    def test_filtered_anchor_distinguishes_missing_selection_from_empty_tab(self):
        lists = [Playlist(i, 'Row', 'viewer', True, (Title(kind, i, 'Title'),))
                 for i, kind in enumerate(('movie', 'show', 'movie'), 1)]
        rows = HomeRows(PlaylistCatalogue('viewer', 1, lists, lambda: self.scope))
        for item in lists:
            rows.pin(item.id)
        for first in (1, 3, 4):
            self.assertEqual(home_window(rows, 203, first=first).state, 'selection_lost')
        self.assertEqual(home_window(rows, 202, first=1, count=1).next_id, 3)
        rows.hide(2)
        self.assertEqual(home_window(rows, 203, first=2).state, 'empty')

    def test_one_pin_lookup_per_stable_screen_with_fresh_pages(self):
        with patch.object(self.catalogue, '_home_headers', wraps=self.catalogue._home_headers) as headers, \
                patch.object(self.catalogue, 'find', wraps=self.catalogue.find) as find, \
                patch.object(self.catalogue, 'preview', wraps=self.catalogue.preview) as preview:
            first = home_window(self.rows, 201, count=4)
            self.assertEqual(([row.list_id for row in first.rows], first.next_id), ([1, 2, 3, 4], 5))
            self.assertEqual((headers.call_count, preview.call_count), (1, 4))
            second = home_window(self.rows, 202, first=first.next_id, count=1)
            self.assertEqual(second.rows[0].list_id, 5)
            self.assertTrue(all(card[0] == 'movie' for card in second.rows[0].cards))
            self.assertEqual((headers.call_count, preview.call_count), (2, 5))
            find.assert_not_called()

    def test_sparse_home_reads_only_visible_pins_and_prunes_hidden_withdrawal(self):
        rows = HomeRows(self.catalogue)
        for key in (90, 12, 47):
            rows.pin(key)
        rows.hide(12)
        revision = rows.revision
        checks = []

        def probe():
            checks.append(True)
            if len(checks) == 2:
                self.catalogue.revoke(12)
            return self.scope

        self.catalogue._probe = probe
        with patch.object(self.catalogue, 'find') as find:
            window = home_window(rows, 201, count=1)
            find.assert_not_called()
        self.assertEqual((window.rows[0].list_id, window.next_id), (90, 47))
        self.assertIsNot(rows.revision, revision)
        self.assertIs(window.revision, rows.revision)
        self.assertEqual([row.id for row, _ in rows.settings()], [90, 47])

    def test_empty_home_still_retires_on_account_loss(self):
        rows = HomeRows(self.catalogue)
        self.scope = ('viewer', 2)
        self.assertEqual(home_window(rows, 201).state, 'unavailable')
        self.scope = ('viewer', 1)
        self.assertEqual(home_window(rows, 201).state, 'unavailable')

    def test_withdrawal_while_reading_page_discards_window_even_for_hidden_pin(self):
        self.rows.hide(100)
        original = self.rows.open_row

        def read(*args, **kwargs):
            items = original(*args, **kwargs)
            self.catalogue.revoke(100)
            return items

        with patch.object(self.rows, 'open_row', side_effect=read):
            window = home_window(self.rows, 201, count=1)
        self.assertEqual((window.state, window.rows, window.next_id), ('unavailable', (), None))
        self.assertEqual(len(self.rows.settings()), 99)

    def test_final_profile_probe_withdraws_continuation_or_expires_view(self):
        for expire in (False, True):
            with self.subTest(expire=expire):
                catalogue = self.snapshot()
                rows = HomeRows(catalogue)
                for key in (1, 2, 3):
                    rows.pin(key)
                checks = []

                def probe():
                    checks.append(True)
                    if len(checks) == limit:
                        if expire:
                            return ('other', 1)
                        catalogue.revoke(3)
                    return self.scope

                catalogue._probe = probe
                limit = None
                self.assertEqual(home_window(rows, 201).next_id, 3)
                limit = len(checks)
                checks.clear()
                window = home_window(rows, 201)
                self.assertEqual((window.state, window.rows, window.next_id), ('unavailable', (), None))
                if not expire:
                    self.assertIsNone(home_window(rows, 201).next_id)

    def test_lost_anchor_and_invalid_window_never_open_neighbours(self):
        self.rows.hide(1)
        with patch.object(self.catalogue, 'preview') as read:
            self.assertEqual(home_window(self.rows, 101, first=1).state, 'selection_lost')
            for count in (True, 0, 5):
                self.assertEqual(home_window(self.rows, 101, count=count).state, 'invalid')
            read.assert_not_called()

    def test_pending_window_discards_earlier_rows_when_access_changes(self):
        original = self.rows.open_row

        def read(key, kind, *, page=1):
            items = original(key, kind, page=page)
            if key == 2:
                self.catalogue.revoke(1)
            return items

        with patch.object(self.rows, 'open_row', side_effect=read):
            window = home_window(self.rows, 201)
        self.assertEqual((window.state, window.rows, window.next_id), ('unavailable', (), None))

    def test_same_headers_after_refresh_cannot_mix_card_snapshots(self):
        original = self.rows.open_row

        def refresh(key, kind, *, page=1):
            items = original(key, kind, page=page)
            self.rows.refresh(self.snapshot())
            return items

        with patch.object(self.rows, 'open_row', side_effect=refresh):
            window = home_window(self.rows, 201)
        self.assertEqual((window.state, window.rows), ('unavailable', ()))

"""Drive Home with remote keys against synthetic, guarded playlists."""
from unittest import TestCase
from unittest.mock import patch

from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, PlaylistError, Title
from tools.skin_remote import HomeRemote, RemoteView


class RemoteTests(TestCase):
    def setUp(self):
        self.scope = ('viewer', 1)
        self.items = tuple(Title(kind, key, f'[B]{kind} {key}') for key in range(1, 51)
                           for kind in ('movie', 'show'))
        self.load([Playlist(key, f'Row {key}', 'viewer', True, self.items) for key in range(1, 5)])

    def load(self, lists):
        self.catalogue = PlaylistCatalogue(*self.scope, lists, lambda: self.scope)
        self.rows = HomeRows(self.catalogue)
        for row in lists:
            self.rows.pin(row.id)
        self.remote = HomeRemote(self.rows)

    def press(self, *keys):
        for key in keys:
            view = self.remote.press(key)
        return view

    def position(self, view):
        self.assertEqual(view.state, 'card')
        row = view.window.rows[view.row]
        return view.control, row.list_id, view.window.page, view.card, *row.cards[view.card][:2]

    def test_one_down_opens_only_two_visible_rows_and_select_alone_opens_details(self):
        self.load([Playlist(i, f'Row {i}', 'viewer', True, self.items) for i in range(1, 101)])
        with patch.object(self.catalogue, 'preview', wraps=self.catalogue.preview) as read:
            with patch('tools.skin_remote.details_panel', side_effect=AssertionError):
                first = self.press('down')
            self.assertEqual(self.position(first), (201, 1, 1, 0, 'movie', 1))
            self.assertEqual([call.args[0] for call in read.call_args_list], [1, 2])
            self.assertEqual([len(row.cards) for row in first.window.rows], [20, 20])
            self.assertEqual(first.window.next_id, 3)
            self.assertIsNone(first.panel)
            read.reset_mock()
            details = self.press('select')
            self.assertEqual([call.args[0] for call in read.call_args_list], [1, 2])
        self.assertEqual((details.state, details.panel.title), ('details', '(B)movie 1'))
        self.assertEqual(self.press('back'), first)
        self.assertEqual(self.press('back'), RemoteView('tab'))

    def test_filter_shortcut_needs_no_mixed_page_before_down(self):
        with patch.object(self.catalogue, 'preview', wraps=self.catalogue.preview) as read:
            self.assertEqual(self.press('select', 'left'), RemoteView('filter', 203))
            read.assert_not_called()
            self.assertEqual(self.position(self.press('down')), (203, 1, 1, 0, 'show', 1))
            self.assertEqual([call.args for call in read.call_args_list], [(1, 'show'), (2, 'show')])

    def test_arrows_reuse_only_the_visible_pages_and_recheck_the_profile(self):
        self.load([Playlist(i, f'Row {i}', 'viewer', True, self.items) for i in range(1, 101)])
        self.press('down')
        with (patch.object(self.catalogue, 'preview', wraps=self.catalogue.preview) as read,
              patch.object(self.catalogue, '_probe', wraps=self.catalogue._probe) as probe):
            last = self.press(*(['right'] * 19))
            self.assertEqual(self.position(last), (201, 1, 1, 19, 'show', 10))
            self.assertEqual(self.press('down', 'right', 'left', 'up'), last)
            read.assert_not_called()
            self.assertEqual(probe.call_count, 2 * 23)
            self.assertEqual(self.position(self.press('right')), (201, 1, 2, 0, 'movie', 11))
            read.assert_called_once_with(1, 'all', page=2)
            read.reset_mock()
            self.assertEqual(self.position(self.press('left')), self.position(last))
            read.assert_called_once_with(1, 'all', page=1)

    def test_crossing_a_window_reloads_only_the_destination_and_up_restores_the_card(self):
        previous = self.press('down', 'down', 'right')
        with patch.object(self.catalogue, 'preview', wraps=self.catalogue.preview) as read:
            self.assertEqual(self.position(self.press('down')), (201, 3, 1, 0, 'movie', 1))
            self.assertEqual([call.args[0] for call in read.call_args_list], [3, 4])
            read.reset_mock()
            self.assertEqual(self.press('up'), previous)
            self.assertEqual([call.args[0] for call in read.call_args_list], [1, 2])

    def test_down_revisits_long_rows_in_one_press_each_without_reading_intermediate_pages(self):
        self.load([Playlist(i, f'Row {i}', 'viewer', True, self.items) for i in range(1, 101)])
        self.press('select', 'left', *(['down'] * 98))
        middle = self.press('down', *(['right'] * 42))
        last = self.press('down', *(['right'] * 25))
        self.assertEqual(self.position(last), (203, 100, 2, 5, 'show', 26))
        self.assertEqual(self.press('up'), middle)
        self.press('up', 'right')
        with patch.object(self.catalogue, 'preview', wraps=self.catalogue.preview) as read:
            self.assertEqual(self.press('down'), middle)
            read.assert_called_once_with(99, 'show', page=3)
            read.reset_mock()
            self.assertEqual(self.press('down'), last)
            read.assert_called_once_with(100, 'show', page=2)

    def test_revisiting_a_visible_card_rechecks_access_without_previewing_again(self):
        first = self.press('down')
        second = self.press('down', 'right', 'right')
        self.assertEqual(self.press('up'), first)
        with (patch.object(self.catalogue, 'preview') as read,
              patch.object(self.catalogue, '_probe', wraps=self.catalogue._probe) as probe):
            self.assertEqual(self.press('down'), second)
            self.assertEqual(probe.call_count, 2)
            read.assert_not_called()
        # Paging the upper row changes the window containing the current card.
        upper = self.press('up', *(['right'] * 20))
        self.assertEqual(self.press('down'), second)
        self.assertEqual(self.press('up'), upper)

    def test_leaving_cards_clears_remembered_rows(self):
        for exit_key in ('up', 'back'):
            with self.subTest(exit_key=exit_key):
                self.remote = HomeRemote(self.rows)
                second = self.press('down', 'down')
                self.press('right', 'up', exit_key)
                self.assertEqual(self.press('down', 'down'), second)

    def test_hiding_a_remembered_row_retires_all_positions(self):
        self.press('down', 'down', *(['right'] * 22), 'up')
        self.rows.hide(2)
        with patch.object(self.catalogue, 'preview') as read:
            self.assertEqual(self.press('down'), RemoteView('selection_lost'))
            read.assert_not_called()
        self.assertEqual(self.position(self.press('down', 'down')), (201, 3, 1, 0, 'movie', 1))

    def test_display_changes_cannot_supply_a_label_or_target_for_the_next_arrow(self):
        first = self.press('down')
        object.__setattr__(first.window.rows[0], 'heading', 'Changed')
        object.__setattr__(first.window.rows[0], 'cards', (('show', 50, 'Changed'),))
        object.__setattr__(first.window, 'page', 9)
        second = self.press('right')
        self.assertEqual(self.position(second), (201, 1, 1, 1, 'show', 1))
        self.assertEqual(second.window.rows[0].heading, 'Row 1 · viewer · Private')
        self.assertEqual(self.press('select').panel.title, '(B)show 1')

    def test_final_profile_check_can_withdraw_a_visible_or_hidden_pin(self):
        for target in (1, 2, 4):
            with self.subTest(target=target):
                self.load([Playlist(i, f'Row {i}', 'viewer', True, self.items) for i in range(1, 5)])
                self.rows.hide(4)
                self.press('down')

                nested = []

                def probe(key=target, result=nested):
                    if current.call_count == 2:
                        result.append(self.press('right'))
                        self.catalogue.revoke(key)
                    return self.scope

                with patch.object(self.catalogue, '_probe', side_effect=probe) as current:
                    self.assertEqual(self.press('right'), RemoteView('selection_lost'))
                self.assertEqual(nested, [RemoteView('busy')])
                self.assertEqual(self.press('select'), RemoteView('filter', 201))

    def test_profile_loss_during_an_arrow_retires_the_window_even_if_the_profile_returns(self):
        self.press('down')
        with patch.object(self.catalogue, '_probe', side_effect=[self.scope, ('viewer', 2)]):
            self.assertEqual(self.press('left'), RemoteView('selection_lost'))
        self.assertEqual(self.press('down'), RemoteView('unavailable', 201))

    def test_refresh_replacing_the_same_ids_discards_prior_labels(self):
        self.press('down')
        changed = Playlist(1, 'New label', 'viewer', True, (Title('movie', 1, 'New title'),))
        self.rows.refresh(PlaylistCatalogue(*self.scope, [changed], lambda: self.scope))
        self.assertEqual(self.press('right'), RemoteView('selection_lost'))
        row = self.press('down').window.rows[0]
        self.assertEqual(row.heading, 'New label · viewer · Private')
        self.assertEqual(row.cards, (('movie', 1, 'New title'),))

    def test_reorder_during_a_probe_cannot_restore_the_previous_row_by_position(self):
        self.press('down', 'down')

        def probe():
            if current.call_count == 2:
                self.rows.move(3, 0)
            return self.scope

        with patch.object(self.catalogue, '_probe', side_effect=probe) as current:
            self.assertEqual(self.press('up'), RemoteView('selection_lost'))
        self.assertEqual(self.position(self.press('down')), (201, 3, 1, 0, 'movie', 1))

    def test_two_visible_pins_among_a_hundred_never_preview_the_hidden_ones(self):
        self.load([Playlist(i, f'Row {i}', 'viewer', True, self.items) for i in range(1, 101)])
        for key in range(1, 101):
            if key not in (13, 92):
                self.rows.hide(key)
        self.rows.move(92, 0)
        with patch.object(self.catalogue, 'preview', wraps=self.catalogue.preview) as read:
            first = self.press('down')
            self.assertEqual(self.position(first), (201, 92, 1, 0, 'movie', 1))
            self.assertEqual([call.args[0] for call in read.call_args_list], [92, 13])
            self.assertIsNone(first.window.next_id)
            self.assertEqual(self.position(self.press('down')), (201, 13, 1, 0, 'movie', 1))
            self.assertEqual({call.args[0] for call in read.call_args_list}, {92, 13})

    def test_up_recovers_filters_and_back_tracks_exact_filtered_row_and_page(self):
        for direction, control, kind in [('right', 202, 'movie'), ('left', 203, 'show')]:
            with self.subTest(kind=kind):
                self.assertEqual(self.press('down', 'up', direction), RemoteView('filter', control))
                first = self.press('down')
                self.assertEqual(self.position(first), (control, 1, 1, 0, kind, 1))
                page = self.press('down', *(['right'] * 21))
                self.assertEqual(self.position(page), (control, 2, 2, 1, kind, 22))
                self.assertEqual(len(page.window.rows), 1)
                self.assertEqual(self.press('select').panel.title, f'(B){kind} 22')
                self.assertEqual(self.press('back'), page)
                self.assertEqual(self.position(self.press('down')), (control, 3, 1, 0, kind, 1))
                self.assertEqual(self.press('up'), page)
                self.assertEqual(self.position(self.press('left', 'left')), (control, 2, 1, 19, kind, 20))
                self.assertEqual(self.press('up'), first)
                self.assertEqual(self.press('up', 'up'), RemoteView('tab'))

    def test_mixed_cards_with_same_number_and_last_full_page_do_not_wrap(self):
        self.load([Playlist(7, 'Mixed', 'viewer', True, self.items[:20])])
        first = self.press('down')
        self.assertEqual(self.press('left'), first)
        self.assertEqual(self.position(self.press('right')), (201, 7, 1, 1, 'show', 1))
        self.assertEqual(self.press('select').panel.title, '(B)show 1')
        last = self.press('back', *(['right'] * 18))
        self.assertEqual(self.position(last), (201, 7, 1, 19, 'show', 10))
        self.assertEqual(self.press('right'), last)
        self.assertEqual(self.press('down'), last)

    def test_empty_filter_stays_reachable_and_hidden_or_empty_rows_are_skipped(self):
        self.load([Playlist(6, 'Empty', 'viewer', True, ()),
                   Playlist(8, 'Hidden', 'viewer', True, self.items),
                   Playlist(3, 'Movies', 'viewer', True, self.items[:1])])
        self.rows.hide(8)
        self.assertEqual(self.position(self.press('down')), (201, 3, 1, 0, 'movie', 1))
        self.assertEqual(self.press('up', 'left', 'down'), RemoteView('empty', 203))
        self.assertEqual(self.position(self.press('right', 'down')), (201, 3, 1, 0, 'movie', 1))

    def test_reorder_revocation_and_profile_switch_clear_the_whole_display(self):
        self.press('down', 'down', 'select')
        self.rows.move(2, 0)
        self.assertEqual(self.press('back'), RemoteView('selection_lost'))
        self.press('down', 'right')
        self.catalogue.revoke(2)
        self.assertEqual(self.press('down'), RemoteView('selection_lost'))
        self.press('down', 'select')
        self.scope = ('other', 2)
        self.assertEqual(self.press('back'), RemoteView('selection_lost'))
        self.assertEqual(self.press('down'), RemoteView('unavailable', 201))

    def test_withdrawn_second_card_row_cannot_pull_a_neighbour_into_details(self):
        self.press('down', 'down')
        self.catalogue.revoke(2)
        with patch.object(self.catalogue, 'preview') as read:
            self.assertEqual(self.press('select'), RemoteView('selection_lost'))
            read.assert_not_called()

    def test_nested_input_during_scroll_cannot_skip_a_row_or_restore_withdrawn_labels(self):
        self.press('down', 'down')
        original = self.catalogue.preview

        def withdraw(key, *args, **kwargs):
            if key == 3:
                self.assertEqual(self.press('down'), RemoteView('busy'))
                self.catalogue.revoke(2)
            return original(key, *args, **kwargs)

        with patch.object(self.catalogue, 'preview', side_effect=withdraw):
            self.assertEqual(self.press('down'), RemoteView('selection_lost'))

    def test_tab_handoff_and_invalid_input_never_open_a_page(self):
        with patch.object(self.catalogue, 'preview') as read:
            for key, control in [('left', 104), ('right', 102)]:
                remote = HomeRemote(self.rows)
                with self.assertRaisesRegex(PlaylistError, '^invalid_key$'):
                    remote.press(True)
                self.assertEqual(remote.press(key), RemoteView('tab', control))
                self.assertEqual(remote.press('down'), RemoteView('closed'))
            read.assert_not_called()

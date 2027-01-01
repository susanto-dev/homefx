"""Find Previous stays within the current guarded My List preview."""
from unittest import TestCase
from unittest.mock import patch

import test_skin_row_find_next as forward
from tools.skin_home import HomeRows
from tools.skin_list_remote import ListRemote, ListView
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title


class ListPreviousTests(TestCase):
    def test_reverse_wrap_reaches_last_of_1983_in_one_step_and_one_destination_read(self):
        case = forward.RowFindNextTests()
        for backwards in (False, True):
            remote = case.open_row(ListRemote)
            first = remote.find_title('Night')
            case.probe.reset_mock()
            with (patch.object(case.source, 'preview', wraps=case.source.preview) as read,
                  patch.object(remote, 'find_title', wraps=remote.find_title) as keyboard):
                steps = 1 if backwards else 1982
                advance = remote.find_previous if backwards else remote.find_next
                for _ in range(steps):
                    last = advance()
                self.assertEqual(case.position(last), (100, 1983))
                self.assertEqual(last.focus, 2)
                self.assertEqual(read.call_count, 1 if backwards else 99)
                self.assertEqual(case.probe.call_count, 6 if backwards else 4360)
                keyboard.assert_not_called()
            self.assertEqual(remote.find_next(), first)

    def test_filtered_duplicate_numbers_keep_their_kind_and_exact_slot_in_both_directions(self):
        items = tuple(Title(kind, i, 'Harbor' if i in (1, 21, 23) else 'Bay')
                      for i in range(1, 24) for kind in ('movie', 'show'))
        source = PlaylistCatalogue('viewer', 1, [Playlist(1, 'List', 'viewer', True, items)],
                                   lambda: ('viewer', 1))
        rows = HomeRows(source)
        remote = ListRemote(rows)
        for key in ('down', 'right', 'right', 'down', 'select'):
            remote.press(key)
        first = remote.find_title('HARBOR')
        with patch.object(source, 'preview', wraps=source.preview) as read:
            last = remote.find_previous()
            middle = remote.find_previous()
            self.assertEqual(remote.find_next(), last)
            self.assertEqual(remote.find_next(), first)
            self.assertEqual([call.kwargs['page'] for call in read.call_args_list], [2, 1])
        self.assertEqual([(v.page, v.focus, v.preview.cards[v.focus][:2]) for v in (first, middle, last)],
                         [(1, 0, ('show', 1)), (2, 0, ('show', 21)), (2, 2, ('show', 23))])
        self.assertEqual(remote.pin(last.preview).state, 'invalid')
        self.assertEqual(rows.settings(), ())
        remote.filter_preview(302)
        self.assertEqual(remote.find_previous(), ListView('invalid'))

    def test_single_hit_cancelled_picker_and_miss_never_move_to_a_neighbour(self):
        remote = forward.RowFindNextTests().open_row(ListRemote)
        self.assertEqual(remote.find_previous().state, 'invalid')
        only = remote.find_title('Night 1983')
        remote.pick_title(lambda *_: None)
        self.assertEqual(remote.find_previous(), only)
        self.assertFalse(remote.find_title('Missing').matched)
        self.assertEqual(remote.find_previous().state, 'invalid')
        remote.find_title('Night')
        remote.press('right')
        self.assertEqual(remote.find_previous().state, 'invalid')
        remote.close()
        self.assertEqual(remote.find_previous().state, 'closed')

    def test_nested_input_and_withdrawal_during_reverse_wrap_discard_the_query(self):
        case = forward.RowFindNextTests()
        remote = case.open_row(ListRemote)
        remote.find_title('Night')
        nested = []

        def revoke():
            nested.append(remote.find_previous().state)
            case.source.revoke(1)
            return case.scope

        case.probe.side_effect = revoke
        self.assertEqual(remote.find_previous().state, 'selection_lost')
        self.assertEqual(set(nested), {'busy'})
        self.assertEqual(remote.find_previous().state, 'invalid')
        self.assertEqual(remote.find_next().state, 'invalid')

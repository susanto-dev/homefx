"""Recover the preceding title in a synthetic Home pin without another query."""
from unittest import TestCase
from unittest.mock import patch

import test_skin_remote as home
import test_skin_row_find_next as find
from tools.skin_remote import HomeRemote, RemoteView


class PreviousHomeTests(TestCase):
    def test_wrap_to_last_in_one_step_and_forward_to_the_original_first(self):
        case = find.RowFindNextTests()
        remote = case.open_row(HomeRemote)
        first = remote.find_title('Night 198')
        self.assertEqual(case.position(first), (10, 198))
        case.probe.reset_mock()
        with patch.object(case.source, 'preview', wraps=case.source.preview) as read:
            for _ in range(4):
                last = remote.find_next()
            self.assertEqual(case.position(last), (100, 1983))
            self.assertEqual((read.call_count, case.probe.call_count), (2, 28))
            self.assertEqual(remote.find_next(), first)

            case.probe.reset_mock()
            read.reset_mock()
            self.assertEqual(remote.find_previous(), last)
            self.assertEqual(case.probe.call_count, 10)
            read.assert_called_once_with(1, 'all', page=100)
            self.assertEqual(remote.find_next(), first)
            self.assertEqual([case.position(remote.find_previous()) for _ in range(5)],
                             [(100, 1983), (100, 1982), (100, 1981), (99, 1980), (10, 198)])

    def test_mixed_row_reverses_only_matching_shows_and_keeps_details_return(self):
        case = home.RemoteTests()
        case.setUp()
        case.press('select', 'left', 'down')
        remote = case.remote
        first = remote.find_title('2')
        self.assertEqual(case.position(first), (203, 1, 1, 1, 'show', 2))
        last = remote.find_previous()
        self.assertEqual(case.position(last), (203, 1, 3, 1, 'show', 42))
        case.press('select')
        self.assertEqual(remote.find_previous(), RemoteView('invalid'))
        self.assertEqual(case.press('back'), last)
        self.assertEqual(case.position(remote.find_previous()), (203, 1, 2, 11, 'show', 32))
        self.assertEqual(remote.find_next(), last)
        self.assertEqual(case.position(remote.find_next()), case.position(first))
        self.assertEqual(remote.find_previous(), last)

    def test_single_hit_miss_movement_and_close(self):
        case = find.RowFindNextTests()
        remote = case.open_row(HomeRemote, prefix='ß' * 128)
        self.assertEqual(remote.find_previous(), RemoteView('invalid'))
        remote.find_title('ß' * 128)
        self.assertEqual(case.position(remote.find_previous()), (100, 1983))
        only = remote.find_title('1983')
        self.assertEqual(remote.find_previous(), only)
        self.assertFalse(remote.find_title('missing').matched)
        self.assertEqual(remote.find_previous(), RemoteView('invalid'))
        remote.find_title('1983')
        remote.press('left')
        self.assertEqual(remote.find_previous(), RemoteView('invalid'))
        remote.close()
        self.assertEqual(remote.find_previous(), RemoteView('closed'))

    def test_withdrawal_during_reverse_match_or_destination_hides_every_card(self):
        for tick in (4, 10):
            case = find.RowFindNextTests()
            remote = case.open_row(HomeRemote)
            remote.find_title('Night 198')
            case.probe.reset_mock()
            nested = []

            def withdraw():
                if case.probe.call_count == tick:
                    nested.append(remote.find_previous())
                    case.source.revoke(1)
                return case.scope

            case.probe.side_effect = withdraw
            self.assertEqual(remote.find_previous(), RemoteView('selection_lost'))
            self.assertEqual(nested, [RemoteView('busy')])
            self.assertEqual(remote.find_previous(), RemoteView('invalid'))

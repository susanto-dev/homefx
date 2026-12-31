"""Media changes inside a pinned Home row, including a distant focused title."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import Mock, patch

import test_skin_remote as home
import test_skin_remote_source as video
from tools.skin_playlists import Playlist, Title
from tools.skin_remote import RemoteView


class HomeFilterRowTests(TestCase):
    def setUp(self):
        self.case = home.RemoteTests()
        self.case.setUp()

    def test_one_change_reaches_same_movie_as_reopening_pin_100_and_finding_again(self):
        case = self.case
        cards = tuple(Title(kind, i, f'{kind} {i}') for i in range(1, 1001) for kind in ('show', 'movie'))
        lists = [Playlist(i, f'Row {i}', 'viewer', True, cards[:2]) for i in range(1, 100)]
        lists.append(Playlist(100, 'Last', 'viewer', True, cards))
        case.load(lists)
        remote = case.remote

        def open_mixed():
            case.press('select')
            remote.pick_row(Mock(side_effect=[9, 9]))
            mixed = remote.find_title('movie 999')
            self.assertEqual(case.position(mixed), (201, 100, 100, 17, 'movie', 999))
            probes.reset_mock()
            read.reset_mock()

        with (patch.object(case.catalogue, 'current', wraps=case.catalogue.current) as probes,
              patch.object(case.catalogue, 'preview', wraps=case.catalogue.preview) as read):
            open_mixed()
            case.press('back', 'select', 'right')
            prompt = Mock(side_effect=[9, 9])
            remote.pick_row(prompt)
            baseline = remote.find_title('movie 999')
            self.assertEqual((prompt.call_count, read.call_count, probes.call_count), (2, 2, 22))
            case.press('back')
            open_mixed()
            movies = remote.filter_row(202)
            self.assertEqual(movies, replace(baseline, matched=None))
            self.assertEqual(case.position(movies), (202, 100, 50, 18, 'movie', 999))
            self.assertEqual(probes.call_count, 10)
            read.assert_called_once_with(100, 'movie', page=50)
            self.assertEqual(case.press('select', 'back'), movies)
            self.assertEqual(case.position(remote.filter_row(201)), (201, 100, 100, 17, 'movie', 999))

    def test_different_kind_with_same_id_cannot_inherit_selection_even_after_row_return(self):
        case = self.case
        case.press('down', 'down')
        remote = case.remote
        hidden = remote.filter_row(203)
        self.assertEqual((hidden.window.rows[0].list_id, hidden.control, hidden.card), (2, 203, None))
        self.assertEqual(case.press('select'), hidden)
        self.assertEqual(case.press('down', 'up'), hidden)
        read = Mock()
        self.assertEqual(remote.artwork(hidden, read=read, cancelled=lambda: False).state, 'stale')
        self.assertEqual(remote.visit_folder(snapshot=read, read_list=read, show=read), RemoteView('invalid'))
        read.assert_not_called()
        self.assertEqual(remote.pick_title(lambda *_: None), hidden)
        paged = remote.pick_page(lambda *_: 1)
        self.assertEqual((paged.window.page, paged.card), (2, None))
        self.assertEqual(case.press('select'), paged)
        self.assertIsNone(remote.filter_row(201).card)
        self.assertEqual(case.position(case.press('right')), (201, 2, 1, 0, 'movie', 1))
        self.assertEqual(case.press('up'), RemoteView('filter', 201))

    def test_find_and_explicit_recording_restore_only_the_new_filtered_slot(self):
        case = video.RemoteSourceTests()
        case.setUp()
        case.press('down', 'down')
        remote = case.remote
        remote.find_title('One')
        filtered = remote.filter_row(202)
        self.assertEqual((filtered.window.page, filtered.card), (2, 1))
        case.reader.assert_not_called()
        panel = case.press('select').panel
        self.assertEqual(remote.filter_row(201), RemoteView('invalid'))
        self.assertEqual(case.request(panel), 'accepted')
        handle = case.source.local_callbacks
        self.assertEqual(remote.filter_row(201), RemoteView('busy'))
        handle.callback('onPlayBackStopped')()
        self.assertEqual(remote.take_focus(handle), filtered)
        self.assertIsNone(remote.take_focus(handle))
        self.assertEqual(case.press('up'), RemoteView('filter', 202))

    def test_empty_destination_never_moves_to_another_pin_and_miss_stays_inactive(self):
        case = self.case
        case.load([Playlist(7, 'Movies', 'viewer', True, case.items[:1]),
                   Playlist(8, 'Mixed', 'viewer', True, case.items)])
        remote = case.remote
        self.assertEqual(remote.filter_row(202), RemoteView('invalid'))
        initial = case.press('down')
        self.assertEqual(remote.filter_row(203), initial)
        for control in (True, 202.0, 302):
            self.assertEqual(remote.filter_row(control), RemoteView('invalid'))
        self.assertFalse(remote.find_title('absent').matched)
        self.assertIsNone(remote.filter_row(202).card)
        self.assertIsNone(case.press('select').panel)
        self.assertTrue(remote.find_title('movie').matched)

    def test_withdrawal_during_header_offset_or_destination_loses_the_window(self):
        for tick in (2, 4, 10):
            with self.subTest(tick=tick):
                case = self.case
                case.load([Playlist(i, 'Row', 'viewer', True, case.items) for i in (1, 2)])
                case.press('down')
                count = 0

                def withdraw():
                    nonlocal count
                    count += 1
                    if count == tick:
                        case.catalogue.revoke(2)
                    return case.scope

                case.catalogue._probe = withdraw
                self.assertEqual(case.remote.filter_row(202), RemoteView('selection_lost'))
                self.assertEqual(case.remote.filter_row(201), RemoteView('invalid'))

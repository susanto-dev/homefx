"""Find a title within the active Home pin, without opening it or starting Video."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import Mock, patch

import test_skin_remote as home
import test_skin_remote_source as video
from tools.skin_playlists import Playlist, Title
from tools.skin_remote import RemoteView


class HomeFindTests(TestCase):
    def setUp(self):
        case = self.case = home.RemoteTests()
        case.setUp()

    def test_last_page_matches_1982_steps_with_one_destination_read(self):
        case = self.case
        titles = tuple(Title('movie', i, f'Night {i}') for i in range(1, 1984))
        case.load([Playlist(1, 'List', 'viewer', True, titles)])
        case.press('down')
        with (patch.object(case.catalogue, 'current', wraps=case.catalogue.current) as probes,
              patch.object(case.catalogue, 'preview', wraps=case.catalogue.preview) as read):
            target = case.press(*['right'] * 1982)
            self.assertEqual((probes.call_count, read.call_count), (4558, 99))
            case.press('back', 'down')
            probes.reset_mock()
            read.reset_mock()
            found = case.remote.find_title(' night 1983 ')
            self.assertEqual(found, replace(target, matched=True))
            self.assertEqual(case.position(found), (201, 1, 100, 2, 'movie', 1983))
            self.assertEqual(probes.call_count, 10)
            read.assert_called_once_with(1, 'all', page=100)

    def test_filtered_selection_after_stop_restores_exact_title_and_previous_pin(self):
        case = video.RemoteSourceTests()
        case.setUp()
        first = case.press('select', 'right', 'down')
        case.press('down')
        target = case.remote.find_title('One')
        self.assertEqual((target.control, target.window.page, target.card), (202, 2, 1))
        self.assertEqual(target.window.rows[0].cards[1][:2], ('movie', 8))
        case.reader.assert_not_called()
        self.assertIsNone(case.remote.panel)
        panel = case.press('select').panel
        self.assertEqual(case.remote.find_title('One'), RemoteView('invalid'))
        self.assertEqual(case.request(panel), 'accepted')
        handle = case.source.local_callbacks
        handle.callback('onAVStarted')()
        stop = handle.callback('onPlayBackStopped')
        self.assertEqual(case.remote.find_title('One'), RemoteView('busy'))
        self.assertIsNone(case.remote.take_focus(handle))
        stop()
        self.assertEqual(case.remote.take_focus(handle), target)
        self.assertIsNone(case.remote.take_focus(handle))
        self.assertEqual(case.press('up'), first)
        case.reader.assert_called_once_with(video.MOVIE)

    def test_repeat_wrap_and_details_return_respect_the_shows_filter(self):
        case = self.case
        case.press('select', 'left', 'down')
        find = case.remote.find_title
        first = find(' 2')
        self.assertEqual(case.position(first), (203, 1, 1, 1, 'show', 2))
        second = find('2')
        self.assertEqual(case.position(second), (203, 1, 1, 11, 'show', 12))
        self.assertEqual(case.press('select', 'back'), second)
        self.assertEqual([case.position(find('2'))[-1] for _ in range(12)], [*range(20, 30), 32, 42])
        self.assertEqual(case.position(find('2')), case.position(first))
        last = find('show 50')
        self.assertEqual(case.position(last), (203, 1, 3, 9, 'show', 50))
        self.assertEqual(find('SHOW 50'), last)
        self.assertEqual(case.position(find('show 1'))[-1], 1)
        self.assertIsNone(case.press('right').matched)

    def test_miss_keeps_slot_without_opening_decorating_or_visiting_previous_card(self):
        case = self.case
        find = case.remote.find_title
        self.assertEqual(find('movie'), RemoteView('invalid'))
        case.press('select', 'right', 'down')
        hit = find('movie 27')
        miss = find('show 27')
        self.assertEqual(miss, replace(hit, matched=False))
        self.assertEqual(case.press('select'), miss)
        self.assertIsNone(case.remote.panel)
        self.assertEqual(case.remote.pick_title(lambda *_: -1), miss)
        read = Mock()
        self.assertEqual(case.remote.artwork(miss, read=read, cancelled=lambda: False).state, 'stale')
        self.assertEqual(case.remote.visit_folder(snapshot=read, read_list=read, show=read), RemoteView('invalid'))
        read.assert_not_called()
        self.assertEqual(find('movie 27'), hit)

    def test_loss_during_header_scan_match_or_destination_drops_private_window(self):
        for tick in (2, 4, 10):
            with self.subTest(tick=tick):
                case = self.case
                case.load([Playlist(i, 'Row', 'viewer', True, case.items) for i in (1, 2)])
                case.press('down')
                calls = 0

                def current():
                    nonlocal calls
                    calls += 1
                    if calls == tick:
                        case.catalogue.revoke(2)
                    return case.scope

                case.catalogue._probe = current
                self.assertEqual(case.remote.find_title('movie 50'), RemoteView('selection_lost'))
                self.assertIsNone(case.remote.panel)
                self.assertEqual(case.remote.find_title('movie 50'), RemoteView('invalid'))

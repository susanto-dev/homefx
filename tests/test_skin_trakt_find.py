"""Find an exact card in the already open synthetic response, including Video return."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import Mock, patch

import test_skin_search_remote as search_case
from tools import skin_unified_search as search
from tools.skin_playlists import Title
from tools.skin_search_remote import SearchView


class TraktFindTests(TestCase):
    def setUp(self):
        flow = self.flow = search_case.SearchRemoteTests()
        flow.setUp()
        self.remote = flow.remote
        self.find = self.remote.find_title
        flow.type_query(402, ' Night ')
        self.local = flow.press('right', 'right')
        self.action = flow.press('down')
        self.fixture = (Title('show', 1, 'Night Encore'),) + tuple(
            Title('movie', i, f'Night {i}' + (' Encore' if i in (1, 22, 1999) else ''))
            for i in range(1, 2000))
        self.read = Mock(return_value=self.fixture)

    def open(self):
        return self.remote.search_trakt(read=self.read, cancelled=lambda: False)

    def test_find_last_movie_once_then_cancel_record_and_restore_local_focus(self):
        with (patch.object(search, '_trakt_page', wraps=search._trakt_page) as scan,
              patch.object(self.remote._typing, 'jump', wraps=self.remote._typing.jump) as jump):
            self.open()
            self.flow.probe.reset_mock()
            target = self.find(' 1999 enCORE ')
            self.assertEqual((target.page, target.card, target.matched), (100, 18, True))
            self.assertEqual(target.cards[18][:2], ('movie', 1999))
            self.assertEqual(self.flow.probe.call_count, 4)
            self.flow.reader.assert_not_called()
            panel = self.flow.press('select').panel
            self.assertEqual(panel.title, 'Night 1999 Encore')
            self.assertEqual(self.find('Night'), SearchView('invalid'))
            self.assertEqual(self.flow.request(panel, picker=lambda *_: -1), 'cancelled')
            self.assertEqual(self.flow.source.recorded, ())
            self.assertEqual(self.flow.press('back'), target)
            self.assertEqual(self.flow.request(self.flow.press('select').panel), 'accepted')
            handle = self.flow.source.local_callbacks
            handle.callback('onPlayBackStopped')()
            self.assertEqual(self.remote.take_focus(handle), target)
            self.assertEqual(self.flow.press('back'), self.action)
            self.assertEqual(self.flow.press('up'), self.local)
            jump.assert_called_once_with(100)
            scan.assert_called_once()
            self.read.assert_called_once_with(' Night ', 402)

    def test_find_reaches_the_same_card_as_1998_right_presses_without_intermediate_pages(self):
        first = self.open()
        with patch.object(self.remote._typing, 'jump', wraps=self.remote._typing.jump) as jump:
            self.flow.probe.reset_mock()
            for _ in range(1998):
                last = self.remote.press('right')
            self.assertEqual((jump.call_count, self.flow.probe.call_count), (99, 3996))
            self.remote.jump(1)
            self.assertEqual(self.flow.press(*(['left'] * 18)), first)
            jump.reset_mock()
            self.flow.probe.reset_mock()
            self.assertEqual(self.find('1999'), replace(last, matched=True))
            self.assertEqual((jump.call_count, self.flow.probe.call_count), (1, 4))
        self.read.assert_called_once()

    def test_same_filter_cycles_through_hits_after_details_and_resets_on_filter_change(self):
        self.open()
        first = self.find('Encore')
        self.assertEqual((first.page, first.card), (1, 0))
        second = self.find(' ENCORE ')
        self.assertEqual((second.page, second.card), (2, 1))
        self.assertEqual(self.flow.press('select', 'back'), second)
        self.assertEqual(self.remote.pick_page(lambda *_: None), second)
        self.assertEqual(self.find('encore').page, 100)
        self.assertEqual(self.find('encore'), first)
        self.flow.press('up', 'right', 'down')
        show = self.find('encore')
        self.assertEqual((show.control, show.cards), (403, (('show', 1, 'Night Encore'),)))
        self.flow.press('up', 'left', 'down')
        self.assertEqual(self.find('encore'), first)
        self.read.assert_called_once()

    def test_miss_neither_opens_nor_decorates_old_title_and_picker_can_recover(self):
        self.open()
        selected = self.find('1999')
        miss = self.find('absent')
        self.assertEqual(miss, replace(selected, matched=False))
        self.assertEqual(self.find(' ABSENT '), miss)
        self.assertEqual(self.flow.press('select'), miss)
        self.assertFalse(self.remote._can_decorate(miss))
        self.assertEqual(self.remote.pick_title(lambda *_: None), miss)
        self.assertIsNone(self.remote.panel)
        choices = iter((1, 8))
        panel = self.remote.pick_title(lambda *_: next(choices)).panel
        self.assertEqual(panel.title, 'Night 1999 Encore')
        self.assertEqual(self.flow.press('back'), replace(selected, matched=None))
        self.read.assert_called_once()

    def test_edit_and_access_loss_clear_find_state(self):
        self.assertEqual(self.find('Encore'), SearchView('invalid'))
        self.open()
        self.find('Encore')
        local = self.flow.type_query(402, ' Night ')
        self.assertEqual(self.find('Encore'), replace(local, matched=False))
        self.flow.press('down')
        self.open()
        self.assertEqual(self.find('Encore').card, 0)
        self.flow.probe.return_value = ('other', 5)
        self.assertEqual(self.find('Encore'), SearchView('selection_lost'))
        self.assertEqual(self.flow.press('select'), SearchView('input'))
        self.assertEqual(self.read.call_count, 2)

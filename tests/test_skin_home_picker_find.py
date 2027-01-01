"""Confirm a Home Find hit from the title picker in a limited saved layout."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import Mock

import test_skin_tabs as tabs
from tools.skin_playlists import Title
from tools.skin_tabs import SkinTabs


class HomePickerFindTests(TestCase):
    def setUp(self):
        case = self.case = tabs.TabTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        movies = tuple(Title('movie', i, f'Film {i}' + (' Encore' if i in (1, 22, 1999) else ''))
                       for i in range(1, 2000))
        mixed = replace(case.items[-1], items=movies + (Title('show', 1, 'Series'),))
        case.items = (*case.items[:-1], mixed)
        editor = case.reopen()
        for pin in case.items:
            editor.rows.pin(pin.id)
        display = SkinTabs(editor)
        display.press('left')
        display.press('down')
        prompt = Mock(side_effect=['clear', 1, ('page', 10), 100, 'apply'])
        self.assertEqual(display.press('select', prompt=prompt).state, 'changed')
        self.assertTrue(display.save())
        saved = case.reopen()
        self.source = saved.rows._snapshot()
        self.press = SkinTabs(saved).press
        self.assertEqual([row.list_id for row in self.press('down').window.rows], [1, 100])
        self.press('down')
        self.press('find', query='Encore')
        self.second = self.press('find_next')
        self.assertEqual((self.second.window.page, self.second.card), (2, 1))

    def test_confirmation_matches_select_and_keeps_the_next_and_previous_hits(self):
        for action in ('select', 'title'):
            with self.subTest(action=action):
                panel = self.press(action, prompt=Mock(side_effect=[0, 1])).panel
                self.assertEqual(panel.title, 'Film 22 Encore')
                self.assertEqual(self.press('back'), self.second)
                self.case.probe.reset_mock()
                last = self.press('find_next')
                self.assertEqual((last.window.page, last.card, self.case.probe.call_count), (100, 18, 10))
                first = self.press('find_next')
                self.assertEqual((first.window.page, first.card, first.matched), (1, 0, True))
                self.assertEqual(self.press('find_next'), self.second)
                self.assertEqual(self.press('find_previous'), first)
                self.assertEqual(self.press('find_next'), self.second)

    def test_cancel_keeps_hit_but_different_title_and_explicit_miss_recovery_clear_it(self):
        self.assertEqual(self.press('title', prompt=Mock(side_effect=[1, None])), self.second)
        self.assertEqual(self.press('title', prompt=Mock(side_effect=[0, 2])).panel.title, 'Film 23')
        self.assertIsNone(self.press('back').matched)
        self.assertEqual(self.press('find_next').state, 'invalid')
        miss = self.press('find', query='absent')
        self.assertEqual(self.press('select'), miss)
        self.assertEqual(self.press('title', prompt=Mock(side_effect=[0, 2])).panel.title, 'Film 23')
        self.assertIsNone(self.press('back').matched)
        self.assertEqual(self.press('find_next').state, 'invalid')

    def test_excluded_slot_zero_still_needs_explicit_selection(self):
        filtered = self.press('filter', media='show')
        self.assertIsNone(filtered.card)
        self.assertEqual(self.press('select'), filtered)
        self.assertEqual(self.press('title', prompt=lambda *_: 0).panel.title, 'Series')
        self.assertEqual(self.press('back').card, 0)

    def test_hidden_pin_withdrawal_before_confirmation_drops_the_hit(self):
        def confirm(*_):
            if prompt.call_count == 1:
                return 0
            self.source.revoke(55)
            return 1

        prompt = Mock(side_effect=confirm)
        self.assertEqual(self.press('title', prompt=prompt).state, 'selection_lost')
        self.assertEqual(self.press('find_next').state, 'invalid')

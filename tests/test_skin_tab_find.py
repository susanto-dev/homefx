"""A single submitted title stays within the active remote's visible collection."""
from unittest import TestCase
from unittest.mock import Mock

import test_skin_tab_jump as jump
from tools.skin_tabs import TabView


class TabFindTests(TestCase):
    def setUp(self):
        self.case = jump.TabJumpTests()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.tabs = self.case.tabs
        self.press = self.tabs.press

    def find(self):
        return self.press('find', query='Night 1983', prompt=self.fail, fixture=self.fail)

    def test_enter_once_per_section_without_loading_neighbouring_home_rows_or_starting_video(self):
        first = self.press('jump', prompt=Mock(side_effect=[9, 9]))
        ticket = self.tabs.queue_artwork(first, first=0, count=5)
        self.assertIsNotNone(ticket)
        self.case.preview.reset_mock()
        home = self.find()
        self.assertEqual((home.state, home.window.page, home.card), ('card', 100, 2))
        self.assertEqual([call.args[0] for call in self.case.preview.call_args_list], [100])
        self.assertEqual(self.tabs.flush_artwork(ticket, read=self.fail, cancelled=self.fail).state, 'stale')
        self.assertEqual(self.press('select').panel.title, 'Night 1983')
        self.assertEqual(self.find().state, 'invalid')
        self.assertEqual(self.press('back').card, 2)
        self.press('back')
        self.press('right')
        self.press('down')
        header = self.tabs.active.find('Night')
        self.press('select')
        self.case.preview.reset_mock()
        preview = self.find()
        self.assertEqual((preview.state, preview.page, preview.focus), ('preview', 100, 2))
        self.assertEqual(self.case.preview.call_count, 1)
        self.assertEqual(self.press('back'), header)
        for key in ('back', 'up', 'right', 'down'):
            self.press(key)
        self.tabs.active.edit(402, 'Night')
        self.tabs.active.flush()
        result = self.find()
        self.assertEqual((result.state, result.page, result.card), ('card', 100, 2))
        self.assertEqual(self.press('select').panel.title, 'Night 1983')
        self.assertEqual(self.press('back'), result)

    def test_no_unopened_row_or_keyboard_cancel_can_start_a_lookup(self):
        self.assertEqual(self.find(), TabView('invalid', 101))
        self.press('left')
        self.press('down')
        self.assertEqual(self.find(), TabView('invalid', 501))
        self.press('up')
        self.press('right')
        self.case.preview.assert_not_called()
        nested = []

        def cancel(*_):
            nested.append(self.find())
            return None

        self.assertEqual(self.press('jump', prompt=cancel), TabView('tab', 101))
        self.assertEqual(nested, [TabView('busy', 101)])
        self.case.preview.assert_not_called()

    def test_advance_without_retyping_and_forget_the_match_between_sections(self):
        def advance():
            return self.press('find_next', prompt=self.fail, fixture=self.fail)

        self.assertEqual(advance(), TabView('invalid', 101))
        self.press('jump', prompt=Mock(side_effect=[9, 9]))
        self.assertEqual(self.press('find', query='Night 198').card, 17)
        self.case.preview.reset_mock()
        result = advance()
        self.assertEqual((result.window.page, result.card), (99, 19))
        self.assertEqual(self.case.preview.call_count, 1)
        self.assertEqual(self.press('select').panel.title, 'Night 1980')
        self.assertEqual(advance().state, 'invalid')
        self.press('back')
        for key in ('back', 'right', 'down'):
            self.press(key)
        self.tabs.active.find('Night')
        self.press('select')
        self.assertEqual(advance().state, 'invalid')
        self.press('find', query='Night 198')
        self.assertEqual(advance().focus, 19)
        for key in ('back', 'back', 'up', 'right', 'down'):
            self.press(key)
        self.tabs.active.edit(402, 'Night')
        self.tabs.active.flush()
        self.assertEqual(advance().state, 'invalid')
        self.press('find', query='Night 198')
        self.assertEqual(advance().card, 19)
        self.assertEqual(self.press('select').panel.title, 'Night 1980')

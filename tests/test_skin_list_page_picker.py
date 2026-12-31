"""Jump within an already open synthetic playlist without staging Home edits."""
from unittest import TestCase
from unittest.mock import Mock, patch

from tools.skin_home import HomeRows
from tools.skin_list_remote import ListRemote, ListView
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title


class ListPagePickerTests(TestCase):
    def open_preview(self, count=1983, *, movies_only=False):
        self.probe = Mock(return_value=('viewer', 1))
        items = tuple(Title('movie', i, f'Night {i}') for i in range(1, count + 1))
        if movies_only:
            items = (Title('show', 1, 'Series'), *items)
        self.lists = (Playlist(1, 'Other', 'guest', False, (Title('movie', 1, 'Night 1'),)),
                      Playlist(2, 'Stories', 'viewer', True, items))
        self.catalogue = PlaylistCatalogue('viewer', 1, self.lists, self.probe)
        self.rows = HomeRows(self.catalogue)
        self.remote = ListRemote(self.rows)
        self.remote.press('down')
        if movies_only:
            self.remote.press('right')
        self.remote.press('down')
        self.headers = self.remote.press('down')
        return self.remote.press('select')

    def test_last_page_directly_or_by_stepping_from_open_preview(self):
        for direct in (True, False):
            original = self.open_preview()
            self.probe.reset_mock()
            with patch.object(self.catalogue, 'preview', wraps=self.catalogue.preview) as read:
                if direct:
                    prompt = Mock(side_effect=[9, 9])
                    last = self.remote.pick_page(prompt)
                    groups, pages = prompt.call_args_list
                    self.assertEqual([len(call.args[0]) for call in (groups, pages)], [10, 10])
                    self.assertEqual([call.args[1] for call in (groups, pages)], [0, 0])
                    self.assertEqual(groups.args[0][-1], 'Pages 91–100')
                    self.assertEqual(pages.args[0][-1], 'Page 100 · 1981–1983')
                    read.assert_called_once_with(2, 'all', page=100)
                    self.assertEqual(self.probe.call_count, 10)
                else:
                    for _ in range(99):
                        last = self.remote.press('right')
                    self.assertEqual((read.call_count, self.probe.call_count), (99, 396))
            self.assertEqual((last.page, len(last.preview.cards)), (100, 3))
            self.assertEqual(last.preview.cards[-1], ('movie', 1983, 'Night 1983'))
            self.assertEqual(self.remote.pin(original.preview).state, 'invalid')
            self.assertEqual(self.rows.settings(), ())
            self.assertEqual(self.remote.press('back'), self.headers)

    def test_filter_before_counting_and_opening(self):
        self.open_preview(200, movies_only=True)
        prompt = Mock(return_value=9)
        page = self.remote.pick_page(prompt)
        prompt.assert_called_once()
        self.assertEqual(prompt.call_args.args[0][-1], 'Page 10 · 181–200')
        self.assertEqual((page.control, page.page), (302, 10))
        self.assertEqual(page.preview.cards[0], ('movie', 181, 'Night 181'))
        self.assertEqual(self.remote.press('left').page, 9)

    def test_back_fault_and_same_page_keep_exact_preview_and_focus(self):
        self.open_preview()
        current = self.remote.pick_page(Mock(side_effect=[7, 4]))
        self.assertEqual(current.page, 75)
        with patch.object(self.catalogue, 'preview', wraps=self.catalogue.preview) as read:
            for answer in (None, -1, 10, True, '1', RuntimeError()):
                for replies in ([answer], [7, answer], [7, 4]):
                    prompt = Mock(side_effect=replies)
                    kept = self.remote.pick_page(prompt)
                    self.assertEqual(kept, current)
                    self.assertIs(kept.preview, current.preview)
                    self.assertEqual([call.args[1] for call in prompt.call_args_list], [7, 4][:len(replies)])
            read.assert_not_called()
        self.assertEqual(self.rows.settings(), ())
        self.assertEqual(self.remote.pin(current.preview).state, 'pinned')

    def test_prompt_requires_an_open_multipage_preview(self):
        prompt = Mock()
        for count in (0, 20):
            current = self.open_preview(count)
            self.assertEqual(self.remote.pick_page(None), ListView('invalid'))
            self.assertIs(self.remote.pick_page(prompt).preview, current.preview)
            self.remote.press('back')
            self.assertEqual(self.remote.pick_page(prompt), ListView('invalid'))
            self.remote.close()
            self.assertEqual(self.remote.pick_page(prompt), ListView('closed'))
        prompt.assert_not_called()

    def test_nested_input_cannot_pin_close_or_change_target(self):
        first = self.open_preview(201)
        replies = []

        def choose(labels, focus):
            replies.append((self.remote.press('back').state, self.remote.pin(first.preview).state,
                            self.remote.pick_page(choose).state, self.remote.close()))
            return len(labels) - 1

        page = self.remote.pick_page(choose)
        self.assertEqual(replies, [('busy', 'busy', 'busy', False)] * 2)
        self.assertEqual((page.page, page.preview.cards), (11, (('movie', 201, 'Night 201'),)))
        self.assertEqual(self.rows.settings(), ())

    def test_withdrawal_before_or_during_either_dialog_discards_selection(self):
        for stage in (0, 1, 2):
            first = self.open_preview(201)
            if stage == 0:
                self.catalogue.revoke(2)

            def choose(labels, focus):
                if prompt.call_count == stage:
                    self.catalogue.revoke(2)
                return 0

            prompt = Mock(side_effect=choose)
            with patch.object(self.catalogue, 'preview', wraps=self.catalogue.preview) as read:
                self.assertEqual(self.remote.pick_page(prompt), ListView('selection_lost', 301))
                self.assertEqual(prompt.call_count, stage)
                read.assert_not_called()
            self.assertEqual(self.remote.pin(first.preview).state, 'invalid')

    def test_refresh_on_cancel_or_profile_loss_on_fault_cannot_restore_private_cards(self):
        def refresh(labels, focus):
            self.rows.refresh(PlaylistCatalogue('viewer', 1, self.lists, self.probe))
            return None

        def switch(labels, focus):
            self.probe.return_value = ('other', 2)
            raise RuntimeError()

        for change in (refresh, switch):
            self.open_preview(201)
            prompt = Mock(side_effect=change)
            self.assertEqual(self.remote.pick_page(prompt), ListView('selection_lost', 301))
            prompt.assert_called_once()

    def test_final_probe_can_withdraw_even_on_cancel(self):
        for answer, final_probe in ((None, 6), (0, 10)):
            self.open_preview(201)
            self.probe.reset_mock()

            def withdraw():
                if self.probe.call_count == final_probe:
                    self.catalogue.revoke(2)
                return ('viewer', 1)

            self.probe.side_effect = withdraw
            prompt = Mock(side_effect=[1, answer])
            self.assertEqual(self.remote.pick_page(prompt), ListView('selection_lost', 301))
            self.assertEqual(prompt.call_count, 2)

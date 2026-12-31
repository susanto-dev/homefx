"""Navigate a long header list without opening title pages in between."""
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_restart import SavedHome
from tools.skin_tabs import SkinTabs


class HeaderJumpTests(TestCase):
    def setUp(self):
        self.scope = ('viewer', 2)
        self.probe = Mock(side_effect=lambda: self.scope)
        rows = tuple(Playlist(i, f'Queue {i}', 'viewer', i % 2 == 0,
                              (Title('movie', i, f'Queue movie {i}'),)) for i in range(1, 101))
        self.source = PlaylistCatalogue(*self.scope, rows, self.probe)
        editor = SavedHome(self.enterContext(TemporaryDirectory()), self.source)
        self.tabs = SkinTabs(editor)
        self.press = self.tabs.press
        self.find = self.enterContext(patch.object(self.source, 'find', wraps=self.source.find))
        self.preview = self.enterContext(patch.object(self.source, 'preview', wraps=self.source.preview))
        self.press('right')

    def test_jump_only_moves_focus_and_back_restores_the_same_header(self):
        self.press('down')
        self.press('down')
        self.probe.reset_mock()
        prompt = Mock(side_effect=[9, 9])
        view = self.press('jump', prompt=prompt)
        self.assertEqual([len(c.args[0]) for c in prompt.call_args_list], [10, 10])
        self.assertEqual((view.page, view.focus), (10, 9))
        self.assertIn('Queue 100 · viewer · Private', view.labels[view.focus])
        self.preview.assert_not_called()
        self.find.assert_called_once()
        self.assertEqual(self.probe.call_count, 6)
        self.assertEqual(self.press('select').preview.cards[0][1], 100)
        self.assertEqual(self.press('back'), view)
        self.preview.assert_called_once()

    def test_filtered_jump_never_discloses_private_headers_and_cancel_keeps_focus(self):
        self.press('down')
        for _ in range(3):
            self.press('right')
        self.press('down')
        prompt = Mock(side_effect=[4, 9])
        target = self.press('jump', prompt=prompt)
        self.assertTrue(all('Public' in label for label in prompt.call_args.args[0]))
        self.assertIn('Queue 99 ·', target.labels[9])
        for replies in ([None], [4, -1], [4, True], [4, RuntimeError()]):
            choose = Mock(side_effect=replies)
            self.assertEqual(self.press('jump', prompt=choose), target)
            self.assertEqual([call.args[1] for call in choose.call_args_list], [4, 9][:len(replies)])
        self.preview.assert_not_called()

    def test_search_matches_restore_exact_title_without_trakt_or_pinning(self):
        self.press('right')
        self.press('down')
        self.tabs.active.edit(401, 'Queue')
        self.tabs.active.flush()
        card = self.press('right')
        with patch('tools.skin_unified_search._trakt_page') as external:
            self.tabs.active.matching_lists()
            view = self.press('jump', prompt=Mock(side_effect=[9, 9]))
            self.assertEqual(self.press('select').preview.cards[0][1], 100)
            self.assertEqual(self.press('back'), view)
            self.assertEqual(self.press('back'), card)
            external.assert_not_called()
        self.find.assert_called_once()
        self.preview.assert_called_once()

    def test_withdrawal_during_range_prompt_retires_headers_before_showing_labels(self):
        self.press('down')
        self.press('down')

        def choose(labels, focus):
            self.assertEqual(self.press('back').state, 'busy')
            self.source.revoke(1)
            return 9

        prompt = Mock(side_effect=choose)
        self.assertEqual(self.press('jump', prompt=prompt).state, 'selection_lost')
        prompt.assert_called_once()
        self.preview.assert_not_called()

    def test_same_count_with_new_revision_rejects_choice(self):
        self.press('down')
        self.press('down')

        def choose(labels, focus):
            self.tabs.active._rows.pin(1)
            return 0

        self.assertEqual(self.press('jump', prompt=choose).state, 'selection_lost')
        self.preview.assert_not_called()

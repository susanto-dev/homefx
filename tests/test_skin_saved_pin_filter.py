"""Find the right saved pin for a shared title without opening other Video lists."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import Mock, patch

import test_skin_local_progress as movies
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_tabs import SkinTabs


class SavedPinFilterTests(TestCase):
    def open(self, *, mixed=100):
        case = self.case = movies.SavedMovieProgressTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        rows = case.home.rows
        shared = Title('movie', 10, 'Shared alias')
        shows = tuple(Title('show', i, 'Series') for i in range(1, 101))
        lists = [replace(case.pin, name='[B]$Weekend')]
        for i in range(2, 101):
            items = shows[:-1] + (shared,) if i <= mixed else shows
            lists.append(Playlist(i, f'Queue {i}', 'friend' if i <= 25 else 'other', False, items))
        self.catalogue = PlaylistCatalogue(*case.scope, lists, lambda: case.scope)
        case.home.refresh(self.catalogue)
        for i in range(2, 101):
            rows.pin(i)
        rows.move(1, 99)
        case.home.save()
        self.tabs = SkinTabs(case.home, cancelled=lambda: False)
        for key in ('right', 'right', 'down'):
            self.tabs.press(key)
        self.remote = self.tabs.active
        self.remote.edit(402, 'movie')
        self.card = self.remote.flush()
        self.panel = self.tabs.press('select').panel

    def refresh(self, prompt):
        case = self.case
        return self.remote.saved_details(self.panel, case.home, case.restart, pin_prompt=prompt,
                                         home_scope=lambda: case.scope, snapshot=case.video.preferences.widget_snapshot,
                                         read_list=case.read, grant=case.grant, edition=movies.video.CUT,
                                         duration=7200, as_of=movies.video.NOW)

    def test_last_mixed_list_by_name_needs_one_scan_and_only_the_selected_video_read(self):
        self.open()
        prompt = Mock(side_effect=[('filter', '  [b]$weekEND '), 0])
        with patch.object(self.catalogue, '_containing_pins', wraps=self.catalogue._containing_pins) as scan:
            result = self.refresh(prompt)
        self.assertEqual(result.panel.progress, 'Resume at 2:07 · Local')
        scan.assert_called_once()
        self.assertEqual(len(scan.call_args.args[0]), 100)
        groups, labels = (call.args[0] for call in prompt.call_args_list)
        self.assertEqual(len(groups), 10)
        self.assertEqual(len(labels), 1)
        self.assertIn('(B)＄Weekend', labels[0])
        self.case.read.assert_called_once_with(self.case.video.ref)
        self.assertEqual(self.tabs.press('back'), self.card)

    def test_creator_range_back_and_unrelated_media_never_read_video(self):
        self.open(mixed=25)
        prompt = Mock(side_effect=[('filter', 'FRIEND'), 2, -1])
        with patch.object(self.catalogue, '_containing_pins', wraps=self.catalogue._containing_pins) as scan:
            result = self.refresh(prompt)
        self.assertIs(result.panel, self.panel)
        self.assertEqual(len(scan.call_args.args[0]), 25)
        original, filtered, labels = (call.args[0] for call in prompt.call_args_list)
        self.assertEqual((original[-1], filtered[-1]), ('Lists 21–25', 'Lists 21–24'))
        self.assertEqual(len(labels), 4)
        self.assertIn('Queue 25', labels[-1])
        self.case.read.assert_not_called()

    def test_miss_invalid_filter_or_cancel_keeps_panel_and_needs_no_checkpoint(self):
        self.open()
        with patch.object(self.case.restart, 'read') as checkpoint:
            for text in ('absent', ' ', 'x' * 129, 'line\nbreak', 42, 'Weekend'):
                prompt = Mock(side_effect=[('filter', text), -1])
                self.assertIs(self.refresh(prompt).panel, self.panel)
                self.assertEqual(prompt.call_count, 2 if text == 'Weekend' else 1)
            self.case.read.assert_not_called()
            checkpoint.assert_not_called()

    def test_hiding_a_pin_in_filtered_range_prevents_disclosing_list_labels(self):
        self.open()

        def choose(labels):
            if prompt.call_count == 1:
                return ('filter', 'friend')
            self.case.home.rows.hide(2)
            return 0

        prompt = Mock(side_effect=choose)
        self.assertEqual(self.refresh(prompt).state, 'selection_lost')
        self.assertEqual(prompt.call_count, 2)
        self.case.read.assert_not_called()

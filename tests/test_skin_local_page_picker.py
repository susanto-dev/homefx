"""Range navigation across the current synthetic local title search."""
from unittest import TestCase
from unittest.mock import Mock, patch

from tools import skin_unified_search
from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_search_remote import SearchRemote, SearchView


class LocalPagePickerTests(TestCase):
    def open(self, total=9983, *, control=402, extra=()):
        self.probe = Mock(return_value=('viewer', 1))
        items = tuple(Title('movie', i, f'Night {i}') for i in range(1, total + 1))
        self.lists = extra + tuple(Playlist(start + 1, 'Shelf', 'viewer', True, items[start:start + 2000])
                                   for start in range(0, total, 2000))
        self.catalogue = PlaylistCatalogue('viewer', 1, self.lists, self.probe)
        self.rows = HomeRows(self.catalogue)
        self.remote = SearchRemote(self.rows)
        self.remote.edit(control, ' nIGHT ')
        return self.remote.flush()

    def test_last_of_500_pages_formats_only_destination_and_restores_focus(self):
        with patch.object(skin_unified_search, '_trakt_page') as lookup:
            self.open()
            for _ in range(5):
                self.remote.press('right')
            prompt = Mock(side_effect=[4, 9, 9])
            with (patch.object(self.catalogue, '_title_matches', wraps=self.catalogue._title_matches) as scan,
                  patch.object(skin_unified_search, '_plain', wraps=skin_unified_search._plain) as label):
                last = self.remote.pick_page(prompt)
                scan.assert_called_once_with('night', 'movie')
                self.assertEqual(label.call_count, 3)
            calls = prompt.call_args_list
            self.assertEqual([len(c.args[0]) for c in calls], [5, 10, 10])
            self.assertEqual([c.args[0][-1] for c in calls],
                             ['Pages 401–500', 'Pages 491–500', 'Page 500 · 9981–9983'])
            self.assertEqual((last.page, last.card, last.source), (500, 2, 'local'))
            self.assertEqual(self.remote.press('select').panel.title, 'Night 9983')
            self.assertEqual(self.remote.pick_page(prompt), SearchView('invalid'))
            self.assertEqual(self.remote.press('back'), last)
            prompt = Mock(side_effect=[4, 9, -1])
            self.assertEqual(self.remote.pick_page(prompt), last)
            self.assertEqual([c.args[1] for c in prompt.call_args_list], [4, 9, 9])
            lookup.assert_not_called()

    def test_single_page_tail_needs_no_redundant_prompt(self):
        for total, label in ((201, 'Page 11 · 201–201'), (2001, 'Page 101 · 2001–2001')):
            self.open(total)
            prompt = Mock(return_value=1)
            result = self.remote.pick_page(prompt)
            prompt.assert_called_once()
            self.assertEqual(prompt.call_args.args[0][-1], label)
            self.assertEqual(result.cards, (('movie', total, f'Night {total}'),))

    def test_filter_counts_distinct_matching_identities_and_excludes_foreign_private(self):
        extra = (Playlist(6, 'Archive', 'guest', False,
                          (Title('movie', 4, 'Other'), Title('movie', 8, 'Night alias'), Title('show', 1, 'Night'))),
                 Playlist(7, 'Hidden', 'guest', True, (Title('movie', 900, 'Night'),)))
        for control, count in ((401, 22), (402, 21)):
            self.open(21, control=control, extra=extra)
            prompt = Mock(return_value=1)
            last = self.remote.pick_page(prompt)
            prompt.assert_called_once_with(('Page 1 · 1–20', f'Page 2 · 21–{count}'), 0)
            self.assertEqual(len(last.cards), count - 20)
            self.assertEqual(last.cards[-1], ('movie', 21, 'Night 21'))

    def test_no_choices_on_short_or_exact_single_page_and_no_implicit_lookup(self):
        prompt = Mock()
        for total in (1, 20):
            first = self.open(total)
            self.assertEqual(self.remote.pick_page(prompt), first)
            self.remote.press('down')
            self.assertEqual(self.remote.pick_page(prompt), SearchView('invalid'))
        self.open(21)
        self.assertEqual(self.remote.matching_lists().state, 'empty_lists')
        self.assertEqual(self.remote.pick_page(prompt), SearchView('invalid'))
        prompt.assert_not_called()

    def test_cancel_and_dialog_fault_keep_exact_card_without_reading_another_page(self):
        self.open()
        self.remote.jump(369)
        original = self.remote.press('right')
        with patch.object(self.catalogue, 'search_titles', wraps=self.catalogue.search_titles) as scan:
            for answer in (-1, None, True, 10, '1', RuntimeError()):
                for replies in ([answer], [3, answer], [3, 6, answer]):
                    prompt = Mock(side_effect=replies)
                    self.assertEqual(self.remote.pick_page(prompt), original)
                    self.assertEqual([c.args[1] for c in prompt.call_args_list], [3, 6, 8][:len(replies)])
            scan.assert_not_called()

    def test_reentrant_dialog_cannot_interleave_an_edit_or_implicit_lookup(self):
        self.open(201)
        nested = []

        def choose(labels, focus):
            nested.append((self.remote.edit(401, 'other'), self.remote.press('down').state,
                           self.remote.pick_page(choose).state, self.remote.close()))
            return 0

        self.assertEqual(self.remote.pick_page(choose).page, 1)
        self.assertEqual(nested, [(False, 'busy', 'busy', False)] * 2)

    def test_revocation_before_or_during_each_dialog_loses_selection_even_on_cancel(self):
        for stage in range(4):
            self.open()
            if not stage:
                self.catalogue.revoke(1)

            def revoke(labels, focus):
                if prompt.call_count == stage:
                    self.catalogue.revoke(1)
                    return None
                return 0

            prompt = Mock(side_effect=revoke)
            self.assertEqual(self.remote.pick_page(prompt), SearchView('selection_lost'))
            self.assertEqual(prompt.call_count, stage)
            self.assertEqual(self.remote.press('select'), SearchView('input'))

    def test_last_probe_on_destination_or_cancel_can_still_withdraw_results(self):
        for answer in (-1, 9):
            self.open(10000)
            self.probe.reset_mock()

            def profile():
                if self.probe.call_count == 12:
                    self.catalogue.revoke(8001)
                return 'viewer', 1

            self.probe.side_effect = profile
            prompt = Mock(side_effect=[4, 9, answer])
            self.assertEqual(self.remote.pick_page(prompt), SearchView('selection_lost'))
            self.assertEqual(prompt.call_count, 3)
            self.assertIsNone(self.remote._typing._order)

    def test_profile_switch_or_replacement_with_identical_rows_discard_old_labels(self):
        def switch(labels, focus):
            self.probe.return_value = ('other', 2)
            raise RuntimeError()

        def refresh(labels, focus):
            self.rows.refresh(PlaylistCatalogue('viewer', 1, self.lists, self.probe))
            return 1

        for action in (switch, refresh):
            self.open(201)
            prompt = Mock(side_effect=action)
            self.assertEqual(self.remote.pick_page(prompt), SearchView('selection_lost'))
            prompt.assert_called_once()

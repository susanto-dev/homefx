"""Choose which pinned lists to show from the offline Display editor."""
from dataclasses import replace
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_restart import SavedHome
from tools.skin_tabs import SkinTabs


class CompositionTests(TestCase):
    def setUp(self):
        self.path = self.enterContext(TemporaryDirectory())
        self.scope = ('viewer', 3)
        self.probe = Mock(return_value=self.scope)
        movie = Title('movie', 1, 'Film')
        series = Title('show', 1, 'Series')
        entries = ((movie, series), (movie,), (series,), ())
        self.lists = [Playlist(i, f'Mixed [Shelf {i}]', 'viewer' if i % 8 < 4 else 'Guest',
                               i % 8 < 4, entries[i % 4]) for i in range(1, 101)]
        self.editor = self.reopen()
        self.keys = list(range(100, 0, -1))
        for key in self.keys:
            self.editor.rows.pin(key)
        self.editor.rows.hide(4)
        self.editor.save()
        self.open(self.editor)

    def reopen(self):
        return SavedHome(self.path, PlaylistCatalogue(*self.scope, self.lists, self.probe))

    def open(self, editor):
        self.tabs = SkinTabs(editor)
        self.tabs.press('left')
        self.tabs.press('down')

    def dialog(self, *answers):
        self.pages = []
        inputs = iter(answers)

        def reply(page):
            self.pages.append(page)
            return next(inputs)

        self.probe.reset_mock()
        result = self.tabs.press('select', prompt=reply)
        self.probes = self.probe.call_count
        return result.state

    def visible(self, editor):
        return [row.id for row, checked in editor.rows.settings() if checked]

    def test_mixed_only_matches_manual_checks_without_loading_any_title(self):
        target = self.keys[::4]
        manual = self.reopen()
        self.open(manual)
        replies = ['clear']
        for i, key in enumerate(self.keys):
            if i and not i % 10:
                replies.append('next')
            if key in target:
                replies.append(key)
        source = manual.rows._snapshot()
        with patch.object(source, 'preview') as cards, patch.object(source, '_pin_headers', wraps=source._pin_headers) as headers:
            self.assertEqual(self.dialog(*replies, 'apply'), 'changed')
            self.assertEqual((len(self.pages), self.probes), (36, 40))
            self.assertEqual(headers.call_count, 2)
            cards.assert_not_called()
        self.assertEqual(self.visible(manual), target)

        self.open(self.editor)
        source = self.editor.rows._snapshot()
        with patch.object(source, 'preview') as cards, patch.object(source, '_pin_headers', wraps=source._pin_headers) as headers:
            self.assertEqual(self.dialog(('composition', 'mixed'), 'only_matches', 'apply'), 'changed')
            self.assertEqual((len(self.pages), self.probes), (3, 7))
            self.assertEqual(headers.call_count, 2)
            cards.assert_not_called()
        self.assertEqual((self.pages[-1].composition, self.pages[-1].matches, self.pages[-1].selected),
                         ('mixed', 25, 25))
        self.assertEqual(self.visible(self.editor), target)
        self.assertEqual(len(self.visible(self.reopen())), 99)
        self.assertTrue(self.tabs.save())
        self.assertEqual(self.visible(self.reopen()), target)

        # Saving captures the chosen IDs, never a rule for later lists.
        self.lists[0] = replace(self.lists[0], items=self.lists[3].items)
        self.lists[3] = replace(self.lists[3], items=(Title('show', 2, 'Changed'),))
        self.assertEqual(self.visible(self.reopen()), target)

    def test_add_two_sets_and_keep_individual_exception_across_filtered_pages(self):
        self.assertEqual(self.dialog(('composition', 'movies_only'), 'only_matches',
                                     ('composition', 'series_only'), 'next', 'show_matches', 58,
                                     ('composition', 'all'), 'apply'), 'changed')
        self.assertEqual(self.visible(self.editor), [key for key in self.keys if key % 4 in (1, 2) and key != 58])
        self.assertEqual((self.pages[5].page, self.pages[5].selected), (2, 50))
        self.assertFalse(self.pages[5].can_trim)
        self.assertEqual((self.pages[-1].matches, self.pages[-1].page, self.pages[-1].selected), (100, 1, 49))
        self.assertTrue(self.pages[-1].can_trim)

    def test_name_and_creator_narrow_composition_without_erasing_existing_checks(self):
        self.assertEqual(self.dialog(('filter', 'guest'), ('composition', 'mixed'), 'next', 'hide_matches',
                                     ('filter', ''), 'apply'), 'changed')
        self.assertEqual([page.matches for page in self.pages], [100, 49, 13, 13, 13, 25])
        self.assertEqual(self.visible(self.editor), [key for key in self.keys if key % 8 != 4])

    def test_cancel_invalid_actions_and_empty_match_do_not_replace_choices(self):
        saved = self.visible(self.editor)
        for sequence in [(('composition', 'mixed'), 'only_matches', 'back'),
                         (('composition', 'mixed'), ('keep_through', 100)),
                         (('filter', 'missing'), ('composition', 'mixed'), 'show_matches'),
                         (('composition', True),), (('composition', 'unknown'),), ('show_matches',)]:
            with self.subTest(sequence=sequence):
                self.assertEqual(self.dialog(*sequence, 'apply'), 'cancelled')
                self.assertEqual(self.visible(self.editor), saved)

    def test_revocation_of_hidden_pin_stops_before_the_next_filtered_page(self):
        def reply(page):
            self.editor.rows._snapshot().revoke(4)
            return ('composition', 'movies_only')

        prompt = Mock(side_effect=reply)
        self.assertEqual(self.tabs.press('select', prompt=prompt).state, 'stale')
        prompt.assert_called_once()
        self.assertEqual(len(self.visible(self.reopen())), 99)

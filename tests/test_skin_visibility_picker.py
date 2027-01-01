"""Exercise input on a simulated remote without loading title cards."""
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_restart import SavedHome
from tools.skin_visibility import edit_visible


class PickerTests(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = folder.name
        self.scope = ('viewer', 2)
        self.lists = tuple(Playlist(i, f'Harbor [{i}]', 'viewer' if i % 2 else 'Mira', bool(i % 2),
                                    (Title('show', i, 'Series'),)) for i in range(1, 101))
        self.editor = self.reopen()
        for i in range(1, 101):
            self.editor.rows.pin(i)
        self.editor.save()

    def reopen(self):
        return SavedHome(self.path, PlaylistCatalogue('viewer', 2, self.lists, lambda: self.scope))

    def test_choose_far_apart_pins_without_loading_titles_or_scanning_every_page(self):
        pages = []
        actions = iter(('clear', ('filter', '[98]'), 98, ('filter', 'HARBOR [1]'), 1,
                        ('filter', 'no matches'), ('filter', ''), 'apply'))

        def prompt(page):
            pages.append(page)
            return next(actions)

        source = self.editor.rows._snapshot()
        with patch.object(source, 'preview') as read, patch.object(source, '_pin_headers', wraps=source._pin_headers) as find:
            self.assertEqual(edit_visible(self.editor, prompt), 'changed')
            read.assert_not_called()
            self.assertLessEqual(find.call_count, 2)
        self.assertEqual(len(pages), 8)
        self.assertEqual(pages[2].items, ((98, 'Harbor (98) · Mira · Public', False),))
        self.assertEqual(pages[4].items, ((1, 'Harbor (1) · viewer · Private', False),))
        self.assertEqual((pages[6].items, pages[6].selected), ((), 2))
        self.assertEqual((pages[-1].matches, pages[-1].selected), (100, 2))
        self.assertNotIn('Harbor', repr(pages[0]))
        self.assertTrue(all(len(page.items) <= 10 for page in pages))
        self.assertEqual(len(self.reopen().rows.home()), 100)
        self.editor.save()
        self.assertEqual([row.id for row in self.reopen().rows.home()], [1, 98])

    def test_filtered_pages_toggle_only_visible_ids_and_keep_position(self):
        steps = iter((('filter', 'mira'), 'next', 40, 'previous', 'next', 'apply'))
        pages = []

        def prompt(page):
            pages.append(page)
            return next(steps)

        self.assertEqual(edit_visible(self.editor, prompt), 'changed')
        self.assertEqual(pages[1].matches, 50)
        self.assertEqual(pages[-1].page, 2)
        self.assertEqual(pages[-1].items[-1], (40, 'Harbor (40) · Mira · Public', False))
        self.assertEqual(len(self.editor.rows.home()), 99)
        steps = iter(('clear', ('filter', '[2]'), 'all', 'apply'))
        self.assertEqual(edit_visible(self.editor, lambda _: next(steps)), 'changed')
        self.assertEqual(len(self.editor.rows.home()), 100)

    def test_back_wrong_page_and_interrupted_input_discard_staged_selection(self):
        for event in ('back', None, True, 11, ('filter', 'xx\n'), ('filter', 'x' * 129)):
            actions = iter(('clear', event, 'apply'))
            self.assertEqual(edit_visible(self.editor, lambda _: next(actions)), 'cancelled')
            self.assertEqual(len(self.editor.rows.home()), 100)

    def test_withdrawn_hidden_pin_stops_before_the_next_prompt(self):
        self.editor.rows.hide(90)
        calls = []

        def prompt(page):
            calls.append(page)
            self.editor.rows._snapshot().revoke(90)
            return 'next'

        self.assertEqual(edit_visible(self.editor, prompt), 'stale')
        self.assertEqual(len(calls), 1)

    def test_profile_change_during_filter_cannot_display_another_page(self):
        calls = []

        def prompt(page):
            calls.append(page)
            self.scope = ('other', 3)
            return ('filter', 'Harbor')

        self.assertEqual(edit_visible(self.editor, prompt), 'stale')
        self.assertEqual(len(calls), 1)

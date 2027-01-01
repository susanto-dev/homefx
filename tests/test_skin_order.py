"""Move synthetic Home pins by absolute Settings position."""
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from tools.skin_order import edit_order
from tools.skin_playlists import Playlist, PlaylistCatalogue, PlaylistError, Title
from tools.skin_restart import SavedHome


class OrderTests(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = folder.name
        self.scope = ('viewer', 2)
        self.lists = tuple(Playlist(i, f'Harbor [{i}]', 'viewer' if i % 2 else 'Mira', bool(i % 2),
                                    (Title('movie', i, 'Film'),)) for i in range(1, 101))
        self.editor = self.reopen()
        self.rows = self.editor.rows

    def reopen(self):
        return SavedHome(self.path, PlaylistCatalogue('viewer', 2, self.lists, lambda: self.scope))

    def pin(self, count=4):
        for key in range(1, count + 1):
            self.rows.pin(key)
        self.rows.hide(2)
        self.editor.save()

    def play(self, *actions):
        replies = iter(actions)
        self.pages = []

        def prompt(page):
            self.pages.append(page)
            return next(replies)

        return edit_order(self.editor, prompt)

    def test_jump_to_first_preview_and_save_separately(self):
        self.pin(100)
        before = self.rows.settings()
        source = self.rows._snapshot()
        with patch.object(source, 'preview') as preview, patch.object(source, '_pin_headers', wraps=source._pin_headers) as find:
            self.assertEqual(self.play(('filter', 'HARBOR [99]'), 99, 'first', 'apply'), 'changed')
            self.assertLessEqual(find.call_count, 2)
            preview.assert_not_called()
        self.assertEqual(len(self.pages), 4)
        self.assertTrue(all(len(page.items) <= 10 for page in self.pages))
        self.assertNotIn('Harbor', repr(self.pages[0]))
        self.assertEqual(self.pages[1].items, ((99, 'Harbor (99) · viewer · Private', True, 99),))
        self.assertEqual((self.pages[1].matches, self.pages[1].total), (1, 100))
        self.assertEqual((self.pages[2].page, self.pages[2].selected), (10, 99))
        self.assertEqual(self.pages[3].items[0], (99, 'Harbor (99) · viewer · Private', True, 1))
        self.assertEqual(self.rows.settings(), before[98:99] + before[:98] + before[99:])
        self.assertEqual(self.reopen().rows.settings(), before)
        self.editor.save()
        self.assertEqual(self.reopen().rows.settings(), self.rows.settings())

    def test_filtered_page_and_absolute_destination_include_hidden_positions(self):
        self.pin(100)
        self.rows.hide(40)
        self.assertEqual(self.play(('filter', 'mira'), 'next', 'previous', 'next', 40,
                                   'last', ('position', 3), 'apply'), 'changed')
        self.assertEqual(self.pages[4].items[-1], (40, 'Harbor (40) · Mira · Public', False, 40))
        self.assertEqual(self.pages[-2].items[-1][-1], 100)
        self.assertEqual(self.pages[-1].items[2], (40, 'Harbor (40) · Mira · Public', False, 3))
        self.assertEqual([row.id for row in self.rows.home()][:3], [1, 3, 4])
        self.rows.pin(40)
        self.assertEqual([row.id for row in self.rows.home()][:3], [1, 40, 3])
        self.assertEqual(self.play(1, 'last', 'apply'), 'changed')
        self.assertEqual(self.rows.home()[-1].id, 1)

    def test_empty_invalid_and_cancel_leave_focus_intact(self):
        prompt = Mock()
        self.assertEqual(edit_order(self.editor, prompt), 'empty')
        prompt.assert_not_called()
        self.pin(12)
        marker = self.rows.revision
        self.assertEqual(self.play(1, 'first', 'apply'), 'unchanged')
        for events in ((11,), (True,), (('filter', 'x\n'),), (('filter', 'missing'), 1),
                       (1, 'last', 'back'), (1, 'last', None), (1, 'last', ('position', True)),
                       (1, ('position', 0)), (1, ('position', 13)), (1, 'last')):
            with self.subTest(events=events):
                self.assertEqual(self.play(*events), 'cancelled')
        self.assertIs(self.rows.revision, marker)
        self.assertEqual(self.rows.settings(), self.reopen().rows.settings())

    def test_intervening_edit_stops_dialog_and_nested_picker_is_busy(self):
        self.pin()
        nested = []

        def prompt(page):
            nested.append(self.editor.choose_visible(lambda _: []))
            nested.append(edit_order(self.editor, prompt))
            self.rows.unpin(1)
            return 3

        self.assertEqual(edit_order(self.editor, prompt), 'stale')
        self.assertEqual(nested, ['busy', 'busy'])
        self.assertEqual([row.id for row in self.rows.home()], [3, 4])

    def test_hidden_withdrawal_on_apply_invalidates_destination(self):
        self.pin()
        replies = iter((4, 'first', 'apply'))

        def prompt(page):
            answer = next(replies)
            if answer == 'apply':
                self.rows._snapshot().revoke(2)
            return answer

        self.assertEqual(edit_order(self.editor, prompt), 'stale')
        self.assertEqual([row.id for row in self.rows.home()], [1, 3, 4])

    def test_profile_switch_stops_before_another_prompt_and_retires_editor(self):
        self.pin()
        calls = []

        def prompt(page):
            calls.append(page)
            self.scope = ('other', 3)
            return 1

        self.assertEqual(edit_order(self.editor, prompt), 'stale')
        self.assertEqual(len(calls), 1)
        self.scope = ('viewer', 2)
        with self.assertRaises(PlaylistError):
            self.editor.save()

    def test_last_profile_probe_cannot_shift_a_preview_after_apply(self):
        self.pin()
        source = self.rows._snapshot()
        replies = iter((4, ('position', 3), 'apply'))
        probes = []

        def current():
            probes.append(None)
            if len(probes) == 2:
                source.revoke(2)
            return self.scope

        def prompt(page):
            answer = next(replies)
            if answer == 'apply':
                source._probe = current
            return answer

        self.assertEqual(edit_order(self.editor, prompt), 'stale')
        self.assertEqual([row.id for row in self.rows.home()], [1, 3, 4])

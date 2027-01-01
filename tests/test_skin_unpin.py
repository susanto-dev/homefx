"""Review and unpin fabricated lists without changing the catalogue."""
import pickle
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from tools.skin_order import edit_order
from tools.skin_playlists import Playlist, PlaylistCatalogue, PlaylistError, Title
from tools.skin_restart import SavedHome
from tools.skin_unpin import edit_unpin


class UnpinTests(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = folder.name
        self.scope = ('viewer', 2)
        self.lists = tuple(Playlist(i, f'Bay [{i}]', 'viewer' if i % 2 else 'Mira', bool(i % 2),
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
        self.pages = []
        replies = iter(actions)

        def prompt(page):
            self.pages.append(page)
            return next(replies)

        return edit_unpin(self.editor, prompt)

    def test_review_across_filters_and_save_separately(self):
        self.pin(100)
        saved = self.rows.settings()
        self.rows.move(4, 0)
        self.rows.hide(98)
        before = self.rows.settings()
        catalogue = self.rows.playlists()
        source = self.rows._snapshot()
        with patch.object(source, 'preview') as preview, patch.object(source, '_pin_headers', wraps=source._pin_headers) as find:
            self.assertEqual(self.play(('filter', 'BAY [98]'), 98, ('filter', 'VIEWER'), 1,
                                       'review', 'apply'), 'changed')
            self.assertLessEqual(find.call_count, 2)
            preview.assert_not_called()
        self.assertEqual(len(self.pages), 6)
        self.assertTrue(all(len(page.items) <= 10 for page in self.pages))
        self.assertEqual(self.pages[1].items, ((98, 'Bay (98) · Mira · Public', False, False),))
        self.assertEqual(self.pages[3].matches, 50)
        self.assertEqual(self.pages[3].selected, 1)
        review = self.pages[-1]
        self.assertTrue(review.reviewing)
        self.assertEqual((review.matches, review.selected), (2, 2))
        self.assertEqual(review.items, ((1, 'Bay (1) · viewer · Private', True, True),
                                        (98, 'Bay (98) · Mira · Public', False, True)))
        self.assertNotIn('Bay', repr(review))
        with self.assertRaises(TypeError):
            pickle.dumps(review)
        expected = tuple(pair for pair in before if pair[0].id not in (1, 98))
        self.assertEqual(self.rows.settings(), expected)
        self.assertEqual(self.rows.playlists(), catalogue)
        self.assertEqual(self.reopen().rows.settings(), saved)
        self.editor.save()
        reopened = self.reopen().rows
        self.assertEqual(reopened.settings(), expected)
        reopened.pin(98)
        self.assertEqual(reopened.home()[-1].id, 98)

    def test_edit_restores_selection_page_and_requires_new_review(self):
        self.pin(24)
        self.assertEqual(self.play(1, ('filter', 'mira'), 'next', 22, 'review', 'edit',
                                   22, 24, 'review', 'apply'), 'changed')
        self.assertEqual(self.pages[6], self.pages[4])
        self.assertEqual([item[0] for item in self.pages[-1].items], [1, 24])
        self.assertEqual([row.id for row in self.rows.home()], list(range(3, 24)))

    def test_all_selected_pages_must_be_reviewed_before_applying(self):
        self.pin(11)
        actions = (*range(1, 11), 'next', 11, 'review')
        marker = self.rows.revision
        self.assertEqual(self.play(*actions, 'apply'), 'cancelled')
        self.assertIs(self.rows.revision, marker)
        self.assertEqual(self.play(*actions, 'next', 'previous', 'next', 'apply'), 'changed')
        self.assertEqual(self.pages[-1].selected, 11)
        self.assertEqual(self.pages[-1].items, ((11, 'Bay (11) · viewer · Private', True, True),))
        self.assertEqual(self.rows.settings(), ())
        self.assertEqual(len(self.rows.playlists()), 100)

    def test_empty_cancel_and_malformed_replies_leave_pending_edits_intact(self):
        prompt = Mock()
        self.assertEqual(edit_unpin(self.editor, prompt), 'empty')
        prompt.assert_not_called()
        self.pin(12)
        self.rows.move(7, 0)
        before = self.rows.settings()
        marker = self.rows.revision
        for actions in ((1, 'apply'), ('all',), ('review',), (True,), (11,), (1, 'review', 2),
                        (1, 1, 'review'), (1, 'review', 'back'), (1, 'review', None), (1, 'review'),
                        (1, ('filter', 'no such list'), 2), (1, ('filter', 'x\n')), (1, ('filter', 'x' * 129))):
            with self.subTest(actions=actions):
                self.assertEqual(self.play(*actions), 'cancelled')
                self.assertIs(self.rows.revision, marker)
                self.assertEqual(self.rows.settings(), before)

    def test_nested_picker_is_busy_and_intervening_edit_invalidates_review(self):
        self.pin()
        nested = []

        def prompt(page):
            if page.reviewing:
                nested.append(edit_order(self.editor, prompt))
                nested.append(edit_unpin(self.editor, prompt))
                self.rows.hide(3)
                return 'apply'
            return 'review' if page.selected else 1

        self.assertEqual(edit_unpin(self.editor, prompt), 'stale')
        self.assertEqual(nested, ['busy', 'busy'])
        self.assertEqual([row.id for row in self.rows.home()], [1, 4])

    def test_final_probe_withdraws_hidden_pin_without_applying_other_removals(self):
        self.pin()
        source = self.rows._snapshot()
        probes = []

        def current():
            probes.append(None)
            if len(probes) == 2:
                source.revoke(2)
            return self.scope

        def prompt(page):
            if page.reviewing:
                source._probe = current
                return 'apply'
            return (1, 3, 'review')[page.selected]

        self.assertEqual(edit_unpin(self.editor, prompt), 'stale')
        self.assertEqual([row.id for row, _ in self.rows.settings()], [1, 3, 4])

    def test_profile_switch_blocks_review_and_retires_editor(self):
        self.pin()
        calls = []

        def prompt(page):
            calls.append(page)
            if page.selected:
                self.scope = ('other', 3)
                return 'review'
            return 1

        self.assertEqual(edit_unpin(self.editor, prompt), 'stale')
        self.assertEqual(len(calls), 2)
        self.scope = ('viewer', 2)
        with self.assertRaises(PlaylistError):
            self.editor.save()

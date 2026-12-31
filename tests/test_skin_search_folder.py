"""A local Search preview may visit only the same Home pin saved in Video."""
from unittest import TestCase
from unittest.mock import Mock, patch

from widget_fixtures import WidgetDirectoryFixture
from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_search_remote import SearchRemote, SearchView


class SearchFolderTests(WidgetDirectoryFixture, TestCase):
    def setUp(self):
        super().setUp()
        self.scope = ('synthetic-a', 2)
        self.read = Mock(wraps=self.library.widget_list)
        self.pages = []
        self.movies = tuple(Title('movie', i, f'Night {i}') for i in range(1, 23))
        self.items = self.items[1:] + [dict(type='movie', movie=dict(ids=dict(trakt=t.id), title=t.title))
                                       for t in self.movies]
        entries = (Title('show', 20, 'Night series'),) + self.movies
        pins = [Playlist(i, 'Night', self.scope[0], True, entries) for i in (2, 1)]
        self.catalogue = PlaylistCatalogue(*self.scope, pins, lambda: self.scope)
        self.home = HomeRows(self.catalogue)
        self.home.pin(2)
        self.home.pin(1)

    def open(self, *, control=402, first=False):
        self.search = SearchRemote(self.home)
        self.search.edit(control, 'Night')
        self.search.flush()
        self.card = self.search.press('right')
        self.header = self.search.matching_lists()
        if not first:
            self.header = self.search.press('down')
        preview = self.search.press('select')
        self.assertEqual(preview.state, 'preview')
        return preview

    def visit(self, **changes):
        options = dict(snapshot=self.preferences.widget_snapshot, read_list=self.read,
                       show=lambda state, cards: self.pages.append((state, cards)))
        return self.search.visit_folder(**dict(options, **changes))

    def test_filtered_find_restores_same_preview_slot_header_and_original_title(self):
        self.open()
        focused = self.search.find_title('Night 22')
        self.assertEqual((focused.page, focused.focus), (2, 1))
        self.read.assert_not_called()
        with (patch.object(self.catalogue, 'preview', wraps=self.catalogue.preview) as preview,
              patch.object(self.catalogue, 'search_titles', side_effect=AssertionError),
              patch.object(self.home, 'home', side_effect=AssertionError)):
            self.assertEqual(self.visit(), focused)
        preview.assert_called_once_with(1, 'movie', page=2)
        self.assertEqual(self.pages, [('loading', ()), ('ready', (('movie', 21, 'Night 21'),
                                                               ('movie', 22, 'Night 22')))])
        self.read.assert_called_once_with(self.preferences.widget_snapshot(self.scope[0])[2][0])
        self.assertEqual(self.search.press('select').panel.title_id, 22)
        self.assertEqual(self.visit(), SearchView('invalid'))
        self.assertEqual(self.search.press('back'), focused)
        self.assertEqual(self.search.press('back'), self.header)
        self.assertEqual(self.search.press('back'), self.card)

    def test_series_only_and_nested_keys_cannot_redirect_the_folder(self):
        preview = self.open(control=403)
        object.__setattr__(preview.preview, 'cards', (('movie', 99, 'Other'),))
        nested = []

        def show(state, cards):
            self.pages.append((state, cards))
            nested.append((self.visit().state, self.search.press('back').state, self.search.edit(402, 'other')))

        with self.home._dialog_lock:
            self.assertEqual(self.visit(), SearchView('busy'))
        restored = self.visit(show=show)
        self.assertEqual(restored.preview.cards, (('show', 20, 'Night series'),))
        self.assertEqual(self.pages[-1], ('ready', (('show', 20, 'Synthetic show'),)))
        self.assertEqual(nested, [('busy', 'busy', False)] * 2)
        self.assertEqual(self.read.call_count, 1)

    def test_hidden_or_unpinned_preview_cannot_contact_video_or_pin_itself(self):
        for action in (self.home.hide, self.home.unpin):
            action(1)
            self.open()
            snapshot = Mock()
            self.assertEqual(self.visit(snapshot=snapshot), SearchView('invalid'))
            snapshot.assert_not_called()
            self.assertFalse(self.home._pins.get(1))
            self.assertEqual(self.search.press('back'), self.header)
        self.read.assert_not_called()

    def test_same_name_never_substitutes_saved_neighbour(self):
        self.open(first=True)
        self.assertEqual(self.visit(), SearchView('selection_lost'))
        self.assertEqual(self.pages, [('loading', ())])
        self.read.assert_not_called()

    def test_loading_withdrawal_clears_search_before_read(self):
        self.open()
        self.assertEqual(self.visit(show=lambda *_: self.catalogue.revoke(1)), SearchView('selection_lost'))
        self.read.assert_not_called()
        self.assertEqual(self.search.flush(), SearchView('input'))

    def test_layout_change_or_deselection_on_back_clears_the_whole_preview(self):
        for change in (lambda: self.home.move(1, 0), lambda: self.preferences.save(self.scope[0], [])):
            self.open()

            def show(state, cards):
                if state == 'ready':
                    change()

            self.assertEqual(self.visit(show=show), SearchView('selection_lost'))
            self.assertEqual(self.search.flush(), SearchView('input'))

"""Open Home pins using Video's saved-selection and library fixture readers."""
from unittest import TestCase
from unittest.mock import Mock

from widget_fixtures import WidgetDirectoryFixture
from tools.skin_folder import visit_folder
from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_view import PlaylistView, playlist_view


class SkinFolderTests(WidgetDirectoryFixture, TestCase):
    def setUp(self):
        super().setUp()
        self.scope = ('synthetic-a', 2)
        self.pages = []
        self.prepare((Title('movie', 10, 'Movie'), Title('show', 20, 'Series')))

    def prepare(self, items):
        pins = [Playlist(i, 'Same', 'synthetic-a', True, items) for i in (1, 2)]
        self.catalogue = PlaylistCatalogue(*self.scope, pins, lambda: self.scope)
        self.home = HomeRows(self.catalogue)
        self.home.pin(2)
        self.home.pin(1)
        self.selection = playlist_view(self.home, 201, previous=1)
        self.read = Mock(wraps=self.library.widget_list)

    def visit(self, **overrides):
        args = dict(snapshot=self.preferences.widget_snapshot, read_list=self.read,
                    show=lambda state, cards: self.pages.append((state, cards)))
        return visit_folder(self.home, self.selection, **dict(args, **overrides))

    def test_open_by_saved_key_and_restore_reordered_focus(self):
        def show(state, cards):
            self.pages.append((state, cards))
            if state == 'ready':
                self.home.move(1, 0)

        back = self.visit(show=show)
        self.assertEqual((back.state, back.selected_id, back.focus), ('ready', 1, 0))
        self.assertEqual(self.pages, [('loading', ()), ('ready', (
            ('movie', 10, '(B)Synthetic movie(/B)'), ('show', 20, 'Synthetic show')))])
        self.read.assert_called_once_with(self.preferences.widget_snapshot('synthetic-a')[2][0])

    def test_only_saved_pins_open_even_with_identical_headings(self):
        self.selection = playlist_view(self.home, 201, previous=2)
        self.assertEqual(self.visit(), PlaylistView('unavailable'))
        self.assertEqual(self.pages, [('loading', ())])
        self.read.assert_not_called()

    def test_profile_switch_during_loading_suppresses_both_readers(self):
        snapshot = Mock()
        self.assertEqual(self.visit(snapshot=snapshot, show=lambda *_: setattr(self, 'scope', ('synthetic-b', 2))),
                         PlaylistView('unavailable'))
        snapshot.assert_not_called()
        self.read.assert_not_called()

    def test_video_deselection_during_read_discards_all_cards(self):
        def withdraw(ref):
            result = self.library.widget_list(ref)
            self.preferences.save('synthetic-a', [])
            return result

        self.assertEqual(self.visit(read_list=withdraw), PlaylistView('unavailable'))
        self.assertEqual(self.pages, [('loading', ())])

    def test_home_revocation_during_read_discards_all_cards(self):
        def withdraw(ref):
            self.catalogue.revoke(1)
            return self.library.widget_list(ref)

        self.assertEqual(self.visit(read_list=withdraw), PlaylistView('unavailable'))
        self.assertEqual(self.pages, [('loading', ())])

    def test_neighbour_withdrawn_at_return_guard_cannot_leak_in_home_labels(self):
        returning = False

        def show(state, cards):
            nonlocal returning
            returning = state == 'ready'

        def read(ref):
            result = self.library.widget_list(ref)
            check = result['guard']

            def guard():
                if returning:
                    self.catalogue.revoke(2)
                return check()

            return dict(result, guard=guard)

        self.assertEqual(self.visit(read_list=read, show=show), PlaylistView('selection_lost'))

    def test_hidden_pin_on_back_never_restores_the_neighbour(self):
        def show(state, cards):
            if state == 'ready':
                self.home.hide(1)

        self.assertEqual(self.visit(show=show), PlaylistView('selection_lost'))

    def test_movies_filter_before_paging_and_preserve_control(self):
        self.items = self.items[1:] + [dict(type='movie', movie=dict(ids=dict(trakt=i), title=f'Film {i}'))
                                       for i in range(1, 22)]
        self.prepare((Title('show', 20, 'Series'),) + tuple(Title('movie', i, 'Film') for i in range(1, 22)))
        self.selection = playlist_view(self.home, 202, previous=1)
        back = self.visit(page=2)
        self.assertEqual(back, self.selection)
        self.assertEqual(self.pages[-1], ('ready', (('movie', 21, 'Film 21'),)))

    def test_empty_next_page_replaces_loading_without_a_placeholder_card(self):
        self.assertEqual(self.visit(page=2), self.selection)
        self.assertEqual(self.pages, [('loading', ()), ('empty', ())])

    def test_changed_video_membership_requires_fresh_home_page(self):
        self.items.reverse()
        self.assertEqual(self.visit(), PlaylistView('unavailable'))
        self.assertEqual(self.pages, [('loading', ())])

    def test_deselection_during_folder_drops_return_labels_and_focus(self):
        def show(state, cards):
            if state == 'ready':
                self.preferences.save('synthetic-a', [])

        self.assertEqual(self.visit(show=show), PlaylistView('unavailable'))

    def test_stale_selection_cannot_read_after_pin_is_restored(self):
        self.home.hide(1)
        self.home.pin(1)
        self.assertEqual(self.visit(), PlaylistView('unavailable'))
        self.assertEqual(self.pages, [])
        self.read.assert_not_called()

    def test_reentrant_loading_and_reader_denial_leave_reservation_reusable(self):
        nested = []

        def show(state, cards):
            nested.append(self.visit())

        denied = Mock(side_effect=PermissionError('private fixture'))
        self.assertEqual(self.visit(show=show, read_list=denied), PlaylistView('unavailable'))
        self.assertEqual(nested, [PlaylistView('busy')])
        self.read.assert_not_called()
        self.assertEqual(self.visit(), self.selection)

    def test_revocation_on_final_video_guard_clears_loading(self):
        def read(ref):
            result = self.library.widget_list(ref)
            original = result['guard']

            def check():
                original()
                if guard.call_count == 2:
                    self.catalogue.revoke(1)

            guard = Mock(side_effect=check)
            return dict(result, guard=guard)

        self.assertEqual(self.visit(read_list=read), PlaylistView('unavailable'))
        self.assertEqual(self.pages, [('loading', ())])

    def switched_reader(self, when, switch):
        def read(ref):
            result = self.library.widget_list(ref)

            def check():
                result['guard']()
                if guard.call_count == when:
                    switch()

            guard = Mock(side_effect=check)
            return dict(result, guard=guard)
        return read

    def test_profile_change_in_video_guard_suppresses_cards(self):
        read = self.switched_reader(2, lambda: setattr(self, 'scope', ('synthetic-b', 2)))
        self.assertEqual(self.visit(read_list=read), PlaylistView('unavailable'))
        self.assertEqual(self.pages, [('loading', ())])

    def test_profile_change_in_return_guard_suppresses_home_labels(self):
        read = self.switched_reader(3, lambda: setattr(self, 'scope', ('synthetic-b', 2)))
        self.assertEqual(self.visit(read_list=read), PlaylistView('selection_lost'))

    def test_deselection_in_last_home_probe_suppresses_cards(self):
        def probe():
            self.preferences.save('synthetic-a', [])
            return self.scope

        read = self.switched_reader(2, lambda: setattr(self.catalogue, '_probe', probe))
        self.assertEqual(self.visit(read_list=read), PlaylistView('unavailable'))
        self.assertEqual(self.pages, [('loading', ())])

    def mixed_folder(self):
        # Video IDs are per kind. Movie 1 and series 1 are distinct titles.
        titles = tuple(Title(kind, number, f'Title {number}')
                       for number in range(1, 1001) for kind in ('movie', 'show'))
        self.prepare(titles)
        items = [dict(kind=item.kind, trakt_id=item.id, title=item.title,
                      id=f'trakt:{item.kind}:{item.id}', item_ref=f'{index:064x}',
                      playable=False, watched=None) for index, item in enumerate(titles)]
        return dict(items=items, guard=lambda: None, unsupported_count=0)

    def test_last_mixed_and_filtered_pages_keep_distinct_video_ids(self):
        result = self.mixed_folder()
        for control, page, kinds, start in ((201, 100, ('movie', 'show'), 991),
                                            (202, 50, ('movie',), 981), (203, 50, ('show',), 981)):
            with self.subTest(control=control):
                self.selection = playlist_view(self.home, control, previous=1)
                expected = tuple((kind, index, f'Title {index}')
                                 for index in range(start, 1001) for kind in kinds)
                self.assertEqual(self.visit(read_list=lambda _: result, page=page), self.selection)
                self.assertEqual(self.pages[-1], ('ready', expected))

    def test_hidden_last_series_can_veto_first_movie_page(self):
        result = self.mixed_folder()
        self.selection = playlist_view(self.home, 202, previous=1)
        items = result['items']
        last = items[-1]
        for change in (dict(item_ref=items[0]['item_ref']), dict(item_ref='invalid'),
                       dict(id='trakt:show:1', trakt_id=1), dict(playable=True)):
            with self.subTest(change=change):
                self.pages.clear()
                items[-1] = dict(last, **change)
                self.assertEqual(self.visit(read_list=lambda _: result), PlaylistView('unavailable'))
                self.assertEqual(self.pages, [('loading', ())])

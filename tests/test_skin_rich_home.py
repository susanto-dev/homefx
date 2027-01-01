"""Read optional synthetic details only for the focused Home card."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import patch

import test_skin_remote_saved as saved
from tools import skin_panel
from tools.skin_details import open_details
from tools.skin_home import HomeRows
from tools.skin_panel import details_panel
from tools.skin_playlists import ListingInfo, Playlist, PlaylistCatalogue, Title
from tools.skin_remote import HomeRemote, RemoteView
from tools.skin_view import home_window


class RichHomeTests(TestCase):
    def setUp(self):
        self.scope = ('viewer', 1)
        self.movie = Title('movie', 7, '[B]Film', ListingInfo('[I] $INFO[x]\nMoon', 7.2, 11))
        self.show = Title('show', 7, 'Series', ListingInfo('Night'))
        self.listing = Playlist(1, 'Weekend', 'viewer', True, (self.movie, self.show))

    def home(self, listings):
        self.source = PlaylistCatalogue(*self.scope, listings, lambda: self.scope)
        self.rows = HomeRows(self.source)
        for listing in listings:
            self.rows.pin(listing.id)
        return HomeRemote(self.rows)

    def test_select_only_formats_the_focused_card_in_a_large_home(self):
        others = tuple(Title('movie', i, 'Other') for i in range(100, 198))
        alias = replace(self.movie, info=ListingInfo('Other listing'))
        remote = self.home([replace(self.listing, id=i, items=(
            self.movie if i == 2 else alias, self.show, *others)) for i in range(1, 101)])
        with (patch.object(self.source, 'preview', wraps=self.source.preview) as preview,
              patch.object(skin_panel, '_listing_description', wraps=skin_panel._listing_description) as render):
            remote.press('down')
            self.assertEqual(preview.call_count, 2)
            card = remote.press('down')
            self.assertEqual(card.window.rows[1].cards[0], ('movie', 7, '(B)Film'))
            self.assertEqual(preview.call_count, 2)
            render.assert_not_called()
            panel = remote.press('select').panel
            self.assertEqual([call.args[0] for call in preview.call_args_list], [1, 2, 2])
            render.assert_called_once_with(self.movie.info)
            self.assertEqual(panel.description, '(I) ＄INFO(x) Moon\n\nTrakt rating: 7.2/10 (11 votes).')
            self.assertNotIn('Moon', repr(panel))
            self.assertEqual(remote.press('back'), card)
            self.assertEqual(preview.call_count, 5)
            render.assert_called_once()
        remote.press('right')
        self.assertEqual(remote.press('select').panel.description, 'Night')
        remote.press('back')
        remote.press('up')
        self.assertEqual(remote.press('select').panel.description, 'Other listing')

    def test_filtered_later_page_and_invalid_optional_fields(self):
        prefix = tuple(Title('movie', i, 'Other') for i in range(100, 120))
        for info, expected in ((ListingInfo('Later', float('nan'), 9), 'Later'),
                               (ListingInfo('x' * 4097, 8, 3), 'Trakt rating: 8.0/10 (3 votes).'),
                               (ListingInfo('  ', 8, True), ''), (object(), ''), (None, '')):
            with self.subTest(expected=expected):
                self.home([replace(self.listing, items=(self.show, *prefix, replace(self.movie, info=info)))])
                window = home_window(self.rows, 202, first=1, count=1, page=2)
                selection = open_details(self.rows, window, 1, 'movie', 7)
                self.assertEqual(details_panel(self.rows, selection).description, expected)

    def test_last_probe_loss_discards_every_field(self):
        for loss in ('profile', 'withdrawal', 'other_pin'):
            with self.subTest(loss=loss):
                remote = self.home([self.listing, replace(self.listing, id=2)])
                remote.press('down')
                probes = []

                def check():
                    probes.append(True)
                    if len(probes) == last:
                        if loss == 'profile':
                            return ('viewer', 2)
                        self.source.revoke(1 if loss == 'withdrawal' else 2)
                    return self.scope

                self.source._probe = check
                last = None
                self.assertIn('Moon', remote.press('select').panel.description)
                last = len(probes)
                probes.clear()
                self.assertEqual(remote.press('select'), RemoteView('selection_lost'))
                self.assertIsNone(remote.panel)

    def test_saved_refresh_ignores_display_edits_and_drops_withdrawn_details(self):
        for series in (False, True):
            with self.subTest(series=series):
                session = saved.SavedHomeRemoteTests()
                self.addCleanup(session.doCleanups)
                case = session.open(series=series)
                items = tuple(replace(item, info=ListingInfo('About ' + item.title)) for item in case.pin.items)
                source = PlaylistCatalogue(*case.scope, [replace(case.pin, items=items)], lambda: case.scope)
                case.home.refresh(source)
                session.tabs.press('down')
                remote = session.tabs.active
                if series:
                    remote.press('right')
                panel = remote.press('select').panel
                if series:
                    self.assertTrue(remote.choose_episode(panel, case.series, lambda _: 1))
                object.__setattr__(panel, 'description', 'Substitute')
                current = session.refresh(panel).panel
                self.assertEqual(current.state, 'resume')
                self.assertEqual(current.description, 'About Series' if series else 'About Private movie')

                def withdraw(ref):
                    result = case.read(ref)
                    source.revoke(1)
                    return result

                self.assertEqual(session.refresh(current, read_list=withdraw), RemoteView('selection_lost'))
                self.assertIsNone(source.get(1))
                self.assertIsNone(remote.panel)

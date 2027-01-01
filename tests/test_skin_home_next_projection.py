"""Recheck a named Home successor without redrawing its full overview."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import Mock, patch

import test_skin_remote_next as fixture
from test_native_next import NEXT
from tools import skin_panel
from tools.skin_playlists import ListingInfo, Playlist, PlaylistCatalogue
from tools.skin_remote import HomeRemote


class HomeNextProjectionTests(TestCase):
    def setUp(self):
        self.case = fixture.HomeRemoteNextTests()
        self.case.open_series = self.open_home
        self.case.setUp()
        self.case.series[1]['title'] = 'Crossing [Part $1]'
        self.confirm = Mock(return_value=True)
        self.probe.reset_mock()

    def open_home(self, rows, titles):
        self.scope = ('viewer', 4)
        self.probe = Mock(return_value=self.scope)
        info = ListingInfo('Night $ [name]\n' * 256, 8.5, 123)
        shows = titles[0], replace(titles[1], info=info)
        lists = [Playlist(i, f'Pin {i}', 'viewer', True, shows) for i in (5, 6)]
        catalogue = self.case.catalogue = PlaylistCatalogue(*self.scope, lists, self.probe)
        rows.refresh(catalogue)
        rows.pin(6)
        rows.hide(6)
        remote = HomeRemote(rows)
        remote.press('down')
        return remote

    def choose(self):
        case = self.case
        return case.remote.choose_next(case.panel, case.read, self.confirm, show_titles=True)

    def test_only_confirmation_needs_the_overview_before_explicit_source_and_return(self):
        case = self.case
        with patch.object(skin_panel, '_listing_description', wraps=skin_panel._listing_description) as describe:
            self.assertTrue(self.choose())
            self.confirm.assert_called_once()
            offer = self.confirm.call_args.args[0]
            self.assertIn('Night ＄ (name)', offer.description)
            self.assertEqual((offer.episode_title, offer.progress), ('Crossing (Part ＄1)', 'Next · S3E1'))
            case.local.assert_not_called()
            self.assertEqual(case.request(), 'accepted')
            describe.assert_called_once()
            self.assertEqual((case.read.call_count, self.probe.call_count), (7, 306))
        case.local.assert_called_once_with(NEXT)
        handle = case.source.local_callbacks
        handle.callback('onPlayBackStopped')()
        self.assertEqual(case.remote.take_focus(handle), case.card)

    def test_hidden_pin_withdrawn_by_last_account_probe_still_retires_the_offer(self):
        case = self.case
        revoked = []

        def revoke():
            # The focused row was already resolved. No additional card
            # render should be needed to notice a changed layout.
            if self.probe.call_count == 14:
                case.catalogue.revoke(6)
                revoked.append(6)
            return self.scope

        def confirm(_):
            self.probe.reset_mock()
            self.probe.side_effect = revoke
            return True

        self.confirm.side_effect = confirm
        self.assertFalse(self.choose())
        self.assertEqual(revoked, [6])
        self.assertEqual(case.read.call_count, 2)
        self.assertEqual(case.request(), 'invalid')
        case.local.assert_not_called()
        self.assertEqual(case.source.recorded, ())

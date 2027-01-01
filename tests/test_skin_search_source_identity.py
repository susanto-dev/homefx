"""A source request needs one checked title, while Back needs the entire page."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import patch

import test_skin_search_journey as journey
import test_skin_trakt_find as find
from tools import skin_unified_search as search
from tools.skin_playlists import PlaylistError


class SourceIdentityTests(TestCase):
    def test_source_checks_reuse_only_the_chosen_movie_then_restore_all_cards(self):
        case = find.TraktFindTests()
        case.setUp()
        case.open()
        target = case.find('1999')
        self.assertEqual((target.page, target.card), (100, 18))
        flow = case.flow
        flow.probe.reset_mock()
        panel = flow.press('select').panel
        with (patch.object(search, '_plain', wraps=search._plain) as labels,
              patch.object(search._Origin, '_response_card', autospec=True,
                           side_effect=search._Origin._response_card) as checks):
            self.assertEqual(flow.request(panel), 'accepted')
            self.assertEqual([args.args[2].title for args in checks.call_args_list], ['Night 1999 Encore'] * 30)
            checks.reset_mock()
            callbacks = flow.source.local_callbacks
            callbacks.callback('onPlayBackStopped')()
            self.assertEqual(case.remote.take_focus(callbacks), target)
            self.assertEqual(checks.call_count, len(target.cards))
            labels.assert_not_called()
        self.assertEqual(flow.probe.call_count, 78)
        flow.reader.assert_called_once_with(dict(kind='movie', trakt_id=1999))
        case.read.assert_called_once()

    def test_new_selection_on_last_profile_probe_retires_previous_source_before_read(self):
        case = journey.SearchJourneyTests()
        case.setUp()
        page = case.movies()
        selected = page.select(case.rows, 'movie', 29)
        case.probe.reset_mock()
        current = []

        def switch():
            if case.probe.call_count == 2:
                case.probe.side_effect = None
                current.append(page.select(case.rows, 'movie', 30))
            return case.scope

        case.probe.side_effect = switch
        self.assertNotEqual(case.request(selected, lambda *_: 0), 'accepted')
        case.reader.assert_not_called()
        self.assertEqual(current[0].card(case.rows), ('movie', 30, 'Night (30)'))

    def test_standalone_response_still_checks_label_and_exact_media_identity(self):
        case = journey.SearchJourneyTests()
        case.setUp()
        page = case.local.search_trakt(case.rows, case.fixture)
        selected = page.select(case.rows, 'movie', 1)
        self.assertEqual(selected.card(case.rows), ('movie', 1, 'Night (1)'))
        for changed in (replace(selected, _label='Night [1]'), replace(selected, _title_id=True),
                        replace(selected, _title_id=41)):
            with self.assertRaisesRegex(PlaylistError, '^selection_lost$'):
                changed.card(case.rows)

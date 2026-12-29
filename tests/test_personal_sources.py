"""Personal source priority, opt-in discovery and explicit selection offline."""
import unittest
from unittest.mock import Mock

from tools.direct_selection import DirectSelection
from tools.native_session import RecordingSession
from tools.personal_sources import choose_source

TITLE = {'kind': 'episode', 'show_trakt_id': 12, 'season': 2, 'episode': 3}
LOCAL = '/homefx-rehearsal/demo.mkv'
HOST = 'https://host.example/demo'
PLAYABLE = 'https://media.example/demo.mp4'
CLOUD = 'cloud:demo'


def source(fixture, **changes):
    return dict({'identity': TITLE.copy(), 'fixture': fixture, 'authorized': True,
                 'generation': 2}, **changes)


class PersonalSources(unittest.TestCase):
    def setUp(self):
        self.search = Mock(return_value=[source(HOST)])
        self.picker = Mock(return_value=0)
        self.selected = Mock()
        self.generation = 2
        self.cancelled = False

    def choose(self, **changes):
        options = dict(local=[], supplied=[], cloud=[], picker=self.picker,
                       search=self.search, selected=self.selected,
                       reviewed=True, configured=True, enabled=True,
                       current_generation=lambda: self.generation,
                       cancelled=lambda: self.cancelled)
        return choose_source(TITLE.copy(), 2, **dict(options, **changes))

    def test_available_personal_sources_skip_search_and_preserve_explicit_choice(self):
        self.picker.return_value = 2
        supplied = [source(PLAYABLE), source(CLOUD)]
        self.assertEqual(self.choose(local=[source(LOCAL)], supplied=supplied,
                                     cloud=[source(CLOUD), source('cloud:another')]), 'selected')
        self.picker.assert_called_once_with((('local', 'local', 0), ('supplied', 'direct', 1),
                                             ('supplied', 'cloud', 2), ('cloud', 'cloud', 3)), (), True)
        self.selected.assert_called_once_with(TITLE, 2, 'supplied', 'cloud', CLOUD)
        self.search.assert_not_called()

    def test_single_local_choice_reaches_only_the_recording_player(self):
        player = Mock()
        player.play.return_value = None
        session = RecordingSession(player, 2, lambda: False, lambda: 2)

        def record(title, generation, origin, route, fixture):
            session.choose(title, [dict(identity=title, fixture=fixture, authorized=True)], lambda _: 0)

        self.assertEqual(self.choose(local=[source(LOCAL)], selected=record), 'selected')
        self.picker.assert_called_once()
        player.play.assert_called_once_with(item=LOCAL)
        self.search.assert_not_called()

    def test_confirmed_absence_queries_once_then_waits_for_selection_before_approval(self):
        approvals = []

        def prepare(title, generation, origin, route, fixture):
            approvals.append(DirectSelection(title, fixture, generation))

        self.picker.return_value = -1
        self.assertEqual(self.choose(selected=prepare), 'cancelled')
        self.assertEqual(approvals, [])
        self.search.assert_called_once_with(TITLE)
        self.picker.assert_called_once_with((('external', 'host', 0),), (), False)
        self.picker.return_value = 0
        self.assertEqual(self.choose(selected=prepare), 'selected')
        self.assertIsNone(approvals[0].consume(TITLE, 2))  # No implicit approval.

    def test_every_personal_group_needs_confirmed_absence_to_search(self):
        self.picker.return_value = -1
        for group in ('local', 'supplied', 'cloud'):
            for unknown in (None, False, [source(CLOUD, authorized=1)],
                            [source(CLOUD, generation=3)], [source(CLOUD, identity=dict(TITLE, episode=4))]):
                with self.subTest(group=group, unknown=unknown):
                    self.assertEqual(self.choose(**{group: unknown}), 'cancelled')
                    self.picker.assert_called_with((), (group,), True)
        self.search.assert_not_called()
        self.selected.assert_not_called()

    def test_manual_alternatives_preserve_prior_choices_and_unknowns(self):
        self.picker.side_effect = ['search', 1]
        self.assertEqual(self.choose(local=[source(LOCAL)], cloud=None), 'selected')
        self.search.assert_called_once_with(TITLE)
        self.picker.assert_called_with((('local', 'local', 0), ('external', 'host', 1)), ('cloud',), False)
        self.selected.assert_called_once_with(TITLE, 2, 'external', 'host', HOST)

    def test_missing_permission_blocks_automatic_and_manual_discovery(self):
        self.picker.return_value = 'search'
        for flag in ('reviewed', 'configured', 'enabled'):
            for missing in (False, None, 1):
                self.assertEqual(self.choose(**{flag: missing}), 'empty')
                self.assertEqual(self.choose(cloud=None, **{flag: missing}), 'invalid')
        self.search.assert_not_called()
        self.selected.assert_not_called()

    def test_external_failure_never_retries_or_echoes_the_payload(self):
        self.picker.return_value = 'search'
        self.search.side_effect = TimeoutError(HOST)
        self.assertEqual(self.choose(), 'invalid')
        self.picker.assert_called_once_with((), ('external',), False)
        self.search.assert_called_once()
        self.selected.assert_not_called()

    def test_external_batch_rejects_partial_or_non_fixture_results(self):
        self.search.return_value = [source(HOST), source('https://example.org/private')]
        self.picker.return_value = -1
        self.assertEqual(self.choose(), 'cancelled')
        self.picker.assert_called_once_with((), ('external',), False)
        self.selected.assert_not_called()

    def test_callback_cancellation_and_account_replacement_discard_pending_work(self):
        def cancel(*_):
            self.cancelled = True
            return 'search'

        self.assertEqual(self.choose(picker=cancel, cloud=[source(CLOUD)]), 'cancelled')
        self.search.assert_not_called()
        self.cancelled = False

        def replace(*_):
            self.generation += 1
            return 0

        self.assertEqual(self.choose(picker=replace, supplied=[source(HOST)]), 'session_changed')
        self.generation = 2
        self.search.side_effect = replace
        self.assertEqual(self.choose(), 'session_changed')
        self.picker.assert_not_called()
        self.selected.assert_not_called()

    def test_menu_cannot_redirect_an_existing_choice_by_mutating_input(self):
        original = source(HOST)

        def redirect(*_):
            original.update(fixture=PLAYABLE)
            return 0

        self.assertEqual(self.choose(supplied=[original], picker=redirect), 'selected')
        self.selected.assert_called_once_with(TITLE, 2, 'supplied', 'host', HOST)
        self.search.assert_not_called()

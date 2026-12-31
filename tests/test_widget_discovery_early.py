"""Saved Video choices while later personal groups are still unchecked."""
from unittest import TestCase
from unittest.mock import Mock

import test_widget_discovery as discovery
from tools.source_discovery import DiscoveryTiming


class SavedEarlyChoiceTests(TestCase):
    def setUp(self):
        case = self.case = discovery.WidgetDiscoveryTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        self.menu = case.source_menu
        self.ready = Mock(return_value=0)

    def groups(self):
        return [name for name, _ in self.case.reads]

    def test_early_movie_choice_skips_two_reads_and_restores_reordered_focus_after_stop(self):
        case = self.case
        self.assertEqual(case.discover(when_ready=self.ready), 'accepted')
        self.ready.assert_called_once_with(('supplied', 'cloud'))
        case.picker.assert_called_once_with((('local', 'local', 0),), ('supplied', 'cloud'), False)
        self.assertEqual(self.groups(), ['local'])
        self.assertEqual(self.menu.timing, DiscoveryTiming(3, 3, 3, 3))
        self.assertEqual(self.menu.recorded, (discovery.FILE,))
        handle = self.menu.local_callbacks
        handle.callback('onAVStarted')()
        stop = handle.callback('onPlayBackStopped')
        case.items.reverse()
        fresh = case.reopen().widget_list(case.ref)
        self.assertIsNone(self.menu.take_focus(handle, case.ref, fresh))
        stop()
        self.assertEqual(self.menu.take_focus(handle, case.ref, fresh), 1)
        self.assertIsNone(self.menu.take_focus(handle, case.ref, fresh))

    def test_finish_checks_only_remaining_groups_then_returns_to_selected_episode(self):
        case = self.case
        data, route, episode = case.episode_view()
        data.calls.clear()

        def pick(labels, unknown, can_search):
            case.now += 30_000
            return 'finish' if unknown else 1

        case.picker.side_effect = pick
        self.assertEqual(case.discover(episode, when_ready=self.ready), 'accepted')
        self.ready.assert_called_once_with(('supplied', 'cloud'))
        self.assertEqual(self.groups(), ['local', 'supplied', 'cloud'])
        self.assertEqual([args.args[1] for args in case.picker.call_args_list], [('supplied', 'cloud'), ()])
        self.assertEqual(self.menu.timing, DiscoveryTiming(3, 3, 3, 100))
        self.assertEqual(self.menu.recorded, ())
        self.assertEqual(self.menu.media_recorded, (discovery.MEDIA,))
        self.assertEqual(data.calls, [])
        handle = self.menu.media_callbacks
        handle.callback('onAVStarted')()
        handle.callback('onPlayBackStopped')()
        data.pauses.clear()
        data.library.clear()
        fresh = data.library.widget_episodes(*route)
        index = self.menu.take_focus(handle, route, fresh)
        self.assertEqual(fresh['items'][index]['episode'], 3)

    def test_failed_local_is_distinct_from_unchecked_cloud_for_a_direct_choice(self):
        case = self.case

        def failed(title):
            case.now += 3
            raise TimeoutError

        self.assertEqual(case.discover(local=failed, when_ready=self.ready), 'accepted')
        self.ready.assert_called_once_with(('cloud',))
        case.picker.assert_called_once_with((('supplied', 'direct', 0),), ('local', 'cloud'), False)
        self.assertEqual(self.menu.waits_ns, dict(local=3, supplied=7))
        self.assertEqual(self.menu.media_recorded, (discovery.MEDIA,))

    def test_keep_checking_waits_for_all_groups_before_first_choice(self):
        self.ready.return_value = 1
        self.assertEqual(self.case.discover(when_ready=self.ready), 'accepted')
        self.assertEqual(self.groups(), ['local', 'supplied', 'cloud'])
        self.case.picker.assert_called_once()
        self.assertEqual(self.menu.timing, DiscoveryTiming(3, 100, 100, 100))

    def test_back_on_early_picker_never_continues_or_reenters_discovery(self):
        case = self.case
        nested = []

        def back(*_):
            nested.append(case.discover())
            return -1

        case.picker.side_effect = back
        self.assertEqual(case.discover(when_ready=self.ready), 'cancelled')
        self.assertEqual(nested, ['busy'])
        self.assertEqual(self.groups(), ['local'])
        case.assert_no_recording()

    def test_saved_view_withdrawn_while_requesting_finish_blocks_remaining_reads(self):
        case = self.case

        def withdraw(*_):
            case.preferences.save('synthetic-a', [])
            return 'finish'

        case.picker.side_effect = withdraw
        self.assertEqual(case.discover(when_ready=self.ready), 'cancelled')
        self.assertEqual(self.groups(), ['local'])
        case.assert_no_recording()

    def test_lost_local_grant_while_checking_remaining_groups_blocks_second_picker(self):
        case = self.case
        rows = case.reader('local', 3, discovery.FILE)(case.movie.identity)
        case.picker.return_value = 'finish'

        def withdraw(title):
            rows.clear()
            return []

        self.assertEqual(case.discover(local=lambda _: rows, supplied=withdraw, when_ready=self.ready), 'cancelled')
        self.assertEqual(list(self.menu.waits_ns), ['local', 'supplied'])
        case.picker.assert_called_once()
        case.assert_no_recording()

    def test_ready_prompt_loses_saved_view_before_opening_picker(self):
        case = self.case

        def withdraw(remaining):
            case.preferences.save('synthetic-a', [])
            return 0

        self.assertEqual(case.discover(when_ready=withdraw), 'cancelled')
        self.assertEqual(self.groups(), ['local'])
        case.picker.assert_not_called()
        case.assert_no_recording()

    def test_early_prompt_cannot_broaden_scoped_or_external_pass(self):
        case = self.case
        search = Mock(return_value=[])
        for options in (dict(scope='local'), dict(search=search, reviewed=True, enabled=True, configured=True)):
            with self.subTest(options=options):
                self.assertEqual(case.discover(when_ready=self.ready, **options), 'invalid')
        self.assertEqual(case.reads, [])
        self.ready.assert_not_called()
        search.assert_not_called()

    def test_missing_readers_never_appear_as_pending(self):
        case = self.case
        case.picker.return_value = -1
        for supplied, cloud, pending in ((None, case.reader('cloud', 90, 'cloud:one'), ('cloud',)),
                                        (case.reader('supplied', 7, discovery.MEDIA), None, ('supplied',)),
                                        (None, None, ())):
            with self.subTest(pending=pending):
                self.ready.reset_mock()
                self.assertEqual(case.discover(when_ready=self.ready, supplied=supplied, cloud=cloud), 'cancelled')
                if pending:
                    self.ready.assert_called_once_with(pending)
                else:
                    self.ready.assert_not_called()
                self.assertEqual(case.picker.call_args.args[1], ('supplied', 'cloud'))
        self.assertEqual(self.groups(), ['local'] * 3)

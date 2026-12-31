"""Personal choices from synthetic Development Video widgets, independent of skin."""
from unittest import TestCase
from unittest.mock import Mock

import test_trakt_episode_filter as episodes
from widget_fixtures import WidgetDirectoryFixture
from tools.episode_origin import EpisodeOrigin
from tools.list_origin import ListOrigin
from tools.native_playback import EventResult
from tools.source_discovery import DiscoveryTiming
from tools.widget_source import WidgetSource
from resources.lib.trakt_auth import TokenSet


FILE = '/homefx-rehearsal/one.mkv'
MEDIA = 'https://media.example/one.mp4'


class WidgetDiscoveryTests(WidgetDirectoryFixture, TestCase):
    def setUp(self):
        super().setUp()
        self.ref = self.library.widget_sources()['items'][0]['ref']
        self.movie = ListOrigin(self.ref, self.library.widget_list(self.ref), 0)
        self.generation = 4
        self.now = 0
        self.reads = []
        self.picker = Mock(return_value=0)
        self.source_menu = WidgetSource(4, lambda: self.abort, lambda: self.generation, clock=lambda: self.now)
        self.calls.clear()

    def reader(self, group, wait, fixture):
        def read(title):
            self.reads.append((group, title.copy()))
            self.now += wait
            return [dict(identity=title, authorized=True, fixture=fixture, generation=4)]
        return read

    def discover(self, origin=None, **overrides):
        args = dict(requested=True, picker=self.picker, local=self.reader('local', 3, FILE),
                    supplied=self.reader('supplied', 7, MEDIA), cloud=self.reader('cloud', 90, 'cloud:one'))
        return self.source_menu.discover(self.movie if origin is None else origin, **dict(args, **overrides))

    def episode_view(self):
        data = episodes.EpisodeFilterTests()
        self.addCleanup(data.doCleanups)
        data.setUp()
        route = data.ref, data.item, 1, 'aired_unwatched'
        return data, route, EpisodeOrigin(route, data.library.widget_episodes(*route), 0)

    def assert_no_recording(self):
        self.assertEqual((self.source_menu.recorded, self.source_menu.media_recorded), ((), ()))
        self.assertEqual((self.source_menu.timing.automatic_calls, self.source_menu.timing.manual_calls), (0, 0))

    def test_saved_movie_local_choice_consumes_reordered_focus_only_after_stop_delivery(self):
        menu = self.source_menu
        self.assertEqual(self.discover(requested=1), 'ignored')
        self.assertEqual(self.discover(scope='external'), 'invalid')
        self.assertEqual(self.reads, [])
        self.assertEqual(self.discover(scope='local'), 'accepted')
        self.assertEqual(self.reads, [('local', dict(kind='movie', trakt_id=10))])
        self.assertEqual(menu.timing, DiscoveryTiming(3, 3, 3, 3))
        self.assertEqual(menu.recorded, (FILE,))
        self.assertEqual(menu.media_recorded, ())
        self.assertEqual(self.calls, [])
        handle = menu.local_callbacks
        handle.callback('onAVStarted')()
        stop = handle.callback('onPlayBackStopped')
        self.items.reverse()
        fresh = self.reopen().widget_list(self.ref)
        self.calls.clear()
        self.assertIsNone(menu.take_focus(handle, self.ref, fresh))
        self.assertEqual(self.discover(scope='supplied'), 'busy')
        self.assertEqual(len(self.reads), 1)
        stop()
        self.assertEqual(menu.take_focus(handle, self.ref, fresh), 1)
        self.assertIsNone(menu.take_focus(handle, self.ref, fresh))
        self.assertEqual(self.calls, [])

    def test_profile_switch_spends_return_without_restoring_previous_focus(self):
        menu = self.source_menu = WidgetSource(4, lambda: False, lambda: 4, account='synthetic-a')
        self.assertEqual(self.discover(scope='local'), 'accepted')
        handle = menu.local_callbacks
        handle.callback('onAVStarted')()
        handle.callback('onPlayBackStopped')()
        fresh = self.reopen().widget_list(self.ref)
        menu._account = 'synthetic-b'
        self.assertIsNone(menu.take_focus(handle, self.ref, fresh))
        menu._account = 'synthetic-a'
        self.assertIsNone(menu.take_focus(handle, self.ref, fresh))

    def test_combined_episode_menu_times_only_readers_and_restores_new_progress_position(self):
        data, route, origin = self.episode_view()
        menu = self.source_menu
        data.calls.clear()

        def choose(*_):
            self.now += 5000
            return 1

        self.picker.side_effect = choose
        self.assertEqual(self.discover(origin), 'accepted')
        title = dict(kind='episode', show_trakt_id=22, season=1, episode=3)
        self.assertEqual(self.reads, [(name, title) for name in ('local', 'supplied', 'cloud')])
        labels = (('local', 'local', 0), ('supplied', 'direct', 1), ('cloud', 'cloud', 2))
        self.picker.assert_called_once_with(labels, (), False)
        self.assertEqual(menu.timing, DiscoveryTiming(3, 100, 100, 100))
        self.assertEqual(menu.media_recorded, (MEDIA,))
        self.assertEqual(menu.recorded, ())
        handle = menu.media_callbacks
        handle.callback('onAVStarted')()
        handle.callback('onPlayBackStopped')()
        self.assertEqual(data.calls, [])
        data.pauses.clear()
        data.library.clear()
        fresh = data.library.widget_episodes(*route)
        data.calls.clear()
        index = menu.take_focus(handle, route, fresh)
        self.assertIn(index, range(1, len(fresh['items'])))
        self.assertEqual(fresh['items'][index]['episode'], 3)
        self.assertIsNone(menu.take_focus(handle, route, fresh))
        self.assertEqual(data.calls, [])

    def test_last_view_check_cannot_revoke_a_source_and_still_offer_it(self):
        self.check_final_view('revoke')

    def test_last_view_check_cannot_open_the_picker_during_shutdown(self):
        self.check_final_view('shutdown')

    def test_last_view_check_cannot_begin_a_reader_during_shutdown(self):
        self.check_final_view('reader')

    def test_generation_switch_in_last_view_check_does_not_share_title(self):
        self.check_final_view('switch_reader')

    def test_generation_switch_in_last_view_check_hides_choices_and_timing(self):
        self.check_final_view('switch_picker')

    def check_final_view(self, change):
        guard = self.movie._guard
        checks = Mock(wraps=guard)
        self.movie._guard = checks
        counts = []
        rows = []

        def read(title):
            counts.append(checks.call_count)
            rows[:] = self.reader('local', 3, FILE)(title)
            return rows

        def pick(*args):
            counts.append(checks.call_count)
            return -1

        self.assertEqual(self.discover(local=read, picker=pick), 'cancelled')
        self.assertEqual(len(counts), 2)
        target = counts[0 if change in ('reader', 'switch_reader') else 1]
        checks.reset_mock()
        self.reads.clear()

        def interrupt():
            if checks.call_count == target:
                if change.startswith('switch'):
                    self.generation += 1
                elif change == 'revoke':
                    rows[0]['authorized'] = False
                else:
                    self.abort = True

            return guard()

        checks.side_effect = interrupt
        self.discover(local=read)
        if change.startswith('switch'):
            self.assertEqual(self.generation, 5)
        elif change == 'revoke':
            self.assertFalse(rows[0]['authorized'])
        else:
            self.assertTrue(self.abort)
        self.picker.assert_not_called()
        if change in ('reader', 'switch_reader'):
            self.assertEqual(self.reads, [])
        self.assertIsNone(self.source_menu.timing.first_selectable_ns)
        self.assert_no_recording()

    def test_withdrawal_during_final_generation_probe_hides_source_choices(self):
        # Locate the last probe without assuming a fixed number of guard calls.
        probe = Mock(return_value=4)
        self.source_menu = WidgetSource(4, lambda: self.abort, probe, clock=lambda: self.now)
        opened = []
        self.assertEqual(self.discover(picker=lambda *_: opened.append(probe.call_count) or -1),
                         'cancelled')

        def withdraw():
            if probe.call_count == opened[0]:
                self.preferences.save('synthetic-a', [])
            return 4

        self.now = 0
        probe.reset_mock()
        probe.side_effect = withdraw
        self.source_menu = WidgetSource(4, lambda: self.abort, probe, clock=lambda: self.now)
        self.assertEqual(self.discover(), 'cancelled')
        self.assertFalse(self.movie.valid())
        self.picker.assert_not_called()
        self.assertEqual(self.source_menu.timing, DiscoveryTiming(first_match_ns=3, total_ns=100))
        self.assert_no_recording()

    def test_withdrawn_view_on_last_reader_tick_never_counts_as_selectable(self):
        def clock():
            if self.now == 100:
                self.preferences.save('synthetic-a', [])
            return self.now

        self.source_menu = WidgetSource(4, lambda: self.abort, lambda: self.generation, clock=clock)
        self.assertEqual(self.discover(), 'cancelled')
        self.assertFalse(self.movie.valid())
        self.picker.assert_not_called()
        self.assertEqual(self.source_menu.timing, DiscoveryTiming(first_match_ns=3, total_ns=100))
        self.assert_no_recording()

    def test_picker_withdrawal_preserves_offer_and_failed_reader_wait(self):
        def timeout(_):
            self.now += 90
            raise TimeoutError

        def withdraw(*_):
            self.now += 5000
            self.preferences.save('synthetic-a', [])
            return 0

        self.picker.side_effect = withdraw
        self.assertEqual(self.discover(cloud=timeout), 'cancelled')
        self.picker.assert_called_once_with((('local', 'local', 0), ('supplied', 'direct', 1)), ('cloud',), False)
        self.assertEqual(self.source_menu.timing, DiscoveryTiming(3, 100, 100, 100))
        self.assert_no_recording()

    def test_missing_episode_never_selects_a_neighbour_or_reuses_old_results(self):
        data, route, origin = self.episode_view()
        menu = self.source_menu
        old = data.library.widget_episodes(*route)
        self.assertEqual(self.discover(origin, scope='local'), 'accepted')
        handle = menu.local_callbacks
        handle.callback('onAVStarted')()
        handle.callback('onPlayBackEnded')()
        data.progress[2]['completed'] = True
        data.library.clear()
        fresh = data.library.widget_episodes(*route)
        self.assertNotIn(3, [row['episode'] for row in fresh['items']])
        self.assertIsNone(menu.take_focus(handle, route, fresh))
        self.assertIsNone(menu.take_focus(handle, route, old))

    def test_withdrawing_list_inside_episode_picker_stops_recording(self):
        data, _, origin = self.episode_view()

        def withdraw(*_):
            data.library.select_lists([])
            return 0

        self.picker.side_effect = withdraw
        self.assertNotEqual(self.discover(origin, scope='supplied'), 'accepted')
        self.picker.assert_called_once()
        self.assertFalse(origin.valid())
        self.assert_no_recording()

    def test_token_replacement_in_local_reader_prevents_later_readers_and_dialog(self):
        def replace(title):
            self.store.install(TokenSet('synthetic-b', 'synthetic-refresh-b', 10000))
            return self.reader('local', 3, FILE)(title)

        self.assertNotEqual(self.discover(local=replace), 'accepted')
        self.assertEqual(self.reads, [('local', self.movie.identity)])
        self.picker.assert_not_called()
        self.assert_no_recording()

    def test_deselection_in_final_owner_probe_prevents_each_personal_read(self):
        probe = Mock(return_value=4)
        entered = []

        def read(_):
            entered.append(probe.call_count)
            return []

        def discover(origin):
            self.source_menu = WidgetSource(4, lambda: self.abort, probe, clock=lambda: self.now)
            return self.discover(origin, local=read, supplied=read, cloud=read)

        # Calibrate each boundary without prescribing the internal guard count.
        self.assertEqual(discover(self.movie), 'empty')
        checkpoints = entered.copy()
        self.assertEqual(len(checkpoints), 3)
        for index, group in enumerate(('local', 'supplied', 'cloud')):
            with self.subTest(group=group):
                self.preferences.save('synthetic-a', ['trakt-list:1'])
                movie = ListOrigin(self.ref, self.reopen().widget_list(self.ref), 0)
                self.calls.clear()
                entered.clear()
                probe.reset_mock()

                def withdraw():
                    if probe.call_count == checkpoints[index]:
                        self.preferences.save('synthetic-a', [])
                    return 4

                probe.side_effect = withdraw
                self.assertEqual(discover(movie), 'cancelled')
                self.assertEqual(entered, checkpoints[:index])
                self.assertFalse(movie.valid())
                self.assertEqual(self.calls, [])
                self.picker.assert_not_called()
                self.assert_no_recording()

    def test_next_policy_cannot_withdraw_successor_view_and_still_read_local_sources(self):
        data, _, origin = self.episode_view()
        menu = self.source_menu

        def withdraw():
            data.library.select_lists([])
            return True

        with menu._lock:
            status = menu._discover(origin, requested=True, scope='local', picker=self.picker,
                                    local=self.reader('local', 3, FILE), supplied=None, cloud=None,
                                    next_guard=withdraw)
        self.assertEqual(status, 'cancelled')
        self.assertFalse(origin.valid())
        self.assertEqual(self.reads, [])
        self.picker.assert_not_called()
        self.assert_no_recording()

    def test_same_generation_account_change_in_reader_stops_remaining_groups(self):
        menu = self.source_menu = WidgetSource(4, lambda: False, lambda: 4, account='synthetic-a')

        def switch(title):
            menu._account = 'synthetic-b'
            return self.reader('local', 3, FILE)(title)

        self.assertNotEqual(self.discover(local=switch), 'accepted')
        self.assertEqual(self.reads, [('local', self.movie.identity)])
        self.picker.assert_not_called()
        self.assert_no_recording()

    def test_generation_probe_cannot_replace_both_account_fields_before_first_read(self):
        def current():
            menu._account = menu._menu._resume_account = 'synthetic-b'
            return 4

        menu = self.source_menu = WidgetSource(4, lambda: False, current, account='synthetic-a')
        self.assertNotEqual(self.discover(), 'accepted')
        self.assertEqual(self.reads, [])
        self.picker.assert_not_called()
        self.assert_no_recording()

    def test_anonymous_picker_cannot_attach_a_profile_to_the_same_generation(self):
        def attach(*_):
            self.source_menu._menu._resume_account = 'synthetic-a'
            return 0

        self.picker.side_effect = attach
        self.assertNotEqual(self.discover(scope='supplied'), 'accepted')
        self.picker.assert_called_once()
        self.assert_no_recording()

    def test_late_source_revocation_blocks_combined_menu(self):
        grant = dict(identity=self.movie.identity, authorized=True, generation=4, fixture=FILE)

        def revoke(_):
            grant['authorized'] = False
            return []

        self.assertNotEqual(self.discover(local=lambda _: [grant], cloud=revoke), 'accepted')
        self.assertFalse(grant['authorized'])
        self.picker.assert_not_called()
        self.assert_no_recording()

    def test_scope_failure_and_unresolved_provider_never_fall_back(self):
        self.assertEqual(self.discover(scope='supplied', supplied=lambda _: []), 'empty')
        self.picker.assert_not_called()
        failed = Mock(side_effect=TimeoutError('private'))
        self.picker.return_value = -1
        self.assertEqual(self.discover(scope='supplied', supplied=failed), 'cancelled')
        failed.assert_called_once_with(self.movie.identity)
        self.picker.assert_called_once_with((), ('supplied',), False)
        self.assertEqual(self.reads, [])
        self.picker.return_value = 0
        self.assertEqual(self.discover(scope='cloud'), 'unavailable')
        self.assertEqual(self.reads, [('cloud', self.movie.identity)])
        self.assert_no_recording()

    def test_saved_view_guard_cannot_reenter_the_menu_or_replace_return_focus(self):
        view = self.library.widget_list(self.ref)
        nested = []
        original = view['guard']
        armed = False

        def probe():
            nonlocal armed
            original()
            if armed:
                armed = False
                nested.append(self.discover(scope='cloud'))

        view['guard'] = probe
        origin = ListOrigin(self.ref, view, 0)
        armed = True
        self.assertEqual(self.discover(origin, scope='supplied'), 'accepted')
        self.assertEqual(nested, ['busy'])
        self.assertEqual(self.source_menu.timing, DiscoveryTiming(7, 7, 7, 7))
        handle = self.source_menu.media_callbacks
        handle.callback('onAVStarted')()
        handle.callback('onPlayBackStopped')()
        armed = True
        self.assertEqual(self.source_menu.take_focus(handle, self.ref, view), 0)
        self.assertEqual(nested, ['busy', 'busy'])
        self.assertEqual(self.reads, [('supplied', self.movie.identity)])

    def test_other_profile_cannot_take_focus_after_a_valid_stop(self):
        menu = self.source_menu
        self.assertEqual(self.discover(scope='local'), 'accepted')
        handle = menu.local_callbacks
        handle.callback('onAVStarted')()
        handle.callback('onPlayBackStopped')()
        fresh = self.reopen().widget_list(self.ref)
        self.generation += 1
        self.assertIsNone(menu.take_focus(handle, self.ref, fresh))
        self.generation -= 1
        self.assertIsNone(menu.take_focus(handle, self.ref, fresh))

    def test_old_movie_handle_cannot_take_the_following_episode_focus(self):
        menu = self.source_menu
        self.assertEqual(self.discover(scope='supplied'), 'accepted')
        old = menu.media_callbacks
        old.callback('onAVStarted')()
        old.callback('onPlayBackStopped')()
        data, route, origin = self.episode_view()
        self.assertEqual(self.discover(origin, scope='local'), 'accepted')
        current = menu.local_callbacks
        current.callback('onAVStarted')()
        current.callback('onPlayBackStopped')()
        self.assertIsNone(menu.take_focus(old, self.ref, self.reopen().widget_list(self.ref)))
        self.assertEqual(menu.take_focus(current, route, data.library.widget_episodes(*route)), 0)

    def test_paged_selection_must_return_to_the_original_page_shape(self):
        page = self.reopen().widget_list_page(self.ref, 1)
        self.assertEqual(self.discover(ListOrigin(self.ref, page, 0), scope='supplied'), 'accepted')
        handle = self.source_menu.media_callbacks
        handle.callback('onAVStarted')()
        handle.callback('onPlayBackStopped')()
        self.assertIsNone(self.source_menu.take_focus(handle, self.ref, self.reopen().widget_list(self.ref)))
        self.assertIsNone(self.source_menu.take_focus(handle, self.ref, page))

    def test_deselection_in_last_profile_check_vetoes_local_and_supplied_recording(self):
        for scope in ('local', 'supplied'):
            with self.subTest(scope=scope):
                self.preferences.save('synthetic-a', ['trakt-list:1'])
                movie = ListOrigin(self.ref, self.reopen().widget_list(self.ref), 0)
                guard = movie._guard
                ready = []

                def refresh():
                    guard()
                    handle = menu.local_callbacks if scope == 'local' else menu.media_callbacks
                    if handle is not None:
                        ready.append(True)

                def withdraw():
                    if ready:
                        self.preferences.save('synthetic-a', [])
                    return 4

                movie._guard = refresh
                self.source_menu = menu = WidgetSource(4, lambda: False, withdraw)
                self.assertNotEqual(self.discover(movie, scope=scope), 'accepted')
                self.assertTrue(ready)
                self.assertFalse(movie.valid())
                self.assert_no_recording()

    def test_terminal_event_during_final_view_check_prevents_local_or_supplied_recording(self):
        guard = self.movie._guard
        for scope in ('local', 'supplied'):
            for deliver in (False, True):
                with self.subTest(scope=scope, deliver=deliver):
                    self.source_menu = menu = WidgetSource(4, lambda: False, lambda: 4)
                    events = []

                    def stop():
                        guard()
                        handle = menu.local_callbacks if scope == 'local' else menu.media_callbacks
                        if handle is not None and not events:
                            event = handle.callback('onPlayBackStopped')
                            events.append(event() if deliver else handle.terminal_captured)

                    self.movie._guard = stop
                    status = self.discover(scope=scope)
                    self.assertEqual(events, [EventResult.ACCEPTED if deliver else True])
                    self.assert_no_recording()
                    self.assertNotEqual(status, 'accepted')
        self.assertEqual(len(self.reads), 4)
        self.assertEqual(self.picker.call_count, 4)
        self.assertEqual(self.calls, [])

    def test_replaced_video_recorder_cannot_keep_confirmation_or_dispatch(self):
        guard = self.movie._guard
        for swap in ('selection', 'source'):
            self.check_replacement(guard, swap)

    def check_replacement(self, guard, swap):
        for scope, key in (('local', '_local'), ('supplied', '_media')):
            with self.subTest(scope=scope, swap=swap):
                self.source_menu = menu = WidgetSource(4, lambda: False, lambda: 4)
                original = getattr(menu, key)

                def replace():
                    guard()
                    handle = menu.local_callbacks if scope == 'local' else menu.media_callbacks
                    if handle is not None:
                        if swap == 'source':
                            setattr(menu, key, type(original)())
                        else:
                            handle._selection._player = type(original)()

                self.movie._guard = replace
                status = self.discover(scope=scope)
                self.picker.assert_called()
                self.assertEqual(original.items, [])
                self.assertIsNone(original.confirm)
                self.assert_no_recording()
                self.assertNotEqual(status, 'accepted')

    def test_invalid_supplied_timer_keeps_only_verified_personal_choices(self):
        menu = self.source_menu
        menu._menu._clock = Mock(side_effect=[0, 3, 3, 2, 10, 100])
        self.assertEqual(self.discover(), 'accepted')
        self.picker.assert_called_once_with((('local', 'local', 0), ('cloud', 'cloud', 1)), ('supplied',), False)
        self.assertEqual(menu.timing, DiscoveryTiming(first_match_ns=3))
        self.assertEqual(menu.recorded, (FILE,))
        self.assertEqual(menu.media_recorded, ())
        self.assertEqual(self.calls, [])

    def test_episode_absence_offers_one_external_result_without_dispatch_or_ticket(self):
        data, _, episode = self.episode_view()
        data.calls.clear()
        absent = Mock(return_value=[])
        menu = self.source_menu
        self.assertEqual(self.discover(episode, local=absent, supplied=absent, cloud=absent,
                                       search=self.reader('external', 700, MEDIA),
                                       reviewed=True, configured=True, enabled=True), 'unavailable')
        self.assertEqual(absent.call_count, 3)
        self.assertEqual(self.reads, [('external', episode.identity)])
        self.picker.assert_called_once_with((('external', 'direct', 0),), (), False)
        self.assertEqual(menu.timing, DiscoveryTiming(first_selectable_ns=700, total_ns=700, automatic_calls=1))
        self.assertEqual(menu.waits_ns, dict(local=0, supplied=0, cloud=0, external=700))
        self.assertEqual((menu.recorded, menu.media_recorded, menu.cloud_recorded, menu.host_recorded), ((),) * 4)
        self.assertIsNone(menu.host_ticket)
        self.assertEqual(data.calls, [])

    def test_manual_alternatives_preserve_original_personal_choice_and_saved_focus(self):
        menu = self.source_menu
        self.picker.side_effect = ['search', 0]
        self.assertEqual(self.discover(search=self.reader('external', 700, 'cloud:extra'),
                                       reviewed=True, configured=True, enabled=True), 'accepted')
        self.assertEqual(self.reads, [(group, self.movie.identity) for group in
                                      ('local', 'supplied', 'cloud', 'external')])
        labels = (('local', 'local', 0), ('supplied', 'direct', 1), ('cloud', 'cloud', 2))
        self.assertEqual([call.args for call in self.picker.call_args_list],
                         [(labels, (), True), (labels + (('external', 'cloud', 3),), (), False)])
        self.assertEqual(menu.timing, DiscoveryTiming(3, 100, 100, 800, manual_calls=1))
        self.assertEqual(menu.recorded, (FILE,))
        handle = menu.local_callbacks
        handle.callback('onAVStarted')()
        handle.callback('onPlayBackStopped')()
        self.items.reverse()
        self.assertEqual(menu.take_focus(handle, self.ref, self.reopen().widget_list(self.ref)), 1)

    def test_search_requires_each_gate_and_never_broadens_a_scope(self):
        absent, search = Mock(return_value=[]), Mock(return_value=[])
        gates = dict(reviewed=True, configured=True, enabled=True)
        for option in (*gates, 'scope'):
            with self.subTest(option=option):
                options = dict(gates, **{option: 'local' if option == 'scope' else 1})
                self.assertEqual(self.discover(local=absent, supplied=absent, cloud=absent,
                                               search=search, **options), 'empty')
                search.assert_not_called()
                self.picker.assert_not_called()
                self.assert_no_recording()

    def test_withdrawal_during_manual_request_stops_before_sharing_the_title(self):
        def request(*_):
            self.preferences.save('synthetic-a', [])
            return 'search'

        search = Mock(return_value=[])
        self.picker.side_effect = request
        self.assertEqual(self.discover(search=search, reviewed=True, configured=True, enabled=True), 'cancelled')
        self.picker.assert_called_once()
        search.assert_not_called()
        self.assertNotIn('external', self.source_menu.waits_ns)
        self.assert_no_recording()

    def test_lost_saved_view_during_automatic_read_keeps_cost_but_hides_results(self):
        def search(title):
            self.preferences.save('synthetic-a', [])
            return self.reader('external', 700, MEDIA)(title)

        absent = Mock(return_value=[])
        self.assertEqual(self.discover(local=absent, supplied=absent, cloud=absent, search=search,
                                       reviewed=True, configured=True, enabled=True), 'cancelled')
        self.picker.assert_not_called()
        self.assertEqual(self.source_menu.timing, DiscoveryTiming(total_ns=700, automatic_calls=1))
        self.assertEqual(self.source_menu.media_recorded, ())

    def test_withdrawn_alternative_invalidates_the_combined_menu_before_local_dispatch(self):
        extra = [dict(identity=self.movie.identity, authorized=True, fixture=MEDIA, generation=4)]

        def pick(labels, unavailable, can_search):
            if can_search:
                return 'search'
            extra[0]['authorized'] = False
            return 0

        search = Mock(return_value=extra)
        self.assertEqual(self.discover(supplied=lambda _: [], picker=pick, search=search,
                                       reviewed=True, configured=True, enabled=True), 'cancelled')
        search.assert_called_once_with(self.movie.identity)
        self.assertFalse(extra[0]['authorized'])
        self.assertEqual(self.source_menu.recorded, ())

    def test_manual_search_failure_preserves_personal_selection_without_retry(self):
        search = Mock(side_effect=TimeoutError)
        self.picker.side_effect = ['search', 1]
        self.assertEqual(self.discover(search=search, reviewed=True, configured=True, enabled=True), 'accepted')
        search.assert_called_once_with(self.movie.identity)
        self.picker.assert_called_with((('local', 'local', 0), ('supplied', 'direct', 1),
                                        ('cloud', 'cloud', 2)), ('external',), False)
        self.assertEqual(self.source_menu.media_recorded, (MEDIA,))
        self.assertEqual(self.source_menu.recorded, ())

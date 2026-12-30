"""One explicit Video source, one tagged local dispatch and a guarded route refresh."""
from unittest import TestCase
from unittest.mock import Mock

import test_trakt_episode_filter as episodes
from widget_fixtures import WidgetDirectoryFixture
from tools.episode_origin import EpisodeOrigin
from tools.list_origin import ListOrigin, ShowOrigin
from tools.native_playback import EventResult
from tools.source_handoff import LocalFixture
from tools.widget_local import WidgetLocal


FILE = '/homefx-rehearsal/selection.mkv'


class TaggedWidgetTests(WidgetDirectoryFixture, TestCase):
    def setUp(self):
        super().setUp()
        self.ref = self.library.widget_sources()['items'][0]['ref']
        self.view = self.library.widget_list(self.ref)
        self.movie = ListOrigin(self.ref, self.view, 0)
        self.calls.clear()
        self.owner = 4
        self.record = Mock(return_value=None)
        self.file = Mock(return_value=FILE)
        self.position = Mock(return_value=12)
        self.duration = Mock(return_value=1800)
        self.local = Mock(side_effect=lambda title: [dict(identity=title, generation=4,
                                                          authorized=True, fixture=FILE)])
        self.picker = Mock(return_value=0)
        fixture = LocalFixture(self.record, self.file, self.position, self.duration)
        self.widget = WidgetLocal(4, lambda: self.abort, lambda: self.owner, local_fixture=fixture)
        self.refresh = Mock(side_effect=lambda ref: self.reopen().widget_list(ref))

    def choose(self, origin=None, requested=True):
        return self.widget.discover(self.movie if origin is None else origin, requested=requested,
                                    local=self.local, picker=self.picker)

    def start(self, origin=None):
        self.assertEqual(self.choose(origin), 'accepted')
        item, tag = self.record.call_args.args
        self.assertEqual(item, FILE)
        tags = (tag,)
        self.assertEqual(self.widget.capture('onAVStarted', origins=tags, at_ns=0)(), EventResult.ACCEPTED)
        return tags

    def stop(self, tags):
        self.assertEqual(self.widget.capture('onPlayBackStopped', origins=tags)(), EventResult.ACCEPTED)

    def test_movie_timer_pair_then_one_refresh_after_delivered_stop(self):
        tags = self.start()
        self.local.assert_called_once_with(dict(kind='movie', trakt_id=10))
        self.picker.assert_called_once_with((('local', 'local', 0),), (), False)
        self.assertEqual(self.widget.sample(origins=tags, at_ns=12_000_000_000), EventResult.ACCEPTED)
        self.position.assert_called_once_with()
        self.duration.assert_called_once_with()
        stop = self.widget.capture('onPlayBackStopped', origins=tags)
        self.assertIsNone(self.widget.take_focus(self.refresh, origins=tags))
        self.assertEqual(self.choose(), 'busy')
        self.assertEqual(self.local.call_count, 1)
        self.assertEqual(stop(), EventResult.ACCEPTED)
        for wrong in ((), (object(),), tags * 2):
            self.assertIsNone(self.widget.take_focus(self.refresh, origins=wrong))
        self.refresh.assert_not_called()
        self.assertEqual(self.calls, [])
        self.items.reverse()
        self.assertEqual(self.widget.take_focus(self.refresh, origins=tags), 1)
        self.assertIsNone(self.widget.take_focus(self.refresh, origins=tags))
        self.refresh.assert_called_once_with(self.ref)
        self.record.assert_called_once()

    def test_changed_file_retires_return_even_when_original_name_reappears(self):
        tags = self.start()
        self.file.return_value = '/homefx-rehearsal/other.mkv'
        self.assertEqual(self.widget.sample(origins=tags), EventResult.STALE)
        self.position.assert_not_called()
        self.file.return_value = FILE
        self.stop(tags)
        self.assertIsNone(self.widget.take_focus(self.refresh, origins=tags))
        self.refresh.assert_not_called()

    def test_stop_captured_during_position_read_discards_pair_and_defers_return(self):
        tags = self.start()
        queued = []

        def interrupt():
            queued.append(self.widget.capture('onPlayBackStopped', origins=tags))
            return 12

        self.position.side_effect = interrupt
        self.assertEqual(self.widget.sample(origins=tags), EventResult.STALE)
        self.duration.assert_not_called()
        self.assertIsNone(self.widget.take_focus(self.refresh, origins=tags))
        self.refresh.assert_not_called()
        self.assertEqual(queued[0](), EventResult.ACCEPTED)
        self.assertEqual(self.widget.take_focus(self.refresh, origins=tags), 0)
        self.refresh.assert_called_once_with(self.ref)

    def test_same_file_replay_rejects_first_tag_even_after_second_stop(self):
        first = self.start()
        self.stop(first)
        second = self.start()
        self.assertNotEqual(first, second)
        self.assertEqual(self.widget.capture('onPlayBackEnded', origins=first)(), EventResult.TERMINAL)
        self.assertEqual(self.widget.sample(origins=first), EventResult.STALE)
        self.position.assert_not_called()
        self.stop(second)
        self.assertIsNone(self.widget.take_focus(self.refresh, origins=first))
        self.refresh.assert_not_called()
        self.assertEqual(self.widget.take_focus(self.refresh, origins=second), 0)

    def test_only_explicit_valid_selection_reaches_reader(self):
        self.assertEqual(self.choose(requested=1), 'ignored')
        self.assertEqual(self.choose(ShowOrigin(self.ref, self.view, 1)), 'invalid')
        self.preferences.clear_all()
        self.assertEqual(self.choose(), 'cancelled')
        self.local.assert_not_called()
        self.picker.assert_not_called()
        self.record.assert_not_called()

    def test_grant_or_view_withdrawal_in_picker_blocks_dispatch(self):
        row = dict(identity=self.movie.identity, generation=4, authorized=True, fixture=FILE)
        self.local.side_effect = lambda _: [row]

        def revoke(*_):
            row['authorized'] = False
            return 0

        def remove(*_):
            self.preferences.clear_all()
            return 0

        self.picker.side_effect = revoke
        self.assertEqual(self.choose(), 'cancelled')
        row['authorized'] = True
        self.picker.side_effect = remove
        self.assertEqual(self.choose(), 'cancelled')
        self.assertEqual(self.picker.call_count, 2)
        self.record.assert_not_called()

    def test_back_supersedes_pending_return(self):
        tags = self.start()
        self.stop(tags)
        self.picker.return_value = -1
        self.assertEqual(self.choose(), 'cancelled')
        self.assertIsNone(self.widget.take_focus(self.refresh, origins=tags))
        self.refresh.assert_not_called()
        self.record.assert_called_once()

    def test_account_change_spends_return_before_read(self):
        tags = self.start()
        self.stop(tags)
        self.owner += 1
        self.assertIsNone(self.widget.take_focus(self.refresh, origins=tags))
        self.owner -= 1
        self.assertIsNone(self.widget.take_focus(self.refresh, origins=tags))
        self.refresh.assert_not_called()

    def test_deselected_list_suppresses_read(self):
        tags = self.start()
        self.stop(tags)
        self.preferences.clear_all()
        self.assertIsNone(self.widget.take_focus(self.refresh, origins=tags))
        self.refresh.assert_not_called()
        self.assertEqual(self.calls, [])

    def test_refresh_holds_reservation_and_rechecks_owner_after_read(self):
        tags = self.start()
        self.stop(tags)
        nested = []

        def read(ref):
            nested.append((self.choose(), self.widget.take_focus(self.refresh, origins=tags)))
            result = self.reopen().widget_list(ref)
            self.owner += 1
            return result

        self.assertIsNone(self.widget.take_focus(read, origins=tags))
        self.assertEqual(nested, [('busy', None)])
        self.owner -= 1
        self.assertIsNone(self.widget.take_focus(self.refresh, origins=tags))
        self.refresh.assert_not_called()
        self.record.assert_called_once()

    def test_failure_on_reopen_cannot_retry_or_reuse_old_index(self):
        tags = self.start()
        self.stop(tags)
        failed = Mock(side_effect=TimeoutError('synthetic private details'))
        self.assertIsNone(self.widget.take_focus(failed, origins=tags))
        failed.assert_called_once_with(self.ref)
        self.assertIsNone(self.widget.take_focus(self.refresh, origins=tags))
        self.refresh.assert_not_called()

    def test_original_directory_page_is_the_only_read_even_if_movie_leaves_page(self):
        origin = ListOrigin(self.ref, self.library.widget_list_page(self.ref, 1), 0)
        tags = self.start(origin)
        self.stop(tags)
        self.items.pop(0)
        page = Mock(wraps=self.reopen().widget_list_page)
        self.assertIsNone(self.widget.take_focus(page, origins=tags))
        page.assert_called_once_with(self.ref, 1)
        self.assertIsNone(self.widget.take_focus(self.refresh, origins=tags))
        self.refresh.assert_not_called()

    def test_issued_record_can_start_synchronously_and_lose_acknowledgement(self):
        events = []

        def record(_, tag):
            events.append(self.widget.capture('onAVStarted', origins=(tag,), at_ns=0)())
            raise TimeoutError

        self.record.side_effect = record
        self.assertEqual(self.choose(), 'start_uncertain')
        self.assertEqual(events, [EventResult.ACCEPTED])
        self.assertEqual(self.choose(), 'busy')
        tags = (self.record.call_args.args[1],)
        self.stop(tags)
        self.assertEqual(self.widget.take_focus(self.refresh, origins=tags), 0)
        self.record.assert_called_once()

    def test_completed_episode_leaves_filtered_view_without_focusing_neighbour(self):
        self.check_episode(completed=True)

    def test_unchanged_episode_id_follows_progress_reorder(self):
        self.check_episode(completed=False)

    def check_episode(self, *, completed):
        data = episodes.EpisodeFilterTests()
        self.addCleanup(data.doCleanups)
        data.setUp()
        route = data.ref, data.item, 1, 'aired_unwatched'
        view = data.library.widget_episodes(*route)
        tags = self.start(EpisodeOrigin(route, view, 0))
        self.local.assert_called_once_with(dict(kind='episode', show_trakt_id=22, season=1, episode=3))
        self.stop(tags)
        data.pauses.clear()
        data.progress[2]['completed'] = completed
        data.library.clear()
        fresh = []

        def read(*args):
            result = data.library.widget_episodes(*args)
            fresh.extend(item['episode'] for item in result['items'])
            return result

        refresh = Mock(side_effect=read)
        index = self.widget.take_focus(refresh, origins=tags)
        refresh.assert_called_once_with(*route)
        if completed:
            self.assertNotIn(3, fresh)
            self.assertIsNone(index)
        else:
            self.assertGreater(index, 0)
            self.assertEqual(fresh[index], 3)

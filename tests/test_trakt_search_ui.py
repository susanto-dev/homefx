"""Explicit search interactions use fabricated metadata and no network or profiles."""
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'addons/plugin.video.homefx'))
from resources.lib.trakt_auth import AuthError
from resources.lib.trakt_client import ApiError
from resources.lib.trakt_search_ui import TraktSearchUI
from resources.lib.trakt_widget_ui import _text


class SearchUITests(unittest.TestCase):
    def setUp(self):
        self.events, self.requests, self.factories = [], [], []
        self.query, self.answers = '  Synthetic: title?  ', [-1]
        self.rows = [self.row(i) for i in range(1, 42)]
        self.abort, self.stop, self.changed = False, False, False
        self.on_input = self.on_select = self.on_detail = self.on_close = lambda: None
        self.on_read = self.on_factory = lambda: None
        self.ui = TraktSearchUI(self, lambda: self, self)
        self.guard_calls = 0
        self.focus = []

    @staticmethod
    def row(ident, kind='movie'):
        return {'kind': kind, 'trakt_id': ident, 'title': '[B]Synthetic ' + str(ident) + '[/B]',
                'year': 2000 + ident, 'watched': None, 'release_status': 'unknown', 'playable': False}

    def factory(self, *, cancelled):
        self.factories.append(cancelled)
        self.on_factory()
        return SimpleNamespace(library=self)

    def search_titles(self, query, kind):
        self.requests.append((query, kind))
        self.on_read()
        return self.rows

    def capture_view_guard(self):
        def guard():
            self.guard_calls += 1
            if self.changed:
                raise AuthError('session_changed')
        guard()
        return guard

    def input(self, heading):
        self.events.append(('input', heading))
        self.on_input()
        return self.query

    def select(self, heading, labels, *, preselect):
        self.focus.append(preselect)
        self.events.append(('select', heading, list(labels)))
        self.on_select()
        return self.answers.pop(0)

    def textviewer(self, heading, message):
        self.events.append(('detail', heading, message))
        self.on_detail()

    def abortRequested(self):
        return self.abort

    def iscanceled(self):
        return self.stop

    def create(self, title, message):
        self.events.append(('create', title, message))

    def update(self, percent):
        self.events.append(('progress', percent))

    def close(self):
        self.events.append(('close',))
        self.on_close()

    def run_search(self, kind='movie'):
        return self.ui.search(self.factory, kind)

    def test_input_is_validated_before_factory_and_cancel_has_no_storage_or_request(self):
        for query, state in [('', 'cancelled'), ('  ', 'cancelled'), (None, 'failed'),
                             (False, 'failed'), ('x' * 129, 'failed'), ('bad\x00query', 'failed')]:
            with self.subTest(query_type=type(query).__name__, state=state):
                self.query = query
                self.assertEqual(self.run_search().state, state)
        self.assertEqual(self.factories, [])
        self.assertEqual(self.requests, [])
        self.assertTrue(all(e[0] == 'input' for e in self.events))
        self.events.clear()
        for kind in ('episode', '', None, True):
            self.assertEqual(self.run_search(kind).state, 'failed')
        self.assertEqual(self.events, [])

    def test_shutdown_during_progress_construction_closes_without_open_or_poll(self):
        self.iscanceled = lambda: self.events.append(('poll',))
        for signal, expected in [(True, 'cancelled'), (0, 'failed')]:
            with self.subTest(signal=signal):
                self.events.clear()
                self.abortRequested = lambda: False

                def progress():
                    checks = iter([signal])
                    self.abortRequested = lambda: next(checks, False)
                    return self

                ui = TraktSearchUI(self, progress, self)
                self.assertEqual(ui.search(self.factory, 'movie').state, expected)
                self.assertEqual([event[0] for event in self.events], ['input', 'close'])
                self.assertEqual((self.factories, self.requests), ([], []))

    def test_cancel_during_progress_creation_skips_update_and_factory(self):
        self.create = lambda *args: setattr(self, 'stop', True)
        self.assertEqual(self.run_search().state, 'cancelled')
        self.assertEqual([event[0] for event in self.events], ['input', 'close'])
        self.assertEqual((self.factories, self.requests), ([], []))

    def test_paged_results_details_and_back_use_one_read_without_query_exposure(self):
        # 20 results + next; middle page has previous then next; final one + previous.
        self.answers = [20, 21, 0, 1, 20, 4, -1]
        result = self.run_search()
        self.assertEqual(result.state, 'ready')
        self.assertEqual(result.rows, ())
        self.assertEqual(self.requests, [('Synthetic: title?', 'movie')])
        self.assertEqual(len(self.factories), 1)
        pages = [e for e in self.events if e[0] == 'select']
        self.assertEqual([len(e[2]) for e in pages], [21, 22, 2, 2, 22, 21, 21])
        self.assertEqual(pages[1][2][-2:], ['Previous page', 'Next page'])
        details = [e for e in self.events if e[0] == 'detail']
        self.assertIn('Synthetic 41', details[0][2])
        self.assertIn('Synthetic 5', details[1][2])
        self.assertEqual(self.focus, [0, 0, 0, 0, 0, 0, 4])
        self.assertTrue(all('Watched status: unknown' in e[2] and 'No playable availability' in e[2]
                            and '[B]' not in e[2] for e in details))
        self.assertLess(self.events.index(('close',)), self.events.index(pages[0]))
        self.assertNotIn('Synthetic: title?', repr(self.events) + repr(result) + repr(self.ui))
        self.assertGreater(self.guard_calls, len(pages) * 2)

    def test_later_page_and_details_use_the_validated_title_snapshot(self):
        self.answers = [20, 0, -1]
        self.on_select = lambda: self.rows[20].update(title='Replacement', year=2025)
        self.assertEqual(self.run_search().state, 'ready')
        detail = next(e[2] for e in self.events if e[0] == 'detail')
        self.assertIn('(B)Synthetic 21(/B) (2021)', detail)
        self.assertNotIn('Replacement', repr(self.events))

    def test_repeating_search_after_back_reloads_rows_and_resets_focus(self):
        self.rows = self.rows[:40]
        self.answers = [20, 19, -1]
        self.assertEqual(self.run_search().state, 'ready')
        pages = [e[2] for e in self.events if e[0] == 'select']
        self.assertEqual(pages[1][20:], ['Previous page'])
        self.assertEqual(self.focus, [0, 0, 19])
        self.assertIn('Synthetic 40', next(e[2] for e in self.events if e[0] == 'detail'))

        self.events.clear()
        self.rows, self.answers = [dict(self.row(99), title='Fresh result')], [0, -1]
        result = self.run_search()
        self.assertEqual(result.state, 'ready')
        self.assertEqual(result.rows, ())
        self.assertEqual(self.requests, [('Synthetic: title?', 'movie')] * 2)
        self.assertEqual(self.focus[3:], [0, 0])
        pages = [e[2] for e in self.events if e[0] == 'select']
        self.assertEqual(pages, [['Fresh result (2099)']] * 2)

    def test_abort_during_loaded_dialog_stops_navigation_and_discards_rows(self):
        for stage, expected in [('on_select', ['select']), ('on_detail', ['select', 'detail'])]:
            with self.subTest(stage=stage):
                self.setUp()
                self.answers = [0, -1]
                setattr(self, stage, lambda: setattr(self, 'abort', True))
                result = self.run_search()
                self.assertEqual(result.state, 'cancelled')
                self.assertEqual(result.rows, ())
                self.assertEqual([e[0] for e in self.events if e[0] in {'select', 'detail'}], expected)
                self.assertEqual(self.events.count(('close',)), 1)
                self.assertNotIn(self.query.strip(), result.message + repr(self.events))

    def test_jump_back_and_details_keep_page_focus_and_one_private_read(self):
        self.rows = [self.row(i, 'show') for i in range(1, 64)]
        self.answers = [20, 22, -1, 22, 3, 2, 4, 0, -1]
        result = self.run_search('show')
        self.assertEqual(result.state, 'ready')
        self.assertEqual(self.requests, [(self.query.strip(), 'show')])
        dialogs = [e[2] for e in self.events if e[0] == 'select']
        self.assertEqual(dialogs[1][-3:], ['Previous page', 'Next page', 'Go to page…'])
        self.assertEqual(dialogs[2], ['Page 1 — 1–20', 'Page 2 — 21–40',
                                      'Page 3 — 41–60', 'Page 4 — 61–63'])
        self.assertEqual(dialogs[3], dialogs[1])
        self.assertEqual(dialogs[5][3:], ['Previous page', 'Go to page…'])
        self.assertIn('Synthetic 63', next(e[2] for e in self.events if e[0] == 'detail'))
        self.assertEqual(dialogs[-1], dialogs[0])
        self.assertEqual(self.focus, [0, 0, 1, 22, 1, 0, 2, 3, 0])
        self.assertNotIn(self.query.strip(), repr(self.events) + repr(result))

    def test_page_picker_threshold_and_full_last_range(self):
        self.rows = [self.row(i) for i in range(1, 61)]
        self.assertEqual(self.run_search().state, 'ready')
        self.assertEqual(self.events[-1][2][20:], ['Next page'])
        self.rows.append(self.row(61))
        self.answers = [21, 3, -1]
        self.assertEqual(self.run_search().state, 'ready')
        self.assertEqual(self.events[-1][2][1:], ['Previous page', 'Go to page…'])
        self.rows = [self.row(i) for i in range(1, 2001)]
        self.answers = [21, 99, 19, -1]
        self.assertEqual(self.run_search().state, 'ready')
        self.assertEqual(self.events[-4][2][-1], 'Page 100 — 1981–2000')
        self.assertIn('Synthetic 2000', self.events[-2][2])

    def test_page_picker_interruptions_and_invalid_indices_stop_display(self):
        for flag, answer, state in [('abort', 2, 'cancelled'), ('changed', -1, 'changed'),
                                    ('changed', 3, 'changed'), (None, True, 'failed'),
                                    (None, None, 'failed'), (None, 4, 'failed'), (None, -2, 'failed')]:
            with self.subTest(flag=flag, answer=answer):
                self.setUp()
                self.rows = [self.row(i) for i in range(1, 62)]
                self.answers = [21, answer, -1]
                def interrupt():
                    if flag and len(self.focus) == 2:
                        setattr(self, flag, True)
                self.on_select = interrupt
                result = self.run_search()
                self.assertEqual(result.state, state)
                self.assertEqual(self.answers, [-1])
                self.assertFalse(any(e[0] == 'detail' for e in self.events))
                self.assertNotIn(self.query.strip(), result.message + repr(self.events))

    def test_show_search_and_empty_are_explicit_metadata_outcomes(self):
        self.rows = [dict(self.row(1, 'show'), year=None)]
        self.answers = [0, -1]
        self.assertEqual(self.run_search('show').state, 'ready')
        self.assertEqual(self.requests[0][1], 'show')
        detail = next(e[2] for e in self.events if e[0] == 'detail')
        self.assertIn('Type: Show', detail)
        self.rows, self.events = [], []
        self.assertEqual(self.run_search().state, 'empty')
        self.assertFalse(any(e[0] in {'select', 'detail'} for e in self.events))

    def test_changed_account_during_dialog_or_detail_stops_further_display(self):
        self.answers = [0, -1]
        self.on_select = lambda: setattr(self, 'changed', True)
        self.assertEqual(self.run_search().state, 'changed')
        self.assertFalse(any(e[0] == 'detail' for e in self.events))
        self.changed, self.events, self.answers = False, [], [0, -1]
        self.on_select = lambda: None
        self.on_detail = lambda: setattr(self, 'changed', True)
        self.assertEqual(self.run_search().state, 'changed')
        self.assertEqual(len([e for e in self.events if e[0] == 'select']), 1)

    def test_cancellation_at_input_factory_read_and_close_never_shows_results(self):
        for stage in ('on_input', 'on_factory', 'on_read', 'on_close'):
            with self.subTest(stage=stage):
                self.setUp()
                setattr(self, stage, lambda: setattr(self, 'abort', True))
                self.assertEqual(self.run_search().state, 'cancelled')
                self.assertFalse(any(e[0] in {'select', 'detail'} for e in self.events))
        self.setUp()
        def fail_cancelled():
            self.stop = True
            raise ValueError('private exception')
        self.on_factory = fail_cancelled
        self.assertEqual(self.run_search().state, 'cancelled')
        self.assertEqual(self.events[-1], ('close',))

    def test_cancelled_read_skips_all_label_preparation(self):
        def unexpected(*_):
            self.events.append(('labels',))
            return []
        self.ui._label_fields = unexpected
        self.on_read = lambda: setattr(self, 'stop', True)
        for kind in ('catalogue', 'movie'):
            self.stop = False
            self.assertEqual(self.run_search(kind).state, 'cancelled')
            self.assertEqual(self.events[-1], ('close',))
        self.assertNotIn(('labels',), self.events)
        self.assertEqual(self.events.count(('close',)), 2)

    def test_shutdown_during_empty_result_guard_suppresses_partial_message(self):
        self.rows, self.unsupported = [], 3
        def shutdown():
            self.abort = True
        self.capture_view_guard = lambda: shutdown
        result = self.run_search('catalogue')
        self.assertEqual((result.state, result.unsupported_count), ('cancelled', 0))
        self.assertEqual(self.events[-1], ('close',))

    def test_shutdown_during_page_guard_never_displays_loaded_titles(self):
        def guard():
            if prepared:
                self.abort = True

        prepared = []
        self.capture_view_guard = lambda: guard
        self.rows = [dict(row, list_count=1) for row in self.rows]
        filters = self.ui._filters
        self.ui._filters = lambda rows: prepared.append(len(rows)) or filters(rows)
        self.assertEqual(self.run_search('catalogue').state, 'cancelled')
        self.assertEqual(self.answers, [-1])
        self.assertEqual(self.events[-1], ('close',))

    def test_shutdown_while_building_jump_ranges_never_opens_a_second_dialog(self):
        self.rows = [self.row(i) for i in range(1, 62)]
        self.answers = [21, -1]
        self.ui._ranges = lambda size: setattr(self, 'abort', True) or []
        self.assertEqual(self.run_search().state, 'cancelled')
        self.assertEqual(self.answers, [-1])

    def test_shutdown_during_answer_guard_stops_back_details_and_more_pickers(self):
        for kind, answer in [('movie', -1), ('movie', 0), ('movie', 21), ('catalogue', 22)]:
            with self.subTest(kind=kind, answer=answer):
                self.setUp()
                self.rows = [dict(self.row(i), list_count=1) for i in range(1, 62)]
                self.answers = [answer, -1]

                def guard():
                    if self.focus:
                        self.abort = True

                self.capture_view_guard = lambda: guard
                self.assertEqual(self.run_search(kind).state, 'cancelled')
                self.assertEqual(self.answers, [-1])
                self.assertFalse(any(event[0] == 'detail' for event in self.events))

    def test_account_switch_in_post_guard_monitor_poll_blocks_page_two_details(self):
        for kind in ('movie', 'catalogue'):
            with self.subTest(kind=kind):
                self.setUp()
                self.rows = [dict(row, list_count=1) for row in self.rows]
                self.answers = [20, 0, -1]

                def on_select():
                    if len(self.focus) == 2:
                        checked = self.guard_calls

                        def poll():
                            if self.guard_calls > checked:
                                self.changed = True
                            return False
                        self.abortRequested = poll

                self.on_select = on_select
                self.assertEqual(self.run_search(kind).state, 'changed')
                self.assertFalse(any(event[0] == 'detail' for event in self.events))
                self.assertEqual(len(self.requests), 1)

    def test_shutdown_during_final_guard_prevents_folder_handoff(self):
        self.rows = [dict(self.row(1), list_count=1)]
        self.answers = [0, 1]
        links = []
        prepared = []

        def folder(index, *, seasons):
            prepared.append((index, seasons))
            return 'trakt_catalogue_lists', {}

        def guard():
            if prepared:
                self.abort = True

        self.search_catalogue = lambda _: dict(items=self.rows, guard=guard, folder=folder, unsupported_count=0)
        result = self.ui.search(self.factory, 'catalogue', open_folder=links.append)
        self.assertEqual(prepared, [(0, False)])
        self.assertEqual(result.state, 'cancelled')
        self.assertEqual(links, [])

    def test_display_text_preserves_unicode_and_neutralizes_kodi_markup(self):
        for title, expected in (('', ''), ('  ', '  '), ('[B]Café 東京 🎬[/B]', '(B)Café 東京 🎬(/B)'),
                                ('[a]\x00b\u200dc\u00a0d', '(a) b c\u00a0d')):
            self.assertEqual(_text(title), expected)
        with self.assertRaises(ValueError):
            _text('a' * 4097)

    def test_failures_are_fixed_and_close_progress_without_partial_results(self):
        for error, state in [(ApiError('transport'), 'offline'),
                             (AuthError('reauthenticate'), 'authorization_needed'),
                             (ApiError('rate_limit'), 'limited'),
                             (ValueError('private query'), 'failed')]:
            with self.subTest(state=state):
                self.setUp()
                def fail():
                    raise error
                self.on_read = fail
                result = self.run_search()
                self.assertEqual(result.state, state)
                self.assertNotIn('private query', repr(result) + result.message + repr(self.events))
                self.assertEqual(self.events[-1], ('close',))
                self.assertFalse(any(e[0] == 'select' for e in self.events))

    def test_invalid_rows_and_selection_are_rejected_before_details(self):
        invalid = [None, tuple(self.rows), [self.row(1)] * 2001, [self.row(1), self.row(1)],
                   [dict(self.row(1), kind='show')], [dict(self.row(1), title='')],
                   [dict(self.row(1), year=True)], [dict(self.row(1), playable=True)]]
        for rows in invalid:
            with self.subTest(rows_type=type(rows).__name__):
                self.rows, self.events = rows, []
                self.assertEqual(self.run_search().state, 'failed')
                self.assertFalse(any(e[0] == 'select' for e in self.events))
        self.rows = [self.row(1)]
        for answer in (True, None, '0', -2, 1, 100):
            with self.subTest(answer=answer):
                self.answers, self.events = [answer], []
                self.assertEqual(self.run_search().state, 'failed')
                self.assertFalse(any(e[0] == 'detail' for e in self.events))

    def test_changed_guard_after_progress_close_prevents_display(self):
        self.on_close = lambda: setattr(self, 'changed', True)
        self.assertEqual(self.run_search().state, 'changed')
        self.assertFalse(any(e[0] == 'select' for e in self.events))

    def search_catalogue(self, query):
        self.requests.append(('catalogue', query))
        self.on_read()
        return {'items': self.rows, 'guard': self.capture_view_guard(),
                'unsupported_count': getattr(self, 'unsupported', 0)}

    def test_local_search_distinguishes_kinds_and_uses_only_selected_list_read(self):
        self.rows = [dict(self.row(1), list_count=2, release_status='aired'),
                     dict(self.row(1, 'show'), list_count=1, year=None, release_status='upcoming')]
        self.answers = [1, 0, -1]
        result = self.run_search('catalogue')
        self.assertEqual(result.state, 'ready')
        self.assertEqual(result.rows, ())
        self.assertEqual(self.requests, [('catalogue', self.query.strip())])
        self.assertIn('Trakt', self.events[0][1])
        self.assertIn('query stays local', self.events[0][1])
        self.assertEqual(self.focus, [0, 1, 0])
        labels = next(e[2] for e in self.events if e[0] == 'select')
        self.assertEqual(labels, ['Movie — (B)Synthetic 1(/B) (2001) — Selected lists: 2',
                                  'Show — (B)Synthetic 1(/B) — Selected lists: 1', 'Filter results…'])
        details = [e[2] for e in self.events if e[0] == 'detail']
        self.assertIn(labels[1], details[0])
        self.assertIn(labels[0], details[1])
        self.assertNotIn(self.query.strip(), repr(self.events) + repr(result))

    def test_progress_close_cannot_retarget_a_filtered_title_or_its_folder(self):
        self.rows = [dict(self.row(1), list_count=1), dict(self.row(2, 'show'), list_count=2)]
        movie, show = 'a' * 64, 'b' * 64

        def folder(items):
            def resolve(index, *, seasons):
                self.assertFalse(seasons)
                return 'trakt_catalogue_lists', dict(feed='catalogue_all', ref='c' * 64, item=items[index])
            return resolve

        payload = dict(items=self.rows, guard=self.capture_view_guard(), unsupported_count=0,
                       folder=folder((movie, show)))
        self.search_catalogue = lambda _: payload

        def close():
            self.rows.reverse()
            payload['folder'] = folder((show, movie))

        self.on_close = close
        self.answers = [2, 1, 0, 1]  # Filter, Movies, first title, Show containing lists.
        opened = []
        result = self.ui.search(self.factory, 'catalogue',
                                open_folder=lambda route, **params: opened.append((route, params)))
        self.assertEqual(result.state, 'ready')
        filtered = [event for event in self.events if event[0] == 'select'][2]
        self.assertIn('Movies (1)', filtered[1])
        self.assertIn('Movie — (B)Synthetic 1', filtered[2][0])
        self.assertEqual(opened, [('trakt_catalogue_lists', dict(feed='catalogue_all', ref='c' * 64, item=movie))])

    def test_filter_switch_resets_paging_and_back_restores_filtered_focus(self):
        self.rows = [dict(self.row(i, 'show' if i % 2 else 'movie'), list_count=2 if i % 2 else 1)
                     for i in range(1, 126)]
        # Narrow to 63 shows, jump to the last page, inspect the last title,
        # cancel the filter picker there, then restore all 125 results.
        self.answers = [22, 2, 21, 3, 2, 5, -1, 5, 0, -1]
        self.assertEqual(self.run_search('catalogue').state, 'ready')
        self.assertEqual(self.requests, [('catalogue', self.query.strip())])
        self.assertIn('Synthetic 125', next(e[2] for e in self.events if e[0] == 'detail'))
        dialogs = [e for e in self.events if e[0] == 'select']
        self.assertEqual(dialogs[3][2][-1], 'Page 4 — 61–63')
        self.assertEqual(dialogs[4][2], dialogs[7][2])
        self.assertEqual(self.focus[7], 5)
        self.assertEqual(dialogs[-1], dialogs[0])
        self.assertNotIn(self.query.strip(), repr(self.events))

    def test_filter_and_action_reject_invalid_indices_or_cancellation(self):
        self.rows = [dict(self.row(1), list_count=1)]
        for answers in ([1, True], [1, 4], [0, 2], [0, -2], [0, '1']):
            self.answers = list(answers)
            links = []
            self.assertEqual(self.ui.search(self.factory, 'catalogue', open_folder=links.append).state, 'failed')
            self.assertEqual(links, [])
        self.answers, self.focus = [1, 0], []
        self.on_select = lambda: setattr(self, 'abort', len(self.focus) == 2)
        self.assertEqual(self.run_search('catalogue').state, 'cancelled')

    def test_local_jump_uses_guarded_snapshot_including_last_page(self):
        self.rows = [dict(self.row(i), list_count=5, year=None) for i in range(1, 10001)]
        self.answers = [21, 499, 19, -1]
        from unittest.mock import patch
        with patch('resources.lib.trakt_search_ui._text', wraps=_text) as display:
            self.assertEqual(self.run_search('catalogue').state, 'ready')
            # Only first and last page titles need formatting, including after Back.
            self.assertEqual({call.args[0] for call in display.call_args_list},
                             {row['title'] for row in self.rows[:20] + self.rows[-20:]})
        self.assertEqual(len(self.requests), 1)
        self.assertIn('Synthetic 10000', next(e[2] for e in self.events if e[0] == 'detail'))
        self.rows.append(dict(self.row(10001), list_count=1, year=None))
        self.events.clear()
        self.assertEqual(self.run_search('catalogue').state, 'failed')
        self.assertFalse(any(e[0] == 'select' for e in self.events))

    def test_jump_labels_are_built_only_when_opened_and_reset_for_a_new_filter(self):
        from unittest.mock import patch
        self.rows = [dict(self.row(i, kind), list_count=1) for i in range(1, 63) for kind in ('movie', 'show')]
        # Skip the initial 124-title jump menu. Open the movie jump twice,
        # then switch back to All and jump to page 7.
        self.answers = [22, 1, 21, -1, 21, -1, 22, 0, 21, 6, 3, -1]
        with patch.object(self.ui, '_ranges', wraps=self.ui._ranges) as ranges:
            self.assertEqual(self.run_search('catalogue').state, 'ready')
            self.assertEqual([call.args[0] for call in ranges.call_args_list], [62, 124])
        self.assertEqual(len(self.requests), 1)
        self.assertIn('Show — (B)Synthetic 62', next(e[2] for e in self.events if e[0] == 'detail'))

    def test_local_search_change_during_jump_prevents_next_display(self):
        self.rows = [dict(self.row(i), list_count=1) for i in range(1, 62)]
        self.answers = [21, 3, 0, -1]
        def switch():
            if len(self.focus) == 2:
                self.changed = True
        self.on_select = switch
        self.assertEqual(self.run_search('catalogue').state, 'changed')
        self.assertEqual(self.answers, [0, -1])
        self.assertFalse(any(e[0] == 'detail' for e in self.events))

    def test_local_cancel_and_invalid_queries_skip_runtime(self):
        for query, state in [('', 'cancelled'), ('  ', 'cancelled'), ('a' * 129, 'failed'),
                             ('bad\x00query', 'failed')]:
            self.query = query
            self.assertEqual(self.run_search('catalogue').state, state)
        self.assertEqual(self.factories, [])
        self.assertEqual(self.requests, [])

    def test_local_invalid_membership_and_off_page_duplicates_prevent_display(self):
        valid = [dict(row, list_count=1) for row in self.rows]
        for invalid in [{'list_count': False}, {'list_count': 0}, {'list_count': 6},
                        {'trakt_id': 1}, {'kind': 'episode'}, {'watched': True}]:
            with self.subTest(invalid=invalid):
                self.rows = valid + [dict(self.row(42), list_count=1) | invalid]
                self.assertEqual(self.run_search('catalogue').state, 'failed')
        self.assertFalse(any(e[0] == 'select' for e in self.events))

    def test_local_search_reports_unsupported_types_even_without_matches(self):
        self.rows = []
        self.assertEqual(self.run_search('catalogue').state, 'empty')
        self.unsupported = 2
        result = self.run_search('catalogue')
        self.assertEqual((result.state, result.unsupported_count), ('partial', 2))
        self.rows = [dict(self.row(1), list_count=1)]
        self.assertEqual(self.run_search('catalogue').state, 'ready')
        self.assertIn('unsupported entries skipped', self.events[-1][1])

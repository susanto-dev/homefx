"""Explicit invocation-only title search, with no query URLs or persistent history."""
from collections import namedtuple

from .trakt_auth import AuthError
from .trakt_client import ApiError, metadata_id, search_arguments
from .trakt_list_ui import ListResult, TraktListUI, _error_state
from .trakt_widget_ui import _text


_LabelFields = namedtuple('_LabelFields', 'kind title year count release status')
_PAGE_SIZE = 20
_JUMP_THRESHOLD = 3 * _PAGE_SIZE


class TraktSearchUI(TraktListUI):
    """Reuse cancellation/progress ownership; never retain input or result rows.

    The caller handles fixed result messages. Normal Back from loaded results is
    ready; cancelled input or interrupted loading is cancelled. No results leave
    this interaction through ListResult. Widgets must not invoke this adapter.
    """
    def __repr__(self):
        return 'TraktSearchUI(<private interaction>)'

    _single_list = False

    @staticmethod
    def _release(row):
        return None

    @classmethod
    def _label_fields(cls, rows, kind):
        # Validate even unseen pages. Keep only immutable display fields so
        # dialog callbacks cannot change a later page or its title details.
        local = kind == 'catalogue'
        kinds = {'movie', 'show'} if local else {kind}
        statuses = {'unknown', 'aired', 'upcoming'} if local else {'unknown'}
        if type(rows) is not list or len(rows) > (10000 if local else 2000):
            raise ValueError('invalid_search_result')
        # Per-kind keys reuse existing IDs without 10,000 (kind, ID) tuples.
        fields, seen = [], {name: {} for name in kinds}
        for row in rows:
            if type(row) is not dict or row.get('kind') not in kinds:
                raise ValueError('invalid_search_result')
            identifiers = seen[row['kind']]
            ident = metadata_id(row.get('trakt_id'))
            title = row.get('title')
            year = row['year'] if cls._single_list else row.get('year')
            if (ident in identifiers or type(title) is not str or not title.strip() or len(title) > 1024
                    or (year is not None and (type(year) is not int or not 1 <= year <= 9999))
                    or row.get('watched') is not None or row.get('release_status') not in statuses
                    or row.get('playable') is not False):
                raise ValueError('invalid_search_result')
            identifiers[ident] = None
            count = None
            if local and not cls._single_list:
                count = row.get('list_count')
                if type(count) is not int or not 1 <= count <= 5:
                    raise ValueError('invalid_search_result')
            fields.append(_LabelFields(row['kind'] if local else None, title, year, count,
                                       cls._release(row), row['release_status']))
        return fields

    @staticmethod
    def _label(fields):
        kind, title, year, count, _, _ = fields
        label = _text(title) + ('' if year is None else f' ({year})')
        if kind is not None:
            label = f"{kind.title()} — {label}"
        if count is not None:
            label += f" — Selected lists: {count}"
        return label

    @staticmethod
    def _ranges(size):
        if size <= _JUMP_THRESHOLD:
            return []
        return [f'Page {index} — {offset + 1}–{min(offset + _PAGE_SIZE, size)}'
                for index, offset in enumerate(range(0, size, _PAGE_SIZE), 1)]

    @staticmethod
    def _filters(rows):
        groups = {'All': range(len(rows)), 'Movies': [], 'Shows': [],
                  'Shared': [], 'Only in one list': []}
        for index, row in enumerate(rows):
            groups['Movies' if row.kind == 'movie' else 'Shows'].append(index)
            groups['Shared' if row.count > 1 else 'Only in one list'].append(index)
        return [(f'{label} ({len(indices)})', indices) for label, indices in groups.items() if indices]

    def _matching_filters(self, fields, query):
        # Preserve snapshot indices through every filter and chronological
        # sort. Folder and membership callbacks always use those indices.
        needle = query.casefold()
        matches = [i for i, field in enumerate(fields) if needle in field.title.casefold()]
        if not matches:
            return []
        if len(matches) == len(fields):
            return self._filters(fields)
        filters = self._filters([fields[i] for i in matches])
        return [(label, [matches[i] for i in indices]) for label, indices in filters]

    def search(self, factory, kind, *, open_folder=None):
        result = ListResult('failed')
        try:
            result = self._search(factory, kind, open_folder)
        except (AuthError, ApiError) as error:
            try:
                result = ListResult('cancelled' if self.cancelled() else _error_state(error))
            except Exception:
                result = ListResult('failed')
        except Exception:
            try:
                result = ListResult('cancelled' if self.cancelled() else 'failed')
            except Exception:
                result = ListResult('failed')
        finally:
            try:
                self._close()
            except Exception:
                result = ListResult('failed')
        return result

    def _search(self, factory, kind, open_folder):
        if type(kind) is not str or kind not in {'movie', 'show', 'catalogue'} or not callable(factory):
            raise ValueError('invalid_search_configuration')
        if self.cancelled():
            return ListResult('cancelled')
        local = kind == 'catalogue'
        prompt = ('Search selected lists (titles fetched from Trakt, query stays local)' if local
                  else f'Search {kind} titles (Trakt)')
        query = self._dialog.input(prompt)
        if self.cancelled():
            return ListResult('cancelled')
        if type(query) is str and not query.strip():
            return ListResult('cancelled')
        if type(query) is not str:
            raise ValueError('invalid_search_input')
        query = search_arguments(query)[0]
        if local:
            title, message = 'HomeFX — Local search', 'Loading selected lists from Trakt…'
        else:
            title, message = 'HomeFX — Trakt search', 'Loading title metadata…'
        if not self._start_progress(title, message):
            return ListResult('cancelled')
        runtime = factory(cancelled=self.cancelled)
        if self.cancelled():
            return ListResult('cancelled')
        unsupported = 0
        snapshot = local and callable(getattr(runtime.library, 'search_snapshot', None))
        if local:
            result = runtime.library.search_snapshot() if snapshot else runtime.library.search_catalogue(query)
            rows, guard = result['items'], result['guard']
            unsupported = result['unsupported_count']
            if type(unsupported) is not int or unsupported < 0:
                raise ValueError('invalid_search_result')
        else:
            rows = runtime.library.search_titles(query, kind)
            guard = runtime.library.capture_view_guard()
        # Skip validation of up to 10,000 titles when the read was cancelled.
        if self.cancelled():
            return ListResult('cancelled')
        # Closing progress can reenter the adapter. Bind labels, filter indices
        # and folder actions to the same snapshot before releasing its rows.
        fields = self._label_fields(rows, kind)
        filters = []
        if local and fields:
            filters = self._matching_filters(fields, query) if snapshot else self._filters(fields)
        if local:
            folder = result.get('folder')
            membership = result.get('membership')
            del result
        del rows
        cancelled = self.cancelled()
        self._close()

        def interrupted():
            return self.cancelled() or self._view_cancelled(guard)

        if cancelled or self.cancelled():
            return ListResult('cancelled')
        if not fields:
            if self._view_cancelled(guard):
                return ListResult('cancelled')
            return ListResult('partial' if unsupported else 'empty', unsupported_count=unsupported)
        heading = 'Selected list results' if local else 'Trakt title results'
        if unsupported:
            heading += ' (unsupported entries skipped)'
        selected = 0
        indices = filters[0][1] if filters else ([] if local else range(len(fields)))
        ranges = None
        page, focus = 0, 0
        while True:
            start = page * _PAGE_SIZE
            choices = [self._label(fields[i]) for i in indices[start:start + _PAGE_SIZE]]
            if interrupted():
                return ListResult('cancelled')
            count = len(choices)
            previous = len(choices) if page else None
            if previous is not None:
                choices.append('Previous page')
            following = len(choices) if start + count < len(indices) else None
            if following is not None:
                choices.append('Next page')
            jump = len(choices) if len(indices) > _JUMP_THRESHOLD else None
            if jump is not None:
                choices.append('Go to page…')
            filter_index = len(choices) if filters else None
            if filters:
                choices.append('Filter results…')
            change = len(choices) if snapshot else None
            if snapshot:
                choices.append('Change search')
            scope = ' — ' + filters[selected][0] if filters else ''
            caption = heading + scope + ' — page ' + str(page + 1) if indices else heading + ' — No matches'
            answer = self._dialog.select(caption, choices, preselect=focus)
            if interrupted():
                return ListResult('cancelled')
            if type(answer) is not int or not -1 <= answer < len(choices):
                raise ValueError('invalid_ui_result')
            if answer == -1:
                if not indices and unsupported:
                    return ListResult('partial', unsupported_count=unsupported)
                return ListResult('ready')
            if answer == change:
                replacement = self._dialog.input('Search loaded titles (query stays local)')
                if interrupted():
                    return ListResult('cancelled')
                if type(replacement) is not str:
                    raise ValueError('invalid_search_input')
                if not replacement.strip():
                    focus = answer
                    continue
                filters = self._matching_filters(fields, search_arguments(replacement)[0])
                indices = filters[0][1] if filters else []
                selected = page = focus = 0
                ranges = None
                continue
            if answer == previous:
                page, focus = page - 1, 0
                continue
            if answer == following:
                page, focus = page + 1, 0
                continue
            if answer == filter_index:
                choice = self._dialog.select('Filter selected list results',
                                             [label for label, _ in filters], preselect=selected)
                if interrupted():
                    return ListResult('cancelled')
                if type(choice) is not int or not -1 <= choice < len(filters):
                    raise ValueError('invalid_ui_result')
                if choice in (-1, selected):
                    focus = answer
                else:
                    selected, page, focus = choice, 0, 0
                    indices = filters[selected][1]
                    ranges = None
                continue
            if answer == jump:
                if ranges is None:
                    ranges = self._ranges(len(indices))
                    if interrupted():
                        return ListResult('cancelled')
                destination = self._dialog.select('Go to page', ranges, preselect=page)
                if interrupted():
                    return ListResult('cancelled')
                if type(destination) is not int or not -1 <= destination < len(ranges):
                    raise ValueError('invalid_ui_result')
                if destination == -1:
                    focus = jump
                else:
                    page, focus = destination, 0
                continue
            focus = answer
            index = indices[start + answer]
            detail = self._label(fields[index])
            if local and open_folder is not None:
                actions = ['Title details', 'Show containing lists']
                if fields[index].kind == 'show':
                    actions.append('Browse seasons (reads Trakt history)')
                action = self._dialog.select('Selected title', actions, preselect=0)
                if interrupted():
                    return ListResult('cancelled')
                if type(action) is not int or not -1 <= action < len(actions):
                    raise ValueError('invalid_ui_result')
                if action == -1:
                    continue
                if action:
                    route, params = folder(index, seasons=action == 2)
                    if interrupted():
                        return ListResult('cancelled')
                    open_folder(route, **params)
                    return ListResult('ready')
            if local:
                if membership is not None:
                    detail += '\nLists at search time'
                    for position, personal, name in membership(index):
                        owner = 'Personal' if personal else 'Liked'
                        detail += f'\n{position}. {owner} — ' + _text(name)
                    if interrupted():
                        return ListResult('cancelled')
                detail += '\nWatched history was not requested.'
            else:
                detail += '\nType: ' + ('Movie' if kind == 'movie' else 'Show')
                detail += '\nWatched status: unknown. Release date: unknown.'
            self._dialog.textviewer('HomeFX — Title metadata',
                                    detail + '\nMetadata only. No playable availability is established.')

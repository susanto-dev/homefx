"""Explicit invocation-only title search, with no query URLs or persistent history."""
from .trakt_auth import AuthError
from .trakt_client import ApiError, metadata_id, search_arguments
from .trakt_list_ui import ListResult, TraktListUI, _error_state
from .trakt_widget_ui import _text


_PAGE_SIZE = 20


class TraktSearchUI(TraktListUI):
    """Reuse cancellation/progress ownership; never retain input or result rows.

    The caller handles fixed result messages. Normal Back from loaded results is
    ready; cancelled input or interrupted loading is cancelled. No results leave
    this interaction through ListResult. Widgets must not invoke this adapter.
    """
    def __repr__(self):
        return 'TraktSearchUI(<private interaction>)'

    @staticmethod
    def _labels(rows, kind):
        local = kind == 'catalogue'
        kinds = {'movie', 'show'} if local else {kind}
        statuses = {'unknown', 'aired', 'upcoming'} if local else {'unknown'}
        if type(rows) is not list or len(rows) > (10000 if local else 2000):
            raise ValueError('invalid_search_result')
        labels, seen = [], set()
        for row in rows:
            if type(row) is not dict or row.get('kind') not in kinds:
                raise ValueError('invalid_search_result')
            ident = row['kind'], metadata_id(row.get('trakt_id'))
            title, year = row.get('title'), row.get('year')
            if (ident in seen or type(title) is not str or not title.strip() or len(title) > 1024
                    or (year is not None and (type(year) is not int or not 1 <= year <= 9999))
                    or row.get('watched') is not None or row.get('release_status') not in statuses
                    or row.get('playable') is not False):
                raise ValueError('invalid_search_result')
            seen.add(ident)
            label = _text(title) + ('' if year is None else ' (' + str(year) + ')')
            if local:
                count = row.get('list_count')
                if type(count) is not int or not 1 <= count <= 5:
                    raise ValueError('invalid_search_result')
                label = f"{row['kind'].title()} — {label} — Selected lists: {count}"
            labels.append(label)
        return labels

    def search(self, factory, kind):
        result = ListResult('failed')
        try:
            result = self._search(factory, kind)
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

    def _search(self, factory, kind):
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
        self._progress = self._factory()
        if local:
            self._progress.create('HomeFX — Local search', 'Loading selected lists from Trakt…')
        else:
            self._progress.create('HomeFX — Trakt search', 'Loading title metadata…')
        self._progress.update(0)
        if self.cancelled():
            return ListResult('cancelled')
        runtime = factory(cancelled=self.cancelled)
        if self.cancelled():
            return ListResult('cancelled')
        unsupported = 0
        if local:
            result = runtime.library.search_catalogue(query)
            rows, guard = result['items'], result['guard']
            unsupported = result['unsupported_count']
            if type(unsupported) is not int or unsupported < 0:
                raise ValueError('invalid_search_result')
        else:
            rows = runtime.library.search_titles(query, kind)
            guard = runtime.library.capture_view_guard()
        labels = self._labels(rows, kind)
        cancelled = self.cancelled()
        self._close()
        if cancelled or self.cancelled():
            return ListResult('cancelled')
        guard()
        if not rows:
            return ListResult('partial' if unsupported else 'empty', unsupported_count=unsupported)
        heading = 'Selected list results' if local else 'Trakt title results'
        if unsupported:
            heading += ' (unsupported entries skipped)'
        ranges = []
        if len(labels) > 3 * _PAGE_SIZE:
            for index, offset in enumerate(range(0, len(labels), _PAGE_SIZE), 1):
                end = min(offset + _PAGE_SIZE, len(labels))
                ranges.append(f'Page {index} — {offset + 1}–{end}')
        page, focus = 0, 0
        while True:
            if self.cancelled():
                return ListResult('cancelled')
            guard()
            start = page * _PAGE_SIZE
            choices = labels[start:start + _PAGE_SIZE]
            count = len(choices)
            previous = len(choices) if page else None
            if previous is not None:
                choices.append('Previous page')
            following = len(choices) if start + count < len(rows) else None
            if following is not None:
                choices.append('Next page')
            jump = len(choices) if ranges else None
            if ranges:
                choices.append('Go to page…')
            answer = self._dialog.select(heading + ' — page ' + str(page + 1), choices,
                                         preselect=focus)
            if self.cancelled():
                return ListResult('cancelled')
            guard()
            if type(answer) is not int or not -1 <= answer < len(choices):
                raise ValueError('invalid_ui_result')
            if answer == -1:
                return ListResult('ready')
            if answer == previous:
                page, focus = page - 1, 0
                continue
            if answer == following:
                page, focus = page + 1, 0
                continue
            if answer == jump:
                destination = self._dialog.select('Go to page', ranges, preselect=page)
                if self.cancelled():
                    return ListResult('cancelled')
                guard()
                if type(destination) is not int or not -1 <= destination < len(ranges):
                    raise ValueError('invalid_ui_result')
                if destination == -1:
                    focus = jump
                else:
                    page, focus = destination, 0
                continue
            focus = answer
            guard()
            detail = labels[start + answer]
            if local:
                detail += '\nWatched history was not requested.'
            else:
                detail += '\nType: ' + ('Movie' if kind == 'movie' else 'Show')
                detail += '\nWatched status: unknown. Release date: unknown.'
            self._dialog.textviewer('HomeFX — Title metadata',
                                    detail + '\nMetadata only. No playable availability is established.')
            if self.cancelled():
                return ListResult('cancelled')
            guard()

"""Share one offline Video recording session across the four-tab rehearsal."""

from tools.native_playback import EventResult
from tools.skin_completion import SkinCompletion
from tools.skin_playlists import _identifier
from tools.skin_saved_next import _SavedNext
from tools.skin_saved_pin import saved_preview_visible
from tools.skin_saved_startup import choose_saved
from tools.skin_saved_stop import save_stop
from tools.skin_remote import HomeRemote
from tools.skin_resume import observe_landing
from tools.skin_search_remote import SearchRemote
from tools.skin_source import SkinSource, _GroupPrompt, _LoadingPicker
from tools.skin_source_picker import _GROUPS, source_picker
from tools.skin_startup import choose_startup
from tools.skin_subtitles import SubtitleView, search_subtitles, select_subtitle, set_subtitle_visibility


class TabVideo:
    """One recorder per tab bar. Never infer a callback from a file or title."""

    def __init__(self, tabs, cancelled, *, tracks=None, track_fixtures=None):
        self._tabs = tabs
        self._source = SkinSource(tabs._editor.rows, cancelled, tracks=tracks, track_fixtures=track_fixtures)

    def __reduce__(self):
        raise TypeError('noncopyable_video')

    def request(self, panel, *, requested, prompt, local=None, supplied=None, cloud=None, scope=None,
                group_prompt=None, position=None, duration=None, compact=False, retry_failed=False,
                show_loading=None, ready_prompt=None, use_preview=False, finish_on_page=False, retry_on_page=False):
        """Read all groups by default. Supply a scope or ask for one before reading.

        group_prompt receives labels and returns a zero-based index or
        None/-1 for Back. Only the subsequent source choice can record.
        For combined checks, ready_prompt can offer a single choice when
        playable results arrive before the last configured reader. Return
        0 to open the source menu now, 1 to finish checking, or -1/None
        for Back. Reply 'finish' when menu.finish is offered to read
        the skipped groups and reopen the combined menu. This keeps
        earlier results and still requires a separate source choice.
        With compact=True, more than ten choices require a range first.
        With finish_on_page=True, the same one-time Finish action is
        available inside the early compact pages, even after a correction.
        With retry_failed=True, ('retry', index) checks one failed group
        again. With retry_on_page=True, offer that same action inside
        compact pages. The fresh picker still requires a separate choice.
        show_loading(message) runs before each configured group, outside
        reader timing. Signal Back through the existing cancellation probe.
        A running reader must finish before another update can be shown.
        Supply both synthetic timer readers for this local dispatch or neither.
        For scope='local', use_preview=True carries the open Search list into
        saved startup and stop without a separate progress display request.
        """
        if requested is not True:
            return 'ignored', None
        remote = self._tabs.active
        if self._tabs._busy:
            return 'busy', None
        if type(remote) not in (HomeRemote, SearchRemote) or not callable(prompt):
            return 'invalid', None
        if type(use_preview) is not bool or use_preview and (
                type(remote) is not SearchRemote or panel is None or remote.panel is not panel
                or type(scope) is not str or scope != 'local'
                or remote._details._kind == 'show' and remote._episode is None):
            return 'invalid', None
        if ready_prompt is not None and not callable(ready_prompt):
            return 'invalid', None
        if show_loading is not None and not callable(show_loading):
            return 'invalid', None
        if type(compact) is not bool or type(retry_failed) is not bool:
            return 'invalid', None
        if type(retry_on_page) is not bool or retry_on_page and (not compact or not retry_failed):
            return 'invalid', None
        if type(finish_on_page) is not bool or finish_on_page and (not compact or ready_prompt is None):
            return 'invalid', None
        if (position is not None or duration is not None) and not (callable(position) and callable(duration)):
            return 'invalid', None
        if group_prompt is not None:
            if scope is not None or not callable(group_prompt):
                return 'invalid', None
            scope = _GroupPrompt(group_prompt, lambda: self._tabs.active is remote and remote.panel is panel)

        chosen = None

        def current():
            return (self._tabs.active is remote and remote.panel is panel
                    and (chosen is None or chosen.current(self._tabs._editor)))

        def show(menu):
            if not current():
                return -1
            answer = prompt(menu)
            return answer if current() else -1

        readers = dict(local=local, supplied=supplied, cloud=cloud)

        skipped = set()

        def ready(remaining):
            if not any(callable(readers[name]) for name in remaining):
                return 1
            if not current():
                return None
            answer = ready_prompt(('Choose available sources', 'Keep checking'))
            if not current():
                return None
            if type(answer) is int and answer == 0:
                skipped.update(name for name in remaining if callable(readers[name]))
            return answer

        def loading(origin, retry):
            if not current():
                return False
            if callable(readers[origin]):
                action = 'Retrying' if retry else 'Checking'
                show_loading(f'{action} {_GROUPS[origin]}…')
            return current()

        self._tabs._busy = True
        try:
            if use_preview:
                home = self._tabs._editor
                episode = remote._episode
                binding = remote._next_preview(home)
                if binding is None:
                    return 'unavailable', None
                chosen, _ = binding
                if not saved_preview_visible(home, chosen) or not current() or remote._episode is not episode:
                    return 'unavailable', None
            groups = tuple(name for name, reader in readers.items() if retry_failed and callable(reader))
            picker = source_picker(self._source, show, compact=compact, retry_groups=groups,
                                   _skipped=skipped, finish_on_page=finish_on_page, retry_on_page=retry_on_page)
            if show_loading is not None or ready_prompt is not None:
                picker = _LoadingPicker(picker, loading if show_loading is not None else None,
                                        ready if ready_prompt is not None else None)
            status = remote.request_sources(panel, self._source, requested=True, scope=scope,
                                            picker=picker, **readers)
            if status != 'accepted':
                return status, None
            _, handle = remote._pending
            if chosen is not None:
                # Keep even a late invalidation tied to this exact stamp.
                # No alternate pin can be substituted after dispatch.
                remote._saved_pin = chosen
            if handle is self._source.local_callbacks and position is not None:
                self._source._bind_timer(handle, position, duration)
            return status, handle
        finally:
            self._tabs._busy = False

    def _current(self, handle):
        remote = self._tabs.active
        return (type(remote) in (HomeRemote, SearchRemote) and remote._pending is not None
                and remote._pending[0] is self._source and remote._pending[1] is handle)

    def bind_completion(self, *, restart, reporting, exclusive, unmodified, outcome):
        """Bind the sole offline review before dispatch. No automatic reporting."""
        if not self._source._lock.acquire(blocking=False):
            raise ValueError('busy')
        try:
            return SkinCompletion(self, restart=restart, reporting=reporting, exclusive=exclusive,
                                  unmodified=unmodified, outcome=outcome)
        finally:
            self._source._lock.release()

    def capture_seek(self, handle):
        """Capture a tagged onPlayBackSeek. Delivery never supplies a position."""
        if not self._current(handle) or handle is not self._source.local_callbacks:
            return lambda: EventResult.STALE
        return handle._capture_seek()

    def sample(self, handle):
        """Read the local recording's timer pair. No timer or player is scheduled."""
        if not self._current(handle):
            return EventResult.STALE
        return self._source._sample(handle)

    def startup(self, handle, *, started_ns, as_of, read, picker, confirm=None):
        if not self._current(handle):
            return 'stale', None
        return choose_startup(self._source, handle, started_ns=started_ns, as_of=as_of,
                              read=read, picker=picker, confirm=confirm)

    def _binding(self, handle, list_id):
        if not self._current(handle):
            return None
        return self._pin(list_id)

    def _pin(self, list_id):
        chosen = None
        if type(self._tabs.active) is SearchRemote:
            chosen = self._tabs.active._saved_pin
            if chosen is not None:
                if list_id is None:
                    list_id = chosen.list_id
                elif not _identifier(list_id) or list_id != chosen.list_id:
                    return None
            if not _identifier(list_id):
                return None
        elif list_id is not None:
            return None
        return chosen, list_id

    def saved_next(self, panel, *, requested, restart, reporting, successor, series, confirm,
                   home_scope, snapshot, read_list, grant, edition, duration, as_of, list_id=None,
                   read_trakt=None, use_preview=False, show_titles=False):
        """Confirm the successor of the selected saved episode. Never open a source.

        Set show_titles=True to include a known episode name in the confirmation.
        Set use_preview=True to use the open Search list instead of a
        separate saved progress refresh. This never falls back to another pin.
        Supply a known successor and a complete synthetic series at the same
        observation time. Use a SeriesSnapshot reader for mutable rows or an
        EpisodeIndex for replace-only refreshes. As for saved startup, read_trakt, home_scope,
        journal owners and library guards must be pure local fixture probes.
        They also run during recorder entry and a later saved stop's final veto.
        """
        remote = self._tabs.active
        if (requested is not True or self._tabs._busy or type(remote) not in (HomeRemote, SearchRemote)
                or panel is None or remote.panel is not panel or remote._episode is None
                or not callable(series) or not callable(confirm)):
            return False
        if (type(show_titles) is not bool or type(use_preview) is not bool
                or use_preview and (list_id is not None or type(remote) is not SearchRemote)):
            return False
        self._tabs._busy = True
        try:
            home = self._tabs._editor
            binding = remote._next_preview(home) if use_preview else self._pin(list_id)
            if binding is None:
                return False
            chosen, key = binding
            read = _SavedNext(home, remote._episode, chosen, restart, reporting,
                              successor, series, self._source._cancelled, home_scope=home_scope,
                              snapshot=snapshot, read_list=read_list, grant=grant, edition=edition,
                              duration=duration, as_of=as_of, list_id=key, read_trakt=read_trakt)
            return remote.choose_next(panel, read, confirm, show_titles=show_titles)
        finally:
            self._tabs._busy = False

    def save_stop(self, handle, *, restart, edition, at, home_scope, snapshot, read_list, grant, list_id=None):
        """Persist only a measured local pause under the original synthetic profile."""
        binding = self._binding(handle, list_id)
        if binding is None:
            return False
        chosen, key = binding
        return save_stop(self._source, handle, self._tabs._editor, restart, chosen, key, edition, at,
                         home_scope=home_scope, snapshot=snapshot, read_list=read_list, grant=grant)

    def saved_startup(self, handle, *, restart, started_ns, as_of, picker, home_scope, snapshot,
                      read_list, grant, edition, duration, list_id=None, read_trakt=None, confirm=None):
        """Offer a saved stop on the original local dispatch. Search needs one explicit saved pin."""
        binding = self._binding(handle, list_id)
        if binding is None:
            return 'stale', None
        chosen, list_id = binding
        return choose_saved(self._source, handle, self._tabs._editor, restart, started_ns, as_of,
                            picker, confirm, grant, chosen, home_scope=home_scope, snapshot=snapshot,
                            read_list=read_list, edition=edition, duration=duration, list_id=list_id,
                            read_trakt=read_trakt)

    def landing(self, handle, at_ns):
        return self._current(handle) and observe_landing(self._source, handle, at_ns)

    def track(self, handle, picker, *, requested, preferred=None, compact=False, language=None):
        """Select one embedded track on the original local recording only.

        With compact=True the picker takes (labels, focus) and returns a
        zero-based visible index or Back. More than ten tracks need a range
        first. Set language to a two- or three-letter code to show only
        exact matches, preserving original track numbers. The separate
        preferred hint moves focus but never selects a track.
        """
        if not self._current(handle):
            return SubtitleView('stale')
        return select_subtitle(self._source, handle, picker, requested=requested, preferred=preferred,
                               compact=compact, language=language)

    def set_subtitle_visibility(self, handle, visible, *, requested):
        """Record show or hide on the current local file, without selecting or searching."""
        if not self._current(handle):
            return SubtitleView('stale')
        return set_subtitle_visibility(self._source, handle, visible, requested=requested)

    def subtitles(self, handle, dialog, *, requested):
        if not self._current(handle):
            return SubtitleView('stale')
        return search_subtitles(self._source, handle, dialog, requested=requested)

    def take_focus(self, handle):
        """Only retire the pending interaction when its origin consumes the return."""
        if not self._current(handle):
            return None
        return self._tabs.active.take_focus(handle)

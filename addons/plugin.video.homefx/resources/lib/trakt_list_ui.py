"""Inactive read-only list interaction using the existing Library and injected UI.

No Kodi imports, routes, account configuration or transport construction. Results
contain private invocation data; callers must not log them or cache them on disk.
"""
from dataclasses import dataclass, field

from .trakt_auth import AuthError
from .trakt_client import ApiError


_MESSAGES = {
    "ready": "Titles are metadata; no playable availability is established.",
    "empty": "No entries in this view.",
    "partial": "Some list entry types are not supported; this is not the complete list.",
    "saved": "HomeFX list choices saved. Configure each skin widget row separately.",
    "cancelled": "Cancelled. No new results are shown.",
    "authorization_needed": "Trakt authorization is needed. Open account setup in HomeFX.",
    "offline": "Connection unavailable. Check network/TLS and try again explicitly.",
    "changed": "Account or list choices changed. Reopen the view before continuing.",
    "busy": "A request or refresh is already in progress. Try again later.",
    "limited": "Service or account limit reached. Try again later.",
    "catalogue_limit": "The catalogue supports up to 5 selected lists and 10,000 unique titles. "
                       "Open one selected list instead.",
    "combined_movies_limit": "The combined view supports up to 5 selected lists and 10,000 unique movies. "
                             "Use Movie progress for one list instead.",
    "selected_calendar_limit": "The filtered personal calendar supports up to 5 selected lists and 100 unique shows. "
                               "Choose fewer lists or open the unfiltered personal calendar.",
    "selected_series_limit": "The combined view supports up to 5 selected lists, 10 shows, 50 seasons and "
                             "5,000 episodes. Use a per-show folder instead.",
    "selected_next_limit": "This combined view exceeds its workload limits. Use a per-show Next aired folder.",
    "unavailable": "This list or view is unavailable. Review your choices in HomeFX.",
    "failed": "The view could not be loaded safely. No new results are shown.",
    "page_unavailable": "This page is no longer available. Open the first page of the list or search again.",
}


@dataclass(frozen=True)
class ListResult:
    state: str
    rows: tuple = field(default=(), repr=False)
    unsupported_count: int = 0

    @property
    def message(self):
        return _MESSAGES[self.state]


def _error_state(error):
    kind = getattr(error, "kind", error.args[0] if error.args else "")
    if kind in {"reauthenticate", "reauthentication_required"}:
        return "authorization_needed"
    if kind in {"session_changed", "data_changed", "preferences_changed"}:
        return "changed"
    if kind in {"refresh_busy", "action_in_progress"}:
        return "busy"
    if kind == "page_unavailable":
        return "page_unavailable"
    if kind in {"selected_next_limit", "combined_movies_limit", "selected_series_limit", "catalogue_limit",
                "selected_calendar_limit"}:
        return kind
    if kind in {"rate_limit", "account_limit"}:
        return "limited"
    if kind in {"unavailable", "unavailable_selection"}:
        return "unavailable"
    if kind == "transport":
        return "offline"
    return "failed"


class TraktListUI:
    """A narrow adapter for the future gated Kodi entry point.

    Inject Dialog.multiselect, DialogProgress and Monitor objects. Pass cancelled
    to the service factory too so transport observes cancellation during reads.
    Widget reads never open dialogs. Results must be rendered as one completed
    directory, with failures clearing prior rows; no partial rows are emitted here.
    No widget URL identity or public route is allocated by this adapter.
    """
    def __init__(self, dialog, progress_factory, monitor):
        self._dialog = dialog
        self._factory, self._monitor = progress_factory, monitor
        self._progress = None

    def __repr__(self):
        return "TraktListUI(<private interaction>)"

    def _aborted(self):
        aborted = self._monitor.abortRequested()
        if type(aborted) is not bool:
            raise ValueError("invalid_ui_result")
        return aborted

    def cancelled(self):
        if self._aborted():
            return True
        if self._progress is not None:
            cancelled = self._progress.iscanceled()
            if type(cancelled) is not bool:
                raise ValueError("invalid_ui_result")
            return cancelled
        return False

    def _start_progress(self, title, message):
        """The caller owns cleanup even if Kodi cancels during creation."""
        self._progress = self._factory()
        # Only the monitor can be queried before the dialog is open.
        try:
            if self._aborted():
                return False
            self._progress.create(title, message)
        except Exception:
            # Error handlers may check cancellation again. Detach first.
            self._close()
            raise
        if self.cancelled():
            return False
        self._progress.update(0)
        return not self.cancelled()

    def _close(self):
        progress, self._progress = self._progress, None
        if progress is not None:
            progress.close()

    def _view_cancelled(self, guard):
        # A view check can process shutdown. The monitor poll can in turn
        # switch accounts, so revalidate the pinned view once before display.
        guard()
        if self.cancelled():
            return True
        guard()
        return False

    def _run(self, library, operation, widget=False, choosing=False):
        result = ListResult("failed")
        guard = None
        try:
            if self.cancelled():
                return ListResult("cancelled")
            if not widget and not self._start_progress("HomeFX — Trakt lists", "Loading read-only account data…"):
                self._close()
                return ListResult("cancelled")
            payload = operation()
            if payload is not None:
                guard = library.capture_view_guard()
            if payload is None or (not choosing and self.cancelled()):
                result = ListResult("cancelled")
            elif choosing:
                result = ListResult("saved", tuple(payload))
            else:
                rows, unsupported = payload["items"], payload["unsupported_count"]
                state = "partial" if unsupported else "ready" if rows else "empty"
                result = ListResult(state, tuple(rows), unsupported)
        except (AuthError, ApiError) as error:
            try:
                result = ListResult("cancelled" if self.cancelled() else _error_state(error))
            except Exception:
                result = ListResult("failed")
        except Exception:
            result = ListResult("failed")
        finally:
            try:
                self._close()
            except Exception:
                result = ListResult("failed")
        if result.state in {"ready", "empty", "partial", "saved"}:
            try:
                if choosing:
                    guard()  # A completed save still stands during shutdown.
                elif self.cancelled() or self._view_cancelled(guard):
                    return ListResult("cancelled")
            except (AuthError, ApiError) as error:
                return ListResult(_error_state(error))
            except Exception:
                return ListResult("failed")
        return result

    def choose(self, library):
        """Explicit local selection only; cancellation never becomes an empty save."""
        def chooser(refs, selected):
            # Closing progress can re-enter HomeFX and switch the account.
            # Keep the original view through both the picker and its answer.
            guard = library.capture_view_guard(selected=selected)
            cancelled = self.cancelled()
            self._close()
            if cancelled or self.cancelled():
                return None
            # Names are display-only. Commands/URLs never contain service text.
            labels = [ref.name.replace("[", "(").replace("]", ")") for ref in refs]
            if self._view_cancelled(guard):
                return None
            answer = self._dialog.multiselect("Select Trakt lists for HomeFX", labels,
                       preselect=[i for i, ref in enumerate(refs) if ref.key in selected])
            if answer is None or self.cancelled():
                return None
            guard()
            if self.cancelled():
                return None
            if (type(answer) is not list or len(set(answer)) != len(answer)
                    or any(type(i) is not int or not 0 <= i < len(refs) for i in answer)):
                raise ValueError("invalid_ui_result")
            return [refs[i].key for i in answer]
        return self._run(library, lambda: library.choose_lists(chooser, cancelled=self.cancelled),
                         choosing=True)

    def list(self, library, key, widget=False):
        return self._run(library, lambda: library.browse_list(key), widget=widget)

    def seasons(self, library, show_id):
        return self._run(library, lambda: {"items": library.series_seasons(show_id),
                                 "unsupported_count": 0})

    def episodes(self, library, show_id, season):
        return self._run(library, lambda: {"items": library.episode_view(show_id, season),
                                 "unsupported_count": 0})

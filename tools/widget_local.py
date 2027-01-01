"""Rehearse a saved Video row through tagged local recording and one fresh return."""
from dataclasses import dataclass
from threading import Lock
from time import monotonic_ns
from weakref import ref

from tools.episode_origin import EpisodeOrigin, _identity as _episode_identity, _items as _episode_items
from tools.list_origin import ListOrigin, SavedListChoices, ShowOrigin
from tools.local_restart import LocalRestart, _target
from tools.native_origin import ContinueOrigin, _ContinueSnapshot
from tools.native_playback import _blocked_owner
from tools.restart_progress import restart_view
from tools.resume_choice import _edition, _utc
from tools.resume_prompt import ResumeView
from tools.source_discovery import SourceDiscovery
from tools.source_handoff import LocalFixture
from tools.widget_episode_picker import pick_by_number
from resources.lib.playback_events import MAX_SECONDS, _seconds
from resources.lib.trakt_auth import AuthError
from resources.lib.trakt_client import ApiError
from resources.lib.trakt_list_ui import ListResult, _error_state


@dataclass(slots=True, repr=False)
class _Decision:
    callbacks: ref
    edition: str
    duration: float
    landed: bool = False


def _current(origin, owned):
    # These owner probes are pure flag reads. Keep the original Continue
    # order here, with the owner check after the feed guard.
    if type(origin) is ContinueOrigin:
        return origin.valid() and owned()
    return origin.valid(final_check=owned)


def _arguments(origin, details):
    if details is EpisodeOrigin:
        # The detail reader takes a number, not the folder filter. Keep
        # the original route intact for EpisodeOrigin.locate below.
        return (*origin._source[:3], origin._item[3])
    if details is not None:
        return origin._source, origin._item[2] if details is ListOrigin else origin._item[0]
    if type(origin) is EpisodeOrigin:
        return origin._source
    if type(origin) is ListOrigin and origin._page is not None:
        return origin._source, origin._page
    return (origin._source,)


def _failure(error):
    """Classify a private reader error without storing its text or payload."""
    if type(error) is AuthError and error.args and type(error.args[0]) is str:
        return _error_state(AuthError(error.args[0]))
    if type(error) is ApiError and type(getattr(error, 'kind', None)) is str:
        return _error_state(error)
    return 'failed'


def _selected_episode(route, view, index):
    """Bind a single row between the caller's two full ordered season checks.

    The open season already established unique IDs and coordinates. Keep
    its guard and filter, and let EpisodeOrigin validate the selected row
    across that guard. No sibling index is needed until the next refresh.
    """
    selected = dict(items=[view['items'][index]], unsupported_count=view['unsupported_count'], guard=view['guard'])
    return EpisodeOrigin(route, selected, 0)


@dataclass(slots=True)
class _SeasonSlot:
    """Remember replacement even after the parent page is collected."""
    current: ref = None


def _episode_guard(folder, index):
    """Keep one choice through source confirmation without retaining a season."""
    route, guard, expected = folder._route, folder._guard, folder._rows[index]
    row = folder._view['items'][index]
    canonical, count = row['id'], len(folder._rows)
    slot = folder._parent._season if type(folder) is _Season else None
    opened = slot.current if slot is not None else ref(folder)

    def matches(item):
        return (_episode_identity(item, *route[2:]) == expected and item['id'] == canonical
                and item['release_status'] == 'aired')

    def current():
        if slot is not None and slot.current is not opened:
            return False
        # Detached playback can outlive presentation, but the chosen row
        # still has to be aired and meet the original filter.
        active = opened()
        if active is None:
            return matches(row)
        view = active._view
        items = _episode_items(view)
        return (view['guard'] is guard and len(items) == count and matches(items[index]) and matches(row))

    def check():
        if not current() or guard() is not None or not current():
            raise ValueError('changed_episode')

    return check


def _select_aired(folder, index):
    view = folder._view
    # All displays upcoming and undated rows. A return from Stop must
    # retain the same selection rules as the original child season.
    if view['items'][index].get('release_status') != 'aired':
        return None
    episode = _selected_episode(folder._route, view, index)
    if (episode._item == folder._rows[index] and episode._guard is folder._guard and folder._current()
            and folder._view is view and view['items'][index].get('release_status') == 'aired'):
        episode._guard = episode._library_guard = _episode_guard(folder, index)
        return episode
    raise ValueError('changed_episode')


def _choose_episode(folder, lock, picker, requested, title_query, episode_number, show_titles):
    if requested is not True or not callable(picker) or not lock.acquire(blocking=False):
        return None
    try:
        # The picker checks the entire folder and the displayed projection
        # after the final reply, still under this reservation. Reuse that
        # preflight only until the next guard, never across dialogs.
        return pick_by_number(folder._view, picker, folder._current, folder._select_current,
                              title_query=title_query, episode_number=episode_number, show_titles=show_titles)
    except Exception:  # Private fixture or dialog errors are never labels.
        return None
    finally:
        lock.release()


class ReturnedFolder:
    """Retain one ordered read-only folder, never a locator or source grant.

    Focus follows the stopped title. A different visible row requires a
    separate choice, and each recording still needs its own source.
    """

    def __init__(self, origin, view, index, retained, report=lambda _: None, *, _projection=None):
        self._report, self._season = report, None
        self._loss_reported = False
        self._origin, self._view, self._index = origin, view, index
        self._guard, self._retained = view['guard'], retained
        self._lock = Lock()
        self._route = origin._source
        self._choices = None
        if type(origin) is ListOrigin:
            choices = self._choices = SavedListChoices(self._route, view)
            page, _, self._rows = choices._snapshot
            self._same = lambda: origin._page == page and choices._same()
        elif type(origin) is ContinueOrigin:
            if _projection is None:
                _projection = _ContinueSnapshot(view)
            elif type(_projection) is not _ContinueSnapshot or not _projection.same(view):
                raise ValueError('changed_continue_folder')
            self._rows = _projection.rows
            self._same = lambda: _projection.same(view)
        else:
            if _projection is None:
                snapshot = origin._snapshot(origin._source, view)
            else:
                guard, snapshot = _projection
                if self._guard is not guard or not origin._unchanged(self._route, view, snapshot):
                    raise ValueError('changed_episode_folder')
            self._rows = snapshot[2]
            self._same = lambda: origin._unchanged(origin._source, view, snapshot)

    def __reduce__(self):
        raise TypeError('private_saved_page')

    def display(self):
        """Return the guarded page and zero-based focus together, or nothing."""
        if not self._lock.acquire(blocking=False):
            return None
        try:
            return (self._view, self._index) if self._current() else None
        finally:
            self._lock.release()

    def _ordered_current(self):
        # The first return already located the row by its complete identity.
        # Equal ordered rows preserve those bounds and uniqueness. Keep the
        # same checkpoints as locate without rebuilding membership indexes.
        origin = self._origin

        def same():
            return (type(self._index) is int and 0 <= self._index < len(self._rows)
                    and origin._source is self._route and origin._item == self._rows[self._index]
                    and self._view.get('guard') is self._guard and self._same())

        def verify():
            # valid holds the original reservation and calls its interactive
            # guard first. Recheck both views across the first owner probe.
            return (self._guard() is None and same() and self._retained() is True
                    and origin._active() and self._guard() is None and same()
                    and self._retained() is True)

        if type(origin) is ContinueOrigin:
            # Preserve Continue.locate's two-view guard order and reject a
            # changed sibling before either owner probe can undo it.
            return (same() and self._guard() is None and origin.valid() and same()
                    and self._retained() is True and origin.valid() and self._guard() is None
                    and same() and self._retained() is True and same())

        # The last library-only guard in valid can still change the rows.
        return same() and origin.valid(final_check=verify) and same()

    def _current(self):
        try:
            current = self._ordered_current()
        except Exception:
            current = False
        # A spent return can lose access after a successful first display.
        # Explain the transition once, even if the host redraws repeatedly.
        # A child of the lost view must not replace its parent's guidance.
        if not current and not self._loss_reported:
            if self._season is not None:
                self._season.current = None
            self._loss_reported = True
            self._report('changed')
        elif current and self._loss_reported:
            self._loss_reported = False
            self._report(None)
        return current

    def select(self, index, *, requested):
        """Bind the chosen row on the original route, including its filter."""
        if (requested is not True or type(index) is not int or not 0 <= index < len(self._rows)
                or not self._lock.acquire(blocking=False)):
            return None
        try:
            return self._select(index)
        except ValueError:
            return None
        finally:
            self._lock.release()

    def _select(self, index):
        """Keep the parent reserved across a selection and any child read."""
        return self._select_current(index) if self._current() else None

    def _select_current(self, index):
        """Bind after the reserved preflight, then recheck across the origin guard."""
        if type(self._origin) is EpisodeOrigin:
            return _select_aired(self, index)
        if self._choices is None:
            # Full ordered checks bracket this guard. Only the chosen pause
            # needs a new identity, never a second index of all siblings.
            pause = dict(items=[self._view['items'][index]], guard=self._guard)
            selected = ContinueOrigin(self._route, pause, 0)
        else:
            selected = self._choices.select(index, requested=True)
            if selected is None or selected._page != self._origin._page:
                return None
        if selected._item == self._rows[index] and selected._guard is self._guard and self._current():
            return selected
        return None

    def choose_episode(self, picker, *, requested, title_query=None, episode_number=None, show_titles=False):
        """Browse ranges or confirm a name or exact episode number in the returned season."""
        if type(self._origin) is EpisodeOrigin:
            return _choose_episode(self, self._lock, picker, requested, title_query, episode_number, show_titles)
        return None

    def open_season(self, index, season, read, *, requested, episode_filter='all'):
        """Read one requested season of a visible show via synthetic widget_episodes.

        Keep the original movie focus. Never pick an episode on the viewer's
        behalf, even when the filtered folder contains a single row.
        """
        if (requested is not True or type(self) is not ReturnedFolder or self._choices is None
                or type(index) is not int or not 0 <= index < len(self._rows)
                or self._rows[index][0] != 'show' or not callable(read)
                or not self._lock.acquire(blocking=False)):
            return None
        try:
            row = self._rows[index]
            route = self._route, row[2], season, episode_filter
            if not EpisodeOrigin._valid_source(route):
                return None
            # Only the latest explicit season may issue guidance for this
            # page. A new request supersedes any unconsumed old failure.
            if self._season is None:
                self._season = _SeasonSlot()
            self._season.current = None
            self._loss_reported = False
            self._report(None)
            if type(self._select(index)) is not ShowOrigin:
                if not self._loss_reported:
                    self._report('changed')
                return None
            child = _Season(self, route, read(*route))
            if any(item[1] != row[1] for item in child._rows):
                self._report('unavailable')
                return None
            self._season.current = ref(child)
            return child if child._current() else None
        except Exception as error:
            self._report(_failure(error))
            return None
        finally:
            self._lock.release()


class _Season:
    """One guarded child directory sharing its parent's interaction reservation."""

    def __init__(self, parent, route, view):
        self._parent, self._route, self._view = parent, route, view
        self._snapshot = EpisodeOrigin._snapshot(route, view)
        self._rows, self._guard = self._snapshot[2], view['guard']

    def __reduce__(self):
        raise TypeError('private_saved_season')

    def _current(self):
        # A lost or superseded child cannot regain selection by restoring
        # the previous order. Only an explicit season read can replace it.
        latest = self._parent._season.current
        if latest is None or latest() is not self:
            return False

        def same():
            return (self._view.get('guard') is self._guard
                    and EpisodeOrigin._unchanged(self._route, self._view, self._snapshot))

        state = 'changed'
        try:
            if (same() and self._parent._current() and same() and self._guard() is None
                    and same() and self._parent._current() and same()):
                return True
        except Exception as error:
            state = _failure(error)
        self._lost(state)
        return False

    def _lost(self, state='changed'):
        latest = self._parent._season.current
        if latest is not None and latest() is self:
            self._parent._season.current = None
            self._parent._report(state)

    def display(self):
        if not self._parent._lock.acquire(blocking=False):
            return None
        try:
            return self._view if self._current() else None
        finally:
            self._parent._lock.release()

    def select(self, index, *, requested):
        """Bind one aired episode to this exact list, show, season and filter."""
        if (requested is not True or type(index) is not int or not 0 <= index < len(self._rows)
                or not self._parent._lock.acquire(blocking=False)):
            return None
        try:
            return self._select_current(index) if self._current() else None
        finally:
            self._parent._lock.release()

    def choose_episode(self, picker, *, requested, title_query=None, episode_number=None, show_titles=False):
        """Browse ranges or confirm a name or exact episode number without moving parent focus."""
        return _choose_episode(self, self._parent._lock, picker, requested, title_query, episode_number, show_titles)

    def _select_current(self, index):
        """The caller holds the parent reservation and just checked this season."""
        try:
            return _select_aired(self, index)
        except ValueError:
            self._lost()
        return None


class ReturnedPage(ReturnedFolder):
    """A saved list page only reopens the movie that regained focus."""

    def select(self, index, *, requested):
        if type(index) is not int or index != self._index:
            return None
        return super().select(index, requested=requested)


class WidgetLocal:
    """One offline profile and recording fixture. No provider or external readers.

    Supply a trusted origin paired with its exact library result. Keep the
    opaque tag passed to record(item, tag) for capture, sample and take_focus.
    Supply account and LocalRestart together for a disposable profile.
    The profile, cancellation and generation probes are pure flag reads.
    A file match alone cannot identify the emitter. No Kodi calls are made.
    """

    def __init__(self, generation, cancelled, current_generation, *, local_fixture, clock=monotonic_ns,
                 account=None, restart=None):
        if type(local_fixture) is not LocalFixture or not all(map(callable, (cancelled, current_generation, clock))):
            raise ValueError('invalid_widget_fixture')
        if account is not None or restart is not None:
            if type(restart) is not LocalRestart or not restart._owns(account, generation):
                raise ValueError('invalid_widget_checkpoint')
        self._restart = restart
        self._decision = self._watched = self._notice = None

        def stopped():
            status = cancelled()
            if status is False and (self._restart is not restart
                                    or restart is not None and not restart._owns(account, generation)):
                return True
            return status

        self._menu = SourceDiscovery(generation, stopped, current_generation,
                                     local_fixture=local_fixture, clock=clock, resume_account=account)
        self.select_subtitle = self._menu.local_adapter.select_subtitle
        self.set_subtitle_visibility = self._menu.local_adapter.set_subtitle_visibility
        self.search_subtitles = self._menu.local_adapter.search_subtitles
        self.capture = self._menu.local_adapter.capture
        self.sample = self._menu.local_adapter.sample

        def owned():
            return _blocked_owner(stopped, current_generation, generation) is None

        self._owned = owned

    def __reduce__(self):
        raise TypeError('noncopyable_widget_local')

    @property
    def timing(self):
        return self._menu.timing

    def discover(self, origin, *, requested, local, picker, before_group=None):
        """Only an explicit request can share the selected title with a fixture reader.

        Optional before_group('local') must return True before the read.
        """
        if requested is not True:
            return 'ignored'
        if (type(origin) not in (ListOrigin, EpisodeOrigin, ContinueOrigin)
                or not callable(local) or not callable(picker)
                or before_group is not None and not callable(before_group)):
            return 'invalid'

        def progress(group):
            return _current(origin, self._owned) and before_group(group) is True

        status, _ = self._menu.choose(origin.identity, local=local, supplied=None, cloud=None,
                                      scope='local', picker=picker, local_origin=origin,
                                      view_current=lambda: _current(origin, self._owned),
                                      before_group=progress if before_group is not None else None)
        return status

    def save_stop(self, *, edition, at, origins=()):
        """Save a measured partial stop before spending the saved return."""
        tagged = self._menu.local_adapter
        return tagged._run(False, False, self._save, tagged._adapter, edition, at, origins)

    def _save(self, adapter, edition, at, origins, *, watched_current=None):
        restart = self._restart
        dispatch = adapter._resolve(origins)
        session = adapter.session
        origin = session._origin
        if (restart is None or dispatch is None or origin is None or not _utc(at) or not _edition(edition)
                or not dispatch.callbacks.terminal_accepted or not adapter._attached(dispatch)):
            return False
        selection = dispatch.selection
        account = dispatch.resume_account
        episode_id = session._episode_id

        def retained():
            return (session._origin is origin and session._episode_id == episode_id
                    and selection._identity == origin.identity and adapter._same_profile(dispatch)
                    and restart._owns(account, selection._generation) and adapter._attached(dispatch)
                    and dispatch.callbacks.sequence == selection._selected._events._sequence
                    and selection._check_recording())

        try:
            if not retained() or not session._returnable(selection):
                return False
            retire = watched_current is not None
            # Retirement requires this dispatch's confirmed review. The
            # same completed stop cannot later masquerade as a new pause.
            watched = self._watched is not None and self._watched() is dispatch.callbacks
            if watched != retire:
                return False
            if retire:
                sample = selection.snapshot()
                if sample.state not in ('ended', 'stopped') or sample.progress is None or sample.progress <= 0:
                    return False
                fixture = selection._selected._fixture
                position, duration = None, sample.duration
            else:
                bookmark = selection.stopped_bookmark()
                if bookmark is None:
                    return False
                fixture = bookmark['fixture']
                position, duration = bookmark['position'], bookmark['duration']
            decision = self._decision
            if decision is not None and decision.callbacks() is dispatch.callbacks:
                # A mismatched landing can leave a measured offset in the
                # player. It cannot replace the verified pause on disk.
                if not decision.landed or decision.edition != edition or decision.duration != duration:
                    return False
            target = _target(restart._owner, origin.identity, fixture, edition, episode_id)

            def verified():
                if not retained():
                    return False
                if retire:
                    if selection.snapshot() != sample or not selection._verified_observation(sample.state):
                        return False
                elif selection.stopped_bookmark() != bookmark:
                    return False
                return (_current(origin, self._owned) and (not retire or watched_current(sample) is True)
                        and retained())

            return restart._store(target, at, position, duration, verified, retire=retire)
        except Exception:
            return False

    def resume(self, *, edition, duration, as_of, prompt, origins=(), read_trakt=None):
        """Compare a local pause or completion on a fresh recorder. Never seek or write.

        Optional read_trakt is a pure probe of a fabricated Activity or TraktProgress pair.
        Return None for explicit absence. Never fetch or refresh from this
        probe, including during the final comparison at each stage.
        """
        tagged = self._menu.local_adapter
        return tagged._run(('busy', None), ('stale', None), self._resume, tagged._adapter,
                           edition, duration, as_of, prompt, origins, read_trakt)

    def _resume(self, adapter, edition, duration, as_of, prompt, origins, read_trakt):
        stale = ('stale', None)
        restart = self._restart
        dispatch = adapter._resolve(origins)
        session = adapter.session
        if (restart is None or dispatch is None or not adapter._attached(dispatch)
                or read_trakt is not None and not callable(read_trakt)
                or session._origin is None or not _utc(as_of) or not _edition(edition)
                or not _seconds(duration, MAX_SECONDS) or not duration
                or not self._owned() or not adapter._same_profile(dispatch)):
            return stale
        selection = dispatch.selection
        if selection._attempt_id != 1 or selection._resume_source is not None:
            return stale
        account = dispatch.resume_account
        origin = session._origin
        episode_id = session._episode_id
        fixture = selection._selected._fixture
        menu = self._menu
        tagged = menu.local_adapter
        identity = selection._identity.copy()
        revision = restart._revision()
        view = observation = None

        def bound():
            # The saved row can change the profile or replace a stop. Check
            # both the Video profile and the original checkpoint after it.
            return (revision is not None and self._owned() and self._menu is menu
                    and menu.local_adapter is tagged and tagged._adapter is adapter and menu._local is session
                    and type(menu._resume_account) is str and menu._resume_account == account
                    and session._origin is origin and session._episode_id == episode_id
                    and selection._identity == identity
                    and selection._selected._fixture == fixture and selection._check_recording())

        def unchanged():
            return bound() and revision == restart._revision()

        def reconcile(visible):
            nonlocal revision
            if not bound():
                return False
            latest = restart._revision()
            if latest == revision:
                return True
            if latest is None or observation is None:
                return False
            try:
                # A different title may have replaced the whole journal.
                # Keep the original decision and require its exact pause.
                if checkpoint() != observation or latest != restart._revision():
                    return False
                revision = latest
                return visible()
            except Exception:
                return False

        def media():
            current = ResumeView(account, fixture, edition, duration, None, None)
            if read_trakt is None:
                return current
            try:
                return restart_view(current, read_trakt(), identity, selection._generation, episode_id, as_of)
            except Exception:
                return None

        def fresh():
            nonlocal view
            view = media()
            return view

        def checkpoint():
            return restart.read(account, selection._generation, identity.copy(),
                                fixture, edition, episode_id=episode_id,
                                include_completion=read_trakt is not None)

        def saved():
            nonlocal observation
            observation = checkpoint()
            return observation

        def verify(visible):
            # The checkpoint read can wait on another recorder. Recheck
            # ownership before consulting independent activity. That read
            # can lose the saved row. Finish with the passive library guard
            # and original profile/revision, without another interactive poll.
            try:
                return (observation is not None and checkpoint() == observation
                        and visible() and media() == view and bound()
                        and origin._library_current() and unchanged())
            except Exception:
                return False

        decision = adapter._resume(dispatch.coverage.started_ns, as_of, fresh, prompt, origins,
                                   restart_read=saved, restart_current=unchanged, restart_reconcile=reconcile,
                                   restart_verify=verify if read_trakt is not None else None)
        if decision[0] in ('resume', 'beginning'):
            self._decision = _Decision(ref(dispatch.callbacks), edition, duration)
        return decision

    def observe_landing(self, at_ns, *, origins=()):
        """Consume one independent timer pair on the same tagged recording."""
        tagged = self._menu.local_adapter
        return tagged._run(False, False, self._land, tagged._adapter, at_ns, origins)

    def _land(self, adapter, at_ns, origins):
        dispatch = adapter._resolve(origins)
        decision = self._decision
        if dispatch is None or decision is None or decision.callbacks() is not dispatch.callbacks:
            return False
        if not adapter.observe_landing(at_ns, origins=origins):
            return False
        decision.landed = True
        return True

    def take_focus(self, read, *, origins=()):
        """Read the original route once, returning a zero-based index or None.

        Pass the corresponding synthetic library method (widget_list,
        widget_list_page, widget_episodes or widget_continue). A failed read
        spends the return. A queued, foreign or ambiguous stop does not.
        """
        tagged = self._menu.local_adapter
        # Share the discovery reservation across the read and lookup. A
        # callback can still arrive, but another menu cannot take this slot.
        return tagged._run(None, None, self._refresh, tagged._adapter, read, origins)

    def take_folder(self, read, *, requested, origins=()):
        """Restore Continue, a full saved list or a season with its focused row.

        Supply the same widget_continue, widget_list or widget_episodes reader as for
        take_focus. A removed title leaves no target and never changes routes.
        """
        if requested is not True or not callable(read):
            return None
        tagged = self._menu.local_adapter
        return tagged._run(None, None, self._refresh, tagged._adapter, read, origins, folder=ReturnedFolder)

    def take_list_page(self, read, *, requested, origins=(), browse=False):
        """Use widget_list_page to restore the exact page instead of take_focus.

        The stopped movie must still be on this page. By default only
        that movie can be reopened. With browse=True return a guarded
        folder for explicit choices among the same page's movies and
        whole shows. Never follow a title or issue a second lookup.
        """
        if requested is not True or not callable(read) or type(browse) is not bool:
            return None
        tagged = self._menu.local_adapter
        return tagged._run(None, None, self._refresh, tagged._adapter, read, origins,
                           folder=ReturnedPage, browse=browse)

    def take_continue_details(self, read, *, requested, origins=()):
        """Instead of take_focus, reopen just the original read-only Continue detail.

        Supply widget_continue_details(source_ref, item_ref) bound to the
        original synthetic folder. Return its single guarded view, or None.
        The display must still invoke the guard before using the view. Never
        retry a failed detail through the full feed or infer a seek offset.
        """
        return self._details(ContinueOrigin, read, requested, origins)

    def take_list_details(self, read, *, requested, origins=()):
        """Reopen one movie from an unfiltered, unpaged saved list via widget_details.

        This replaces take_focus for a single return. The trusted reader
        verifies full membership before projecting the selected movie.
        Invoke the returned view's guard again at display. Paged origins
        keep their page-bound take_focus route and cannot use this shortcut.
        """
        return self._details(ListOrigin, read, requested, origins)

    def take_episode_details(self, read, *, requested, origins=()):
        """Reopen the exact selected-list episode via widget_episode_details.

        This spends the same return as take_focus. The library checks the
        full season. The returned row must still match the original show,
        episode ID, coordinates and filter. Invoke its guard at display.
        """
        return self._details(EpisodeOrigin, read, requested, origins)

    def _details(self, route, read, requested, origins):
        if requested is not True or not callable(read):
            return None
        tagged = self._menu.local_adapter
        return tagged._run(None, None, self._refresh, tagged._adapter, read, origins, details=route)

    def take_return_notice(self, *, origins=(), local_status=None):
        """Explain a spent return, lost folder or failed child season once.

        Optionally pass the same fabricated profile's Session.status. An
        interrupted refresh can expire between the lost view and this
        display. Only inspect local account state, never reopen the route.
        """
        tagged = self._menu.local_adapter
        return tagged._run(None, None, self._explain, tagged._adapter, origins, local_status)

    def _explain(self, adapter, origins, local_status):
        dispatch = adapter._resolve(origins)
        if dispatch is None or self._notice is None or self._notice[0]() is not dispatch.callbacks:
            return None
        # The tagged reservation prevents another consumer. A folder may
        # still issue a newer notice during an owner or local status probe.
        notice = self._notice

        def current():
            return (adapter._attached(dispatch) and adapter.session._returnable(dispatch.selection)
                    and adapter._same_profile(dispatch) and adapter._attached(dispatch)
                    and self._notice is notice)

        try:
            if not current():
                return None
            state = self._notice_state(notice[1], local_status)
            return ListResult(state) if current() else None
        finally:
            if self._notice is notice:
                self._notice = None

    @staticmethod
    def _notice_state(state, local_status):
        if local_status is not None and state in ('changed', 'busy', 'authorization_needed'):
            try:
                status = local_status()['state']
                if type(status) is not str:
                    state = 'failed'
                elif status == 'refreshing':
                    state = 'busy'
                elif status in ('reauth', 'disconnected'):
                    state = 'authorization_needed'
                elif status in ('ready', 'refresh_required'):
                    state = 'changed'
                else:
                    state = 'failed'
            except Exception:
                state = 'failed'
        return state

    def _refresh(self, adapter, read, origins, *, details=None, folder=None, browse=False):
        dispatch = adapter._resolve(origins)
        if dispatch is None or not dispatch.callbacks.terminal_accepted or not adapter._attached(dispatch):
            return None
        session = adapter.session
        origin = session._origin
        if origin is None or session._pending is not None:
            return None
        if (folder is ReturnedFolder and type(origin) not in (ContinueOrigin, EpisodeOrigin)
                and not (type(origin) is ListOrigin and origin._page is None)):
            return None
        if folder is ReturnedPage and (type(origin) is not ListOrigin or origin._page is None):
            return None
        if details is not None and (type(origin) is not details
                                    or details is ListOrigin and origin._page is not None):
            return None

        def retained():
            return session._returnable(dispatch.selection) and adapter._attached(dispatch)

        source = origin._source
        result = None
        state = 'changed'
        try:
            if retained() and _current(origin, retained):
                state = 'unavailable'
                result = read(*_arguments(origin, details))
                if details and (type(result) is not dict or type(result.get('items')) is not list
                                or len(result['items']) != 1):
                    result = None
        except Exception as error:
            # Retain only a public Video state, never the reader, account,
            # title, raw exception or any metadata from a failed read.
            state, result = _failure(error), None

        def report(problem):
            # A retained page may outlive its recorder. Do not overwrite
            # another attempt's guidance or poll the library to classify it.
            if adapter._same_profile(dispatch) and adapter._attached(dispatch):
                self._notice = None if problem is None else (ref(dispatch.callbacks), problem)

        project = folder is ReturnedFolder and type(origin) in (ContinueOrigin, EpisodeOrigin)
        index = adapter.return_index(source, result, origins=origins, _return_folder=project)
        if folder is not None and index is not None:
            try:
                if project:
                    index, snapshot = index
                    return ReturnedFolder(origin, result, index, retained, report, _projection=snapshot)
                return (ReturnedFolder if browse else folder)(origin, result, index, retained, report)
            except (KeyError, ValueError):
                # A view may be cleared between the last lookup and handoff.
                index = None
        if index is None and session._origin is None and retained():
            report(state)
        if details:
            # The adapter checks both views and the exact item reference,
            # title and episode coordinates under the same return reservation.
            return result if index == 0 else None
        return index

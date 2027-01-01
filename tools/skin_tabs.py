"""Offline tab bar over one synthetic saved editor. No Kodi registration."""
from dataclasses import dataclass
from weakref import ref

from tools.skin_artwork import Artwork, SwatchSnapshot, _Viewport
from tools.skin_list_remote import ListRemote
from tools.skin_order import edit_order
from tools.skin_playlists import PlaylistError
from tools.skin_remote import HomeRemote, RemoteView
from tools.skin_restart import SavedHome
from tools.skin_search_remote import SearchRemote
from tools.skin_unpin import edit_unpin
from tools.skin_visibility import edit_display


@dataclass(frozen=True, slots=True)
class TabView:
    state: str
    control: int


class SkinTabs:
    """Route keys only to the active section. Replace the display after each key.

    Use active for section-specific inputs such as keyboard edits and delivered
    callbacks. Route directional keys and Back here. Settings edits are staged
    on the shared editor and need a separate explicit save. With
    reuse_adjacent=True, stable swatches may follow adjacent title
    movements on a single row. Find, Find Next and Previous and My List
    title moves can skip cards within the same immutable page and row.
    """

    def __init__(self, editor, *, cancelled=None, tracks=None, track_fixtures=None, reuse_adjacent=False):
        if type(editor) is not SavedHome or type(reuse_adjacent) is not bool:
            raise PlaylistError('invalid_home')
        self._editor = editor
        self._reuse_adjacent = reuse_adjacent
        self._video = None
        if cancelled is not None:
            from tools.skin_video import TabVideo
            self._video = TabVideo(self, cancelled, tracks=tracks, track_fixtures=track_fixtures)
        self._control = 101
        self._artwork_limit = 20
        self._active = None
        self._strip = None
        self._swatches = None
        self._busy = False

    def __reduce__(self):
        raise TypeError('noncopyable_tabs')

    @property
    def video(self):
        """Recording controls are available only with a supplied cancellation probe."""
        return self._video

    @property
    def active(self):
        return self._active

    def press(self, key, *, fixture=None, prompt=None, query=None, media=None):
        if type(key) is not str or key not in (
                'left', 'right', 'down', 'up', 'select', 'back', 'jump', 'title', 'find', 'find_next', 'find_previous', 'filter'):
            raise PlaylistError('invalid_key')
        if self._busy:
            return TabView('busy', self._control)
        self._strip = None
        last, self._swatches = self._swatches, None
        self._busy = True
        try:
            if key == 'filter':
                # Scope the request to media type. Never map text to a
                # visibility control, open another tab or issue a lookup.
                kinds = ('all', 'movie', 'show')
                if self._active is None or type(media) is not str or media not in kinds:
                    return TabView('invalid', self._control)
                offset = kinds.index(media)
                if type(self._active) is HomeRemote:
                    return self._active.filter_row(201 + offset)
                if type(self._active) is ListRemote:
                    return self._active.filter_preview(301 + offset)
                return self._active.filter_results(401 + offset)
            if key in ('find', 'find_next', 'find_previous'):
                # Completed text only. Do not open a keyboard, switch tabs,
                # submit a Trakt request or keep a query in the tab bar.
                if self._active is None:
                    return TabView('invalid', self._control)
                if key in ('find_next', 'find_previous'):
                    action = self._active.find_next if key == 'find_next' else self._active.find_previous
                    return self._move(last, key, action)
                return self._move(last, key, lambda: self._active.find_title(query))
            if key == 'title':
                # Home and Search open details. My List only moves focus.
                if self._active is None or not callable(prompt):
                    return TabView('invalid', self._control)
                if type(self._active) is ListRemote:
                    return self._move(last, key, lambda: self._active.pick_title(prompt))
                return self._active.pick_title(prompt)
            if key == 'jump':
                return self._jump(prompt)
            if self._active is not None:
                if type(self._active) is SearchRemote and key == 'up' and self._active._up_to_tab():
                    self._active = None
                    return TabView('tab', self._control)
                if key in ('left', 'right'):
                    view = self._move(last, key, lambda: self._active.press(key))
                elif type(self._active) is SearchRemote:
                    view = self._active.press(key, fixture=fixture)
                else:
                    view = self._active.press(key)
                if view.state in ('closed', 'tab'):
                    self._active.close()
                    self._active = None
                    if view.state == 'tab':
                        self._control = view.control
                    return TabView('tab', self._control)
                return view
            if self._control in (501, 502):
                if key in ('up', 'back'):
                    self._control = 104
                elif key in ('left', 'right'):
                    self._control = 502 if self._control == 501 else 501
                elif key == 'select' and self._control == 501 and prompt is not None:
                    state, self._artwork_limit = edit_display(self._editor, prompt, self._artwork_limit)
                    return TabView(state, 501)
                if self._control != 104:
                    return TabView('settings', self._control)
            elif key in ('left', 'right'):
                self._control = 101 + (self._control - 101 + (1 if key == 'right' else -1)) % 4
            elif key in ('down', 'select'):
                if self._control == 104:
                    self._control = 501
                    return TabView('settings', 501)
                if self._control == 103:
                    self._active = SearchRemote(self._editor.rows)
                    return TabView('input', 103)
                controller = HomeRemote if self._control == 101 else ListRemote
                self._active = controller(self._editor.rows)
                return self._active.press(key)
            return TabView('tab', self._control)
        finally:
            self._busy = False

    def _move(self, last, key, action):
        before = self._strip_position(last[0]()) if self._reuse_adjacent and last is not None else None
        view = action()
        if before is not None:
            after = self._strip_position(view)
            if after is not None and after[0] is before[0] and after[1] == before[1]:
                # A cancelled title picker keeps its old focus. Carry slots
                # only on an actual move there. A Find miss owns no strip.
                delta = after[2] - before[2]
                if (key in ('find', 'find_next', 'find_previous')
                        or key == 'title' and delta != 0
                        or key in ('left', 'right') and delta in (0, 1 if key == 'right' else -1)):
                    self._swatches = ref(view), last[1], last[2]
        return view

    def _strip_position(self, view):
        # Only the controller knows whether a new display still represents
        # the original page. Never compare caller-provided labels or IDs.
        remote = self._active
        if view is not None:
            if type(remote) is HomeRemote and view is remote._view:
                focus = remote._trail[-1]
                return remote._window, focus.row, focus.card
            if type(remote) is SearchRemote and remote._lists is None and view is remote._card_view:
                return remote._page, 0, remote._index
            if type(remote) is SearchRemote:
                remote = remote._lists
            if type(remote) is ListRemote and remote._can_decorate(view):
                return remote._preview, 0, remote._focus
        return None

    def _jump(self, prompt):
        """One offline command, with prompt(labels, focus) for each bounded choice.

        Home tab or filter chooses a visible pin. Inside a title row or
        preview choose a page. Never enter another tab or run a lookup.
        """
        if not callable(prompt):
            return TabView('invalid', self._control)

        def choose_row(remote):
            return remote.pick_row(lambda labels: prompt(labels, 0))

        if self._active is None:
            if self._control != 101:
                return TabView('invalid', self._control)
            # Stage a filter without opening the first row. Only a confirmed
            # card enters Home, so cancellation leaves the tab bar focused.
            home = HomeRemote(self._editor.rows)
            home.press('select')
            view = choose_row(home)
            if view.state == 'card':
                self._active = home
                return view
            home.close()
            return TabView('tab' if view.state == 'filter' else view.state, 101)

        if type(self._active) is HomeRemote:
            # Only a filter accepts a row request. A card declines before
            # any probe or prompt. Never retry a cancelled or lost selection.
            view = choose_row(self._active)
            if view.state != 'invalid':
                return view
            return self._active.pick_page(prompt)
        return self._active.jump_menu(prompt)

    def set_artwork_limit(self, limit):
        """In Display, cap swatch reads per settled strip for this tab session.

        Zero keeps captions only. One decorates just the featured title.
        The default permits the whole visible strip. No pin or file edits.
        """
        if self._busy or self._control != 501 or type(limit) is not int or not 0 <= limit <= 20:
            return False
        self._artwork_limit = limit
        return True

    def queue_artwork(self, view, *, first, count):
        """Keep only the latest viewport for this UI turn. No work on input.

        Return a one-use ticket for the caller's next idle turn. Keep no
        readers, queries or card data alive here. Navigation cancels the
        ticket and the active remote verifies focus again at delivery.
        """
        if self._busy:
            return None
        self._strip = None
        if (type(first) is not int or type(count) is not int or not 0 <= first < 20 or not 1 <= count <= 20
                or not (type(self._active) is HomeRemote and type(view) is RemoteView and view is self._active._view
                        or type(self._active) in (ListRemote, SearchRemote) and self._active._can_decorate(view))):
            return None
        ticket = object()
        self._strip = ticket, ref(view), first, count
        return ticket

    def flush_artwork(self, ticket, *, read, cancelled, featured=False):
        """A delayed notification cannot consume the next strip or retry a failed read."""
        if self._busy:
            return Artwork('busy')
        if self._strip is None or self._strip[0] is not ticket:
            return Artwork('stale')
        _, owner, first, count = self._strip
        self._strip = None
        view = owner()
        if view is None:
            return Artwork('stale')
        return self.artwork(view, first=first, count=count, read=read, cancelled=cancelled, featured=featured)

    def artwork(self, view, *, first, count, read, cancelled, featured=False):
        """Decorate the visible strip once navigation settles.

        Supply a zero-based first card and display capacity, including
        the focused slot. Leave the rest of the page as placeholders.
        With featured=True the same guarded pass supplies poster labels
        and the featured title. Set read=None for a text-only display.
        A SwatchSnapshot can reuse successful slots from the immediately
        preceding strip with the same reader. By default only another
        delivery on the identical view can reuse those slots.
        """
        if self._busy:
            return Artwork('busy')
        self._strip = None
        if type(self._active) not in (HomeRemote, ListRemote, SearchRemote):
            return Artwork('stale')
        self._busy = True
        try:
            last, self._swatches = self._swatches, None
            previous = ()
            if last is not None and last[0]() is view and last[1]() is read:
                previous = last[2]
            viewport = _Viewport(first, count, self._artwork_limit, previous)
            result = self._active.artwork(view, read=read, cancelled=cancelled, viewport=viewport,
                                          featured=featured)
            if type(read) is SwatchSnapshot and result.state == 'ready':
                # Keep only small palette indices. Never own the view,
                # fixture reader, or labels beyond this delivery.
                self._swatches = ref(view), ref(read), result.slots
            return result
        finally:
            self._busy = False

    def reorder(self, prompt):
        """Stage moves in Display. Never persist on dialog exit."""
        return self._display_edit(edit_order, prompt)

    def unpin(self, prompt):
        """Review selected pins before staging local removal in Display."""
        return self._display_edit(edit_unpin, prompt)

    def _display_edit(self, action, prompt):
        if self._busy or self._control != 501:
            return 'invalid'
        self._busy = True
        try:
            return action(self._editor, prompt)
        finally:
            self._busy = False

    def save(self):
        """Persist local changes only from the Display control."""
        if self._busy or self._control != 501:
            return False
        self._busy = True
        try:
            self._editor.save()
            return True
        finally:
            self._busy = False

# Set up HomeFX widgets on your TV

Start with one saved Trakt list in one unused row. **HomeFX supplies the
folder. Your skin puts it on Home.** Keep your working rows in place.

[Choose a row](#choose-a-row) · [Check the remote](#check-the-remote) ·
[Fix a row](#fix-a-row) · [Undo the change](#undo-the-change)

## Open your list first

1. In Kodi, open **Video add-ons → HomeFX Development Video**. For a first
   install or connection, follow the [installation guide](https://susanto-dev.github.io/homefx/install.html).
   Already connected? Keep your login and selections.
2. Open **Widget folders (choose in your skin) → Selected lists**. If you
   haven't saved a list yet, go back to the add-on menu and use **Choose
   personal or liked lists**.
3. Open your saved list. Check that you see the titles you expect. Remember
   this folder for the skin picker.

**Trying the demo?** In **HomeFX Preview**, use **Select demo widget lists**.
In the picker below, follow **HomeFX Preview → Widget sources** into a demo
list or view. Preview shows synthetic titles and uses no Trakt account.

## Add one row

These steps use Kodi 21.2 and **Arctic: Zephyr - Reloaded 3.0.3** with the
**Vertical Multi Widget Netflix** layout. Picker labels can vary by language
and Skin Shortcuts version. The exact steps still need checking on the TV.

1. Go to **Skin settings → Home → Customise home menu**.
2. Select the home menu item where the row belongs. Open **Widgets** and
   pick a free slot, such as **Widget 1**. Select **Widget 1** again inside
   that slot to choose the source.
3. Open **Video Library → Video Add-On → HomeFX Development Video**.
4. Enter **Widget folders → Selected lists → your saved list**.
   Choose **Use as widget** inside the folder containing titles.
5. Back out to Home. Let the skin rebuild, then select the menu item you
   chose. Look for a row of titles. Use **Widget aspect** in the slot
   settings to adjust the tile shape.

## Choose a row

On a shared TV, anyone looking at Home may see titles and progress. Each
refresh can make fresh Trakt requests, including history reads for progress
rows. Opening the catalogue, episode, show progress, Continue watching or
calendar picker checks your account and builds the folder choices together
from local storage. It does not fetch list titles or watch history at this
step. Open the final view in the picker before choosing **Use as widget**.

**Without reading watch history**

- **Selected lists → saved list** shows movies and shows. Loading this
  basic row reads account and list data without fetching watch history.
  Opening a show's seasons can read history.
- **Titles across selected lists** includes [date views](selected-catalogue.md)
  for movie releases and show premieres. You can keep an existing mixed
  row and add a second one for just movies or shows.
- **Upcoming episodes (personal calendar)** offers the [whole calendar or
  selected shows only](calendar-widget.md). Both cover future episodes within
  seven UTC dates starting today. Watched status stays unknown. A selected
  show may be missing from your personal calendar.

**Reads watch history**

- **Movie progress → saved list → view** filters one list. For a combined
  row, use **Movies across selected lists → Released unwatched movies**.
- **Show progress across selected lists → In progress** gives one tile per
  qualifying show. Choose **All** to include shows with unknown progress.
- **Episodes across selected lists → Next aired unwatched episode** picks
  the earliest known unwatched aired episode in story order per show.
  Choose **Continue watching episodes** for paused episodes instead.
  If you already use **Next aired episodes → Next aired unwatched —
  selected shows**, you can keep that row.
- **Shows and episodes → saved list → show** lets you pick a single show's
  episode view. For just one season, enter **Seasons and episodes** and
  then the season.
- **Continue watching (account-wide; reads history) → Continue watching —
  this account** can include paused movies and episodes outside your lists.

### Keep a row after an update

Keep the same Development Video profile and Trakt account. A row for one
list follows that list when you reorder your selections, even if two lists
have the same name. A row across selected lists follows the current selection.
After switching accounts, choose the folder again for the new account.
If you return to an older build, check that its picker still offers your
filter before saving the row again.

## Check the remote

1. Move several tiles along the row. Open movie details or a show's seasons.
   Press **Back** and check where focus returns. HomeFX provides metadata
   and placeholder art. It does not play titles or write to Trakt.
2. Reopen the source picker and cancel without saving. Check the row is
   intact. If a folder offers cancellation during loading, try cancelling
   once and reopening it.
3. Fully quit and restart Kodi. Check that the list and row survive. Time
   how long Home takes to show usable tiles, then reopen Home and time
   it again. Try the same **Back** check.
4. Once one row works, add a second list or view in another free slot.
   Compare loading time and remote response with both rows visible.

## Fix a row

- **Menu options or page links instead of titles?** Choose the source
  again under **Widget folders**. Enter the actual list or view. Keep
  **Browse selected lists (20 per page)** for browsing inside the add-on.
- **The heading won't open the list?** Try **Open full list** on a list
  title or open the list inside HomeFX. In the menu shortcut picker,
  **Create menu item to here** adds a separate shortcut.
- **Blank row or offline?** Open the same folder directly in the add-on.
  A successful filter can have zero matches. A failed request tells you
  nothing about the contents. Restore connectivity and reopen the folder.
  **Local connection status (no network)** checks local state only.
- **Missing view?** Check **Device / build information (no network)**.
  Development Video updates manually. Use the verified checksum-named ZIP
  from [HomeFX downloads](https://susanto-dev.github.io/homefx/) and
  restart Kodi. Keep the same add-on and profile.
- **Slow or oversized row?** Try a single list or one show. Progress views
  may fetch many seasons, and two rows can repeat requests.

## Undo the change

Return to **Customise home menu → your menu item → Widgets**. Clear only
the new slot or restore its previous source, then let Home rebuild.
Leave your login, saved lists and other skin settings alone.

For help, share the build version, failed step and approximate load times.
Keep codes, credentials, list names, titles, history, screenshots and logs
private. See the [TV checklist](https://github.com/susanto-dev/homefx/blob/main/docs/widget-mvp.md#one-list-one-row-tv-check)
for a more detailed check.

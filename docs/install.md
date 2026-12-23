# Install HomeFX on Android or Google TV

HomeFX adds folders and home-screen widget sources to Kodi. It runs alongside your
existing skin and add-ons; you do not need to replace them or install a separate
server or Android app.

**Choose your path before installing.** Add the [HomeFX source](#2-add-the-homefx-source-in-kodi)
once. Then use one of these paths.

- **Demo titles, no account.** Install [HomeFX Preview from its repository](#3-install-the-repository-then-homefx-preview).
  Follow the [first-use checks](#5-run-the-first-use-checks) and [demo widget setup](#6-put-a-demo-list-on-your-existing-home-screen).
- **Real Trakt lists, invited testers only.** Install [HomeFX Development Video](#optional-development-video-candidate)
  directly from the source. It has its own login and widgets.
- **Account diagnostics only.** The [Development Test program](#optional-development-account-test)
  is optional. Skip it for both video add-ons.

Neither video add-on starts playback, connects to Real-Debrid or writes to Trakt.
Watched changes in Preview affect only local demo data.

Already installed? See [updates and removal](#7-update-or-uninstall) or
[troubleshooting](#8-if-something-goes-wrong). Repository updates and widget
navigation still need TV checks.

## 1. Before you begin

You need:

- Android TV or Google TV with **Kodi 21.2** already installed, a working remote,
  internet access and enough free storage for an add-on installation.
- Access to Kodi settings. The wording or position of settings can vary with your skin.
- Your existing skin. The widget example targets **Arctic Zephyr Reloaded 3.0.3**
  with **Vertical Multi Widget Netflix**; HomeFX does not install or distribute it.

You do not need a Trakt or Real-Debrid account to try this preview. Do not enter
account credentials or tokens into the File manager source or a plugin URL.

The official **HomeFX project source** is:

[https://susanto-dev.github.io/homefx/](https://susanto-dev.github.io/homefx/)

The download page lists the published Preview version, the repository installer
and SHA-256 checksums. Use the filename shown there for your chosen add-on.
A file ending in `.sha256` is a checksum, not an installer. The
[advanced folder](https://susanto-dev.github.io/homefx/advanced/) contains manual
Preview downloads and program diagnostics when available. HomeFX is a third-party
project outside Kodi's official repository.

## 2. Add the HomeFX source in Kodi

1. Open Kodi and go to **Settings → File manager**.
2. Choose **Add source**. If necessary, open the entry marked **None** to edit the address.
3. Enter exactly `https://susanto-dev.github.io/homefx/`, including `https://` and
   the final `/`. Confirm with **OK**.
4. Give the source a name such as **HomeFX**, then confirm the source with **OK**.
5. Return to Kodi's home screen. Adding a source only saves its address; it has not
   installed an add-on yet.

If Kodi cannot reach the source, stop here and use the troubleshooting section
below. Do not replace HTTPS with HTTP or accept a certificate warning to continue.

## 3. Install the repository, then HomeFX Preview

1. Open **Add-ons** and its package-browser control, usually the open-box icon.
   You can also reach the add-on browser through **Settings → Add-ons**.
2. Choose **Install from zip file**.
3. Kodi may block installation from unknown sources. Only continue if you
   checked the HTTPS address and trust the project and its code.
4. If you choose to proceed, review **Settings → System → Add-ons → Unknown sources**
   and read Kodi's warning before confirming. Return to **Install from zip file**.
   Apply the same trust checks to every manual ZIP installation.
5. Select **HomeFX**, then the ZIP starting with `repository.homefx-`. Match the
   complete filename to the download page. Wait for Kodi's repository-installed
   notification.
6. Choose **Install from repository → HomeFX Preview Repository → Video add-ons →
   HomeFX Preview → Install**. Review the add-on information and any installation
   confirmation Kodi presents. Wait for the installation notification.
7. Return to the add-ons screen. **HomeFX Preview** should now be under
   **Video add-ons**. A repository-installed notification alone does not mean the
   video add-on is installed.

You can turn **Unknown sources** off again after installation if that is your
preferred policy. A future manual ZIP installation may require reviewing and
allowing it again.

If Kodi's source listing does not show the repository ZIP, download that exact
repository ZIP from the [download page](https://susanto-dev.github.io/homefx/)
on a phone or computer and transfer it to the TV using a method you trust.
In **Install from zip file**, browse to the transferred file. This is a fallback for the file listing, not a reason to install a different
ZIP or bypass a validation error. Checksums are available on the download page;
see [release and integrity details](https://github.com/susanto-dev/homefx/blob/main/docs/releases.md).

## Optional Development video candidate

For the app owner or invited Development users only. **Updating an existing build?**
Use the [manual update steps](#development-zip-updates). New users can skip
the Preview repository. Review the [ZIP safety steps](#3-install-the-repository-then-homefx-preview)
before enabling Unknown sources.

1. On your phone, open the [download page](https://susanto-dev.github.io/homefx/)
   and find **HomeFX Development Video**. Keep it open. If the section is
   missing, stop.
2. [Check the video ZIP](#check-the-video-zip). On the TV choose **Add-ons →
   Install from zip file → HomeFX** and select that exact ZIP in the main folder.
   For a transferred copy, browse to it under **Install from zip file**.
3. Wait for installation, [restart Kodi](#4-restart-kodi-fully) and
   [check the installed video build](#check-the-installed-video-build).
4. **First connection in this video profile?** Follow the
   [Development Video checklist](https://github.com/susanto-dev/homefx/blob/main/docs/development-video.md#smallest-tv-checklist)
   for private storage, consent, login and list selection. The program's account
   does not transfer. Tokens are stored unencrypted in the video profile.
5. **Already connected?** Keep your login and saved lists. Set up
   [one list row](#real-list-widget-mvp-candidate) or
   [check a saved row after restart](https://susanto-dev.github.io/homefx/widgets.html#check-a-saved-row-after-restart).
   The check includes a short result template and needs no history reads.

### Check the video ZIP

Under **Verify the ZIP**, match the full name
`plugin.video.homefx.development-0.1.0-<SHA-256>.zip`. Compare all 64
characters before `.zip` with **ZIP SHA-256** on your phone.
The version can stay at 0.1.0 across different builds.

Matching the name only identifies which file to choose. To check the bytes,
calculate SHA-256 on the downloaded ZIP with a trusted checksum tool. Compare
the entire result with **ZIP SHA-256** and transfer that verified file
to the TV if installing from a local copy. Keep the ZIP and its `.zip.sha256`
file together for future update checks.

**Missing file or mismatch?** Stop before installing. Refresh the page and
reopen the source. If the checksum still differs, keep the existing installation.
Never rename a file to make it match.

### Check the installed video build

On the TV, open **Video add-ons → HomeFX Development Video → Device / build
information (no network)**. Compare **Source version** and all 64 characters
of **Runtime fingerprint** with the reference for the ZIP you installed.

The phone guide shows **Current Development Video download** here when
available. You can also find the values under **Check the installed build**
on [HomeFX downloads](https://susanto-dev.github.io/homefx/).
If you installed an earlier ZIP, use the values you kept for that download.
The page can change while your TV stays on the same build.

The fingerprint covers bundled code and artwork. **ZIP SHA-256** also
covers Trakt app settings. Compare each value with its own label.

On newer builds, also check **Installed runtime files**. Opening this screen
compares the expected files on disk with the fingerprint in the local build record.

- **match** means those files agree with the record. Still compare both TV
  fields with the reference for your ZIP. An older build can also match its record.
- **differ** means the files disagree with the record. Pause setup even if
  the two TV fields match the reference for your ZIP.
- **unavailable** means the comparison could not finish. A file may be
  missing or unreadable, or the platform may lack the required file checks.
  If the line is absent on an older build, record the check as **not run**.

This check skips Trakt settings and extra files. It cannot verify a signature
or tell which code Kodi already loaded.

If any check fails or is unavailable, pause setup. Refresh the download page,
check the full ZIP filename and restart Kodi fully. For an older or mixed
installation, follow the [manual update steps](#development-zip-updates).
If the problem persists, keep your profile and login intact. Report only the
affected field and result. No reset or new login is needed to check a build.

## Optional Development account test

For the owner or invited Development testers only. Use this program for a
specific diagnostic or to disconnect its own profile.
Review the [ZIP safety steps](#3-install-the-repository-then-homefx-preview).
From **Add-ons → Install from zip file → HomeFX → advanced/**, choose the
`script.homefx.development-` ZIP matching the [advanced download page](https://susanto-dev.github.io/homefx/advanced/).
Restart Kodi, then open **Program add-ons → HomeFX Development Test**. Follow
the [diagnostic guide](https://github.com/susanto-dev/homefx/blob/main/docs/development-device-test.md)
or the [post-login checklist](https://github.com/susanto-dev/homefx/blob/main/docs/development-device-test.md#after-successful-authorization-and-refresh)
if already connected. This program cannot open real-list widgets.

## 4. Restart Kodi fully

Do this after installing or updating HomeFX, before the first-use checks.

1. Finish any open dialog. Open Kodi's power menu and choose **Exit** if available.
2. Wait for Kodi to close, then launch it again from the TV's app launcher.
3. If Exit is unavailable or Kodi has not closed, go to the TV's Android/Google TV
   **Settings → Apps → Kodi**. You may need **See all apps** first. Choose
   **Force stop**, confirm, then open Kodi again. Menu wording varies by device.

Pressing the remote's Home button, switching apps or putting the TV to sleep may
leave Kodi running. **Do not choose Clear data or Clear storage** to restart it:
those actions can remove Kodi configuration and other add-ons' data.

## 5. Run the first-use checks

Open **Add-ons → Video add-ons → HomeFX Preview**. Its root menu contains both checks.

The reported Preview storage test passed on 0.17.4, including cleanup. Run the
checks below on a new installation or to investigate a problem. Scroll to see
every field. Development Video has its own separate storage test.

1. Choose **Device readiness**. Record the displayed HomeFX/repository versions and
   the fixed capability results. **Unavailable** or **not installed** is useful
   evidence; do not replace it with a guessed result. This screen makes no network
   request and does not test your account or playback.
2. Return to the HomeFX menu and choose **Test private storage**.
3. Read the confirmation. The test creates temporary synthetic SQLite files in the
   HomeFX profile, checks them and attempts cleanup. It does not read account files
   or log in. You can cancel the prompt; cancellation means the test was **not run**.
4. If you run it, record every fixed result, especially **Temporary cleanup**.
   Scroll through the report and include **Failure stage**. Include
   **Directory check** when available to describe the initial directory setup.
   The expected result is **passed** for private file permissions, SQLite
   commit/rollback and temporary cleanup, with **Overall: passed**.
5. If any result is unavailable, failed, unsupported or not run, report it as shown.
   If cleanup failed, report that explicitly; do not delete unfamiliar profile files
   or assume a partly successful test passed. Do not change permissions or clear
   Kodi data to try to make a result pass.

Safe observations to return:

- The displayed versions and fixed Device readiness capability labels/results.
- **Private file permissions**, **SQLite commit/rollback**, **Temporary cleanup**
  and **Overall**, plus **Failure stage** and **Directory check** where available,
  or that you cancelled and did not run the test.
- Whether installation/update, opening HomeFX, Back and restart worked.
- Approximate first-open and immediate-reopen times, if measured.

**Do not share tokens, client secrets, device codes, profile paths, private lists,
watch history, full Kodi backups or unredacted logs.** No screenshot is required.
A storage pass is not proof that live Trakt, TLS, playback or every Android storage
operation works. See the [detailed TV checklist](https://github.com/susanto-dev/homefx/blob/main/docs/testing-on-tv.md).

## 6. Put a demo list on your existing home screen

The following is an **unverified setup path** for Arctic Zephyr Reloaded 3.0.3 and
Vertical Multi Widget Netflix. The exact skin settings and heading behavior still
need a real-TV check; keep your current layout and other widget sources.

### Choose lists in HomeFX

1. In HomeFX Preview, open **Select demo widget lists**.
2. Select one or two lists and confirm. Cancelling keeps your previous choices.
3. Open **Widget sources** and browse the selected list folders to check them.

This selection controls HomeFX's offered lists. **It does not create a skin row.**

### Assign a row in the skin

1. Open your skin's settings for editing the home menu and its widgets. Find the
   widget source selector for the home-menu item you want to use. Exact labels
   vary; this guide does not assume a tested sequence of Arctic settings screens.
2. Add a row or edit a row you are willing to change. Browse **Video add-ons →
   HomeFX Preview → Widget sources**, then choose the desired demo list folder.
3. If offered, choose the skin's poster/thumbnail presentation. Save the skin change
   and return to the home screen.
4. Repeat for another selected list. You can assign **Continue watching**, **Next
   aired unwatched episodes** and **Upcoming episodes** as separate rows too.
5. Check focus, scrolling, Back and the position you return to. Restart Kodi and
   check that the HomeFX selections and skin rows remain.

These rows contain **demo data**, not your real Trakt lists. Movies and episodes
open information; a show opens its episode folder. All titles use original
placeholder artwork. Upcoming dates do not guarantee playable availability.

A widget heading may not be clickable. To browse the full list, open its folder
inside HomeFX, or assign that folder to a separate skin menu/submenu shortcut if
supported. Do not assume selecting a list in HomeFX also creates this shortcut.

For more detail, see [widget setup](https://github.com/susanto-dev/homefx/blob/main/docs/widget-setup.md).
For real lists, use [Development Video](#optional-development-video-candidate).

## 7. Update or uninstall

### Development ZIP updates

**Development Video** uses manual updates. Keep your profile, login and saved lists.

1. Find **HomeFX Development Video** on the [download page](https://susanto-dev.github.io/homefx/)
   and [check the video ZIP](#check-the-video-zip). If the verified ZIP you
   installed has the same digest, [check the installed build](#check-the-installed-video-build)
   and skip to step 4.
2. For a different ZIP, you can [compare both downloads offline](https://github.com/susanto-dev/homefx/blob/main/docs/release-preparation.md#check-a-development-video-update-offline).
   **ZIP bytes** can change while **Runtime files** stay the same. Check
   **Trakt app identity** separately. If it changed, pause and
   [review the profile implications](https://github.com/susanto-dev/homefx/blob/main/docs/development-video.md#limits-updates-and-removal)
   before replacing the build. If the check fails, keep the working installation.
3. For an ordinary update, use **Add-ons → Install from zip file → HomeFX**
   to install the new video ZIP over the existing add-on. [Restart Kodi fully](#4-restart-kodi-fully)
   and [check the installed build](#check-the-installed-video-build).
4. If you have a saved row, [check it after restart](https://susanto-dev.github.io/homefx/widgets.html#check-a-saved-row-after-restart).
   If setup returns unexpectedly, [check local status](https://susanto-dev.github.io/homefx/widgets.html#check-the-local-connection).
   Do not uninstall, clear storage or reconnect to troubleshoot.

The **diagnostics program** uses a separate manual ZIP in the
[advanced folder](https://susanto-dev.github.io/homefx/advanced/).
Match its full filename and restart Kodi after installation.

### Preview repository updates

The repository installer and Preview video add-on have independent versions.
Keep **HomeFX Preview Repository** installed and enabled. A new Preview release
normally needs only a video update.

Automatic updates are not an immediate push from the download site. Kodi 21.2's
[default repository recheck interval is 24 hours](https://github.com/xbmc/xbmc/blob/d1a1d48c3cb3722d39264ffdd8132f755ffecd27/xbmc/addons/Repository.cpp#L184).
The interval is not a promise that an update will install within 24 hours: Kodi must
be running, the repository must be reachable, and update settings/rules must allow it.

If an expected update has not appeared:

1. Confirm **HomeFX Preview Repository** is installed and enabled under **My add-ons
   → Add-on repository**.
2. Check **Settings → System → Add-ons → Updates**. Choose **Install updates
   automatically** if that is your preferred policy; a notification-only setting
   requires you to install the offered update yourself.
3. Open **My add-ons → Video add-ons → HomeFX Preview** and check its **Auto-update**
   control. Keep it enabled if you want automatic updates.
4. In Kodi's add-on browser, choose **Check for updates** and wait for the refresh.
   Menu locations and labels may differ in your skin. This requests a refresh;
   it is not proof that installation completed.
5. Open HomeFX Preview's **Versions** or **Update** screen. Choose the latest
   published version explicitly labelled **HomeFX Preview Repository**. Review any
   confirmation, wait for completion, fully restart Kodi, then confirm the installed
   version in **Device readiness**. Recheck saved widget rows.

A manual video-ZIP install can leave Kodi without a repository origin for that
installation; Kodi also maintains update pin rules. This follows Kodi's
[ZIP installation path](https://github.com/xbmc/xbmc/blob/d1a1d48c3cb3722d39264ffdd8132f755ffecd27/xbmc/addons/AddonInstaller.cpp#L409)
and [origin/update-rule handling](https://github.com/xbmc/xbmc/blob/d1a1d48c3cb3722d39264ffdd8132f755ffecd27/xbmc/addons/AddonInstaller.cpp#L823),
not an inspection of your TV's database. Selecting the latest version from the
HomeFX repository is the supported recovery path to try; do not assume the manual
ZIP has preserved the previous repository association. Record the version/source
shown, whether refresh found an update, and whether installation succeeded. Actual
automatic update behavior still needs a later repository-delivered release to test.

If the HomeFX repository version is absent after refresh, stop and report the fixed
error category or missing entry. Do not broaden trust to every repository, edit
Kodi's add-on database, uninstall unrelated add-ons, or clear Kodi data to force it.
Do not choose an arbitrary older ZIP: retained archives do not establish safe
rollback of every stored-data format. If a new repository installer is advertised,
follow that release's instructions.

### Removal

For a connected Development add-on, disconnect in that add-on first if you want
to remove its local credentials. Revoke app access in Trakt separately if needed.
Each Development profile is independent.

To remove HomeFX, first remove any HomeFX widget/menu shortcuts you no longer want.
Open its add-on information screen and choose **Uninstall**. Review Kodi's question
about removing related data/settings before answering. If you no longer want the
update source, separately uninstall **HomeFX Preview Repository** under **My add-ons
→ Add-on repository**. Removing only the repository does not remove the video add-on.
Removing the File manager source only removes that saved address.

Uninstalling is not a guarantee of profile-data erasure or remote account revocation.
Keep your skin and unrelated add-ons installed; do not reset Kodi or clear all app
data merely to remove HomeFX.

## 8. If something goes wrong

**The source cannot be opened:** check the exact HTTPS address, TV network connection,
and date/time. Open the HomeFX download page on your phone to help distinguish a
site problem from a TV connection problem. If a certificate or security warning
appears, stop and investigate it; do not disable certificate checking.

**The ZIP is missing or cannot be installed:** match the full filename and
source folder to the download page. Check free storage. If a download was
interrupted, download the same verified file again. If Kodi reports a dependency,
integrity or compatibility error, stop and record the fixed error category.
Do not edit the ZIP or suppress a validation failure.

**The repository is installed but Preview is absent:** use **Install from repository**
and open **HomeFX Preview Repository → Video add-ons**. Confirm you completed the
video add-on installation and that the repository is enabled. A stale listing or
network failure may require refreshing Kodi's add-on listing or reopening Kodi;
record what you observed instead of assuming installation succeeded.

**A widget is missing or empty:** first open the list inside HomeFX. Check both
HomeFX list selection and the skin's row assignment. A filtered or empty local
movie list can legitimately have no titles. Refresh the row or restart Kodi if
needed, and note whether the skin retains stale content. Real lists appear only in
Development Video. If that add-on reports an account or network failure,
resolve it before treating the row as empty.

**A storage check fails or a local edit reports failure:** report the fixed result,
including cleanup, and whether the issue persists after a full restart. Do not
upload databases, change profile permissions blindly or share a full backup.

Use the [TV checklist](https://github.com/susanto-dev/homefx/blob/main/docs/testing-on-tv.md)
for safe observations and [release documentation](https://github.com/susanto-dev/homefx/blob/main/docs/releases.md)
for update/integrity details. Record unsupported or untested behavior as such;
cloud tests and download checks are not device acceptance.

## 9. Screenshots and further reading

Installation screenshots are a future improvement. No original installation
screenshots have been prepared for publication in this guide; private diagnostic
images are not embedded. No third-party walkthrough images or text have been copied.

- [HomeFX download page](https://susanto-dev.github.io/homefx/)
- [Source repository](https://github.com/susanto-dev/homefx)
- [Widget setup](https://github.com/susanto-dev/homefx/blob/main/docs/widget-setup.md)
- [Detailed TV acceptance checklist](https://github.com/susanto-dev/homefx/blob/main/docs/testing-on-tv.md)
- [Trakt setup and privacy gates](https://github.com/susanto-dev/homefx/blob/main/docs/account-setup.md)
- [Packaging, releases and retained versions](https://github.com/susanto-dev/homefx/blob/main/docs/releases.md)


## Real-list widget MVP candidate

In **HomeFX Development Video**, open **Widget folders → Selected lists**
and enter the saved list. In the skin's widget picker, follow that same path
and choose **Use as widget** inside the final list folder. The paged browser is
for browsing titles and would include navigation links in a skin row.
Check focus and Back, then restart Kodi and reopen the saved row. Keep private
list names and history out of any report.

See the [skin setup guide](https://github.com/susanto-dev/homefx/blob/main/docs/widget-setup.md#real-lists-in-development-video)
and [one-row TV checklist](https://github.com/susanto-dev/homefx/blob/main/docs/widget-mvp.md).

# Native Audacity verification

Verified on Windows with the installed Audacity 4.0 build on December 11, 2026.

An eight-second, 48 kHz stereo FLAC test signal was converted using WillTrack's FLAC importer. Audacity opened the resulting `.aup4` project and playback activated both stereo track meters and the output meters. The project was saved using Audacity, closed, and reopened successfully.

After the native save, the embedded sample blocks were compared against a fresh FFmpeg float32 decode of the source FLAC. All 384,000 stereo frames matched exactly; SQLite integrity verification returned `ok`. The interleaved float32 audio SHA-256 was `d28fb7942b4309a010b7d6ca66df2044af199d2411b46b38a3d1013da280a961`.

WillTrack then split that project at four seconds and wrote its `-will.aup4` working copy. Audacity opened the result and displayed two linked stereo song tracks, each with two separate clips: song 1 had its body followed by a two-second fade-out; song 2 had a two-second fade-in followed by its body. Their positions remained on the original eight-second timeline.

The automated suite also passed all 11 tests, covering actual fade samples, first/last-song exceptions, mono/stereo FLAC fidelity, import dialog handoff, source integrity, rollback, repeated saves, and refusal to overwrite existing imports.

This was a synthetic compatibility and playback check; it does not establish that automatic silence detection finds the intended musical boundaries in every recording. Test audio, project databases, logs, and local verification output are excluded from the repository.

## Trim and overlap update

The subsequent mixing update passed 18 automated tests, including success-only automatic detection after import, stereo-aware edge trimming, configurable fades, exact overlap, repeat-save stability, failure rollback, and preferences reloaded by a fresh Python process. A hidden Tkinter startup check loaded the new controls with defaults of trim enabled, -42 dB trim threshold, four-second overlap and two-second fades.

A separate 16-second stereo test FLAC contained near-silence in its first/last half-second and a one-second quiet gap at the midpoint. Detection found the split at eight seconds. Saving trimmed the quiet edges before making fade clips, yielding two approximately seven-second songs. The first occupied output time 0 to 7 seconds; the second occupied approximately 3 to 10 seconds, with a four-second overlap. SQLite integrity returned `ok`. Audacity opened this working copy and displayed both linked stereo tracks, their separate fade/body clips, and the intended overlapping positions. This update intentionally moves output tracks; the earlier original-position test above describes the previous behavior.

## Window placement, output paths and Audacity launcher

The next update passed 26 automated tests. Added checks cover all four off-screen edges, secondary monitors with negative coordinates, disconnected monitors, oversized windows, executable reuse/reselection/cancellation, safe launcher argument handling, custom output saves/resume and original-file protection, and persistence of window, executable and project-path preferences.

A native Tkinter startup check restored a window whose saved position was far beyond the top-left of the display layout and a second oversized window far beyond the bottom-right. Both actual outer rectangles fit completely inside an enumerated monitor work area after restoration. The same check confirmed that **Open in Audacity** follows **Save -will Project** and that the editable destination field exists. Settings writes were mocked during this check to preserve the user's preferences. Executable launching and picker behavior are covered by automated tests; this update did not perform a new end-to-end native executable-picker interaction.

## Source identity, pip installation and green volume sections

The updated suite passed 43 tests. Source checks reject username-tagged and legacy generated filenames and renamed processed outputs identified by database metadata. The selected source field stays unchanged after saves, and opening a source does not read a remembered generated output as input.

A wheel was built and installed with NumPy into a fresh virtual environment. Validation from outside the source checkout confirmed that both modules came from that environment, both requested launcher files were installed, module and script help worked, pip reported no broken requirements, and the PowerShell launcher selected the environment's pythonw interpreter. A hidden Tkinter load/save check using only installed modules confirmed a read-only source field, unchanged source identity, and creation of a saved reduced-volume output. No main Python environment packages or user settings were changed by this validation.

New tests verify the one-second detection scheduling and stale/busy guards, five-second reduced-volume boundaries, exact 10-percent remaining amplitude for a 90-percent reduction, preserved fade ramps, strongest-reduction behavior for intersecting regions, editor add/remove actions and saved preferences/regions. Audacity's native Green clip color index 7 was checked against its public ProjectSceneConfiguration color mapping. This update did not perform an additional native visual check of those green clips.

## Workspace facelift

The facelift passed 55 automated tests, including cursor-anchored zoom math, scrolled click-to-time mapping, yellow/green removal, shortcut focus guards, menu enablement and remembered theme selection. A native Tkinter check exercised both Dark Owl and Light Owl, confirmed the Properties pane was on the right and Notes below the workspace, generated left/middle/right/Shift-left canvas events after zooming and scrolling, and verified menu/shortcut registration and clear-green behavior with no callback errors. Playback and settings writes were mocked during that check. The Dark Owl layout was also inspected visually with a real source waveform; overlapping time labels found during review were corrected using measured label spacing.

## Compact workspace and CLI (0.4.0)

The native review loaded CrazyStuff01.aup4 read-only, detected songs and displayed a full-width waveform above compact Songs/Notes and Properties columns. A real right-click reached the dedicated WinMM device in `playing` mode with no Tk callback errors. Device state confirms playback started; acoustic output was not independently measured. Regression tests cover eight-second hint scheduling, layout bounds, CLI flag/keyword parsing, actual fixture saves, original integrity, timestamp versions, FLAC conversion sequencing and opening the result.

## Song properties and centering (0.5.0)

Native Tk tests exercise Duration changes, adjacent row updates, remaining audio after shortening the final song, title entry through Enter, and actual processed database saves with custom Unicode titles on every fade/body/green section. Tests verify source hashes stay unchanged. Startup placement is checked against the Windows monitor work area and pure cases covering secondary/disconnected monitors and oversized windows.

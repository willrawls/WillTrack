# WillTrack

Windows desktop song splitter for Audacity 4 `.aup4` projects. Creates `Name-<username>.aup4` under `C:\Data\Audacity4\Projects\<username>` (for example, `Projects\willr\Name-willr.aup4`). If the selected output already exists, saves a new timestamped version instead. The original project is opened read-only. Every song gets its own track (a linked stereo pair when the source is stereo). After splitting, near-silence is trimmed from each song's beginning and end, then separate fade clips are created and the tracks are moved to overlap adjacent songs. Defaults are a -42 dB trim threshold, four-second overlap and two-second fades. The first song has no fade-in; the last has no fade-out. A single-song project receives no fades but its quiet edges can still be trimmed. Clip names identify Body, Fade in and Fade out.

## Run

Requires Python 3.11+ with Tkinter. Pip installs NumPy automatically. FLAC conversion additionally requires FFmpeg (`ffmpeg` and `ffprobe`) on PATH; Tkinter and FFmpeg are system prerequisites rather than pip packages.

Install from the public repository:

```powershell
python -m pip install "git+https://github.com/willrawls/WillTrack.git"
# Or install a local checkout:
python -m pip install .
```

PowerShell entry point: `Start-WillTrack.ps1`. It returns the prompt immediately. The regular entry point is `willtrack.py`; `python -m willtrack` also works. Pip installs both launchers into the Python environment's Scripts directory; activate the environment or add that directory to PATH. In a source checkout, use `.\Start-WillTrack.ps1` or `python willtrack.py`. The PowerShell launcher uses its own location and supports `-ProjectPath` without depending on the current directory.

Build distributable wheels with `python -m pip wheel . --no-deps -w dist`. Package metadata explicitly includes only the runtime modules and PowerShell launcher; local projects, audio, user scripts, settings and verification data are excluded.

```powershell
python -m pip install -r requirements.txt
.\Start-WillTrack.ps1
# Or open a project directly:
.\Start-WillTrack.ps1 -ProjectPath 'C:\Data\Audacity4\Projects\Recording.aup4'
# Return the PowerShell prompt immediately, without a console window:
Start-Process pythonw.exe -ArgumentList '"C:\Data\code\local\WillTrack\willtrack.py"'
```

Close the project in Audacity first. Open it in WillTrack; after one second **Detect songs** runs automatically. Review the waveform and song table, then **File → Save processed project**. Left-click the waveform to add yellow splits, or enter seconds, `MM:SS`, or `HH:MM:SS` in Properties → Selected Split. Select a song after the first to move or remove its start split. Lower the silence threshold (more negative) to require quieter gaps; increase the minimum gap to avoid splitting musical pauses. Detection uses peak level in 20 ms windows across all channels; it is not musical song recognition. Continuous DJ mixes need manual split points. Open the saved working project in Audacity after saving.

**Trim near-silence**, **Trim threshold (dB)**, **Overlap (sec)** and **Fade clips (sec)** control the saved mix. Trimming uses the first and last above-threshold sample across all channels so stereo stays aligned. Set overlap to zero for songs placed end-to-end; turn trimming off to retain quiet edges. Source overview and split-table times remain source times. Saved tracks are packed from the original recording start with each next song starting the chosen overlap before the previous song ends. The overlap must be shorter than both adjacent songs. Songs need enough remaining audio for their fade pieces; impossible settings stop the save with an explanation instead of silently shortening durations.

All detection and mixing settings are remembered in `%APPDATA%\WillTrack\settings.json`. Valid edits are saved automatically after a short pause and before processing or closing. Invalid values do not replace the last valid preferences. Settings are outside the repository. Saving again always uses the stored baseline, so trim, movement and fades do not compound.

The **Saves to** field is editable. Enter a full `.aup4` output path; WillTrack remembers it separately for each source project, including across restarts. Reopening the source restores its remembered output path but always reads the original/unprocessed source again. When the selected output already exists, it is preserved and the new save receives a `-YYYYMMDD-hhmmss` suffix before `.aup4`, using local time (for example `Recording-willr-20261211-143012.aup4`). Same-second collisions add `-2`, `-3`, and so on. Subsequent versions replace the previous timestamp suffix instead of accumulating timestamps. The displayed and remembered save path and Open buttons follow the newly saved file. Existing unrelated destination files are not overwritten, and the original project path is protected even after reopening a custom-named working copy.

**File → Open in Audacity** (`Ctrl+Enter`) opens the selected saved output. On first use, or when the remembered executable no longer exists, a file picker asks for the Audacity program `.exe`. Its selection is remembered. Use **File → Choose Audacity program** (`Ctrl+Shift+Enter`) to choose another executable. Canceling leaves the previous selection intact. These actions are enabled when the output file exists and processing is idle.

Window size and monitor choice are remembered. Startup centers the outer window rectangle horizontally and vertically in that monitor's usable work area, including the title bar and borders. Disconnected monitors and negative monitor coordinates are handled. A window larger than the available work area is shrunk to fit when possible. Minimized/maximized states do not replace the last normal placement.

All original sample blocks remain in the working database; only blocks touched by fades are copied. Fade samples are 32-bit float. Existing clip envelopes and track effects are retained. A private state table keeps the baseline metadata so changing split points and saving again does not compound fades. Later opens of the original automatically resume the existing working copy. Saves use SQLite transactions; the first working copy is staged under a temporary filename before publication.

Projects with recovery data or SQLite sidecars are refused until saved and closed in Audacity. Render pitch/speed/tempo stretching before processing. Gap detection measures underlying audio, before envelopes and realtime effects. Existing multitrack arrangements retain their separate source tracks within each song. External Audacity edits to an app-managed working copy are preserved, but disable rebuilding from its prior baseline to prevent overwriting those edits. This version does not merge external edits back into the baseline. Edits to split points are saved when **File → Save processed project** is clicked.

Implementation follows the binary field layout documented by Audacity's `ProjectSerializer.cpp`, `WaveClip.cpp`, and `SqliteSampleBlock.cpp`. Audacity 4.0 removed the scripting pipe, so this app edits closed project databases directly. Native project compatibility should be checked in the installed Audacity build before processing an entire collection.

## FLAC import

**File → Import Flac**, opens a FLAC picker starting in `C:\Data\Audacity4\Flacs`. The selected mono or stereo FLAC is decoded to embedded 32-bit float audio at its original sample rate, saved to `C:\Data\Audacity4\Projects\<name>-import.aup4`, and opened in WillTrack. **Detect songs** runs automatically one second after successful conversion and project loading, just as it does after opening a source project. Conversion/load errors stop that sequence. Review the detected splits before saving the processed mix. The FLAC is preserved. Existing import projects are never overwritten. Processing and later saves use the normal `<username>\<name>-import-<username>.aup4` working copy.

## Checks

```powershell
python -m unittest -v
```

Tests cover binary metadata including Unicode and blobs, gap detection, stereo grouping, actual fade samples, repeated saves, original integrity, rollback, filename handling and refusal of external changes/recovery files.

Local audio, project files, research downloads, logs, and verification artifacts are excluded from Git.

Working-copy suffixes and the user subfolder come from the current Windows username. Every output whose name matches `*-<username>*.*` is routed to the user subfolder, including timestamped versions and matching custom paths. Untagged custom output paths remain editable. Legacy `-will` output paths are recognized and routed to the new username layout. Processed outputs are not accepted as sources, including custom-named files identified by WillTrack metadata.

The read-only **Source project** field always shows the selected unprocessed `.aup4` file and stays unchanged after saving. Username-tagged and legacy `-will` files are rejected as source selections. Renamed/custom processed outputs are rejected using their database metadata. The raw `-import.aup4` created by FLAC conversion is unprocessed source material and remains valid for the import/detect workflow. Generated outputs belong only in **Saves to** and the Audacity Open buttons.

## Green volume sections

Right-click the waveform/split editor to hear the source audio from that point. Preview length uses the Properties → Volume & Preview **Section / preview · sec** setting, and stops at the end of the recording if fewer seconds remain. It plays before WillTrack's volume reductions/fades so you can identify what you are silencing, and does not add or move song splits. A new preview replaces the previous one; changing source, detecting, saving or closing stops it. Preview uses a dedicated Windows WinMM wave-audio device with checked playback state, so no additional pip dependency is needed. Source realtime effects and clip envelopes are not rendered by the preview.

Middle-click the waveform/split editor at a source time to create a separate reduced-volume section beginning there. Defaults are **5 seconds** and **90% reduction** (the audio amplitude becomes 10% of its original value). Change **Duration (sec)** and **Reduction (%)** before creating another section. Both preferences and the sections themselves are remembered per source project between runs. Sections must fit completely inside the source.

Green overlays mark these sections in the editor. Saving adds clip boundaries at their start/end and assigns Audacity's green clip color. They stay on the same song track and combine with any fade already covering that time; intersecting a fade does not restart its ramp. If multiple reduced-volume sections overlap, the strongest reduction applies rather than multiplying reductions. Shift-left-click a yellow line or green section to remove it. **Edit → Clear green sections** (`Ctrl+Shift+G`) removes all green sections. Source-time annotations remain correct when output songs are trimmed and moved to overlap.

## Workspace, themes and shortcuts

The split editor spans the window above the Songs/Notes column and compact Properties grid. Properties groups Project paths, Song Detection, Trim & Transitions, Volume & Preview, Selected Split and Appearance. Feedback, instructions and errors appear in the taller, scrollable Notes area beneath Songs. Drag the pane dividers to resize the editor and lower columns. Properties use a smaller font, narrow rows and eight-second hover explanations, including full file paths. Dark Owl is the default; choose Light Owl from Properties → Appearance or View → Theme. Theme selection is remembered.

Mouse actions use source time at every zoom level: left-click adds a yellow song split; middle-click adds a green reduced-volume section; right-click previews the configured number of seconds; Shift-left-click removes a nearby yellow split or green section. Ctrl+mouse wheel or Ctrl+plus/minus zooms horizontally around the cursor (or view center for keyboard/menu zoom). Use the horizontal scrollbar or unmodified wheel to pan. Ctrl+0 fits the recording again.

| Action | Shortcut |
| --- | --- |
| Import project / Import Flac | Ctrl+O / Ctrl+I |
| Save processed project | Ctrl+S |
| Open in Audacity / Choose program | Ctrl+Enter / Ctrl+Shift+Enter |
| Detect songs | Ctrl+D |
| Add split at property time / Move selected start | Ctrl+B / Ctrl+M |
| Remove selected song start | Delete (outside text fields) |
| Clear green sections | Ctrl+Shift+G |
| Stop preview | Esc |
| Zoom in / out / fit | Ctrl++ / Ctrl+- / Ctrl+0 |
| Documentation | F1 |

## Toolbar and built-in help

The two-row toolbar groups import/save actions, song detection and editing, preview stop, zoom and fitting. Buttons share menu availability rules; hover for descriptions and shortcuts. Shift-click Open in Audacity to choose the executable again.

Help → Documentation (F1) opens an offline guide at its Contents page, with topics for getting started, yellow song boundaries, secondary green/fade splits, properties/output protection and controls. Help → About shows the version and author. Both windows follow the current Owl theme.

## Console processing

```powershell
py wtrack.py "C:\Data\Audacity4\Flacs\recording.flac"
py wtrack.py "C:\Data\Audacity4\Projects\recording.aup4" --property "overlap=3" --property "fade_seconds=2" --open
py wtrack.py "recording.aup4" --no-split --output "C:\Data\Audacity4\Projects\custom.aup4"
py wtrack.py --list-properties
```

The CLI imports FLAC when necessary, detects songs unless `--no-split` is set, applies trimming/fades/overlap and saved green sections, then saves a processed project. `--no-split` means one song; it still applies edge trimming and remembered green sections. Defaults come from GUI preferences and use the same remembered output path or username/subfolder naming convention, timestamping existing outputs. `--property` overrides apply only to this invocation. Original sources remain untouched. Relative custom output paths are resolved against the working directory.

`--open` opens the saved result in Audacity; if its executable is unknown, a picker appears and remembers the selection. Processing otherwise runs without a window. With pip installation, use `wtrack` directly. The original syntax is also accepted: `py wtrack.py "input.flac" NoSplit Property "overlap=3" Output "C:\path\result.aup4" Open`. Prefer flags for new scripts. Exit codes: 0 success, 1 processing error, 2 argument error, 130 interrupted. FLAC conversion preserves existing -import projects and reports a conflict if one already exists.

## Selected song duration and title

Select a Songs row, then edit **Duration** or **Title** in **Selected Split**. Enter or leaving the field applies the value. Duration accepts seconds, MM:SS or HH:MM:SS and moves that song’s ending yellow boundary; the next song’s source duration changes too. It cannot consume the next song completely. Shortening the final song creates a remaining song, preserving the entire source. Durations shown are source lengths before trimming and overlap. The timeline and table update together.

Title changes the table and timeline label, plus the track and every fade/body/green clip name in the saved output. Custom titles are remembered per project and source starting boundary, and the CLI uses matching saved titles. Moving a boundary carries the following title with it; removing it retains the left song’s title. Detection regenerates boundaries, so unmatched starts use default Song names. Split edits take effect in the processed project on Save. The original project remains unchanged.

The main window opens centered horizontally and vertically in its monitor’s usable work area, retaining its remembered size. A removed monitor or oversized window is handled by fitting onto an available monitor first.

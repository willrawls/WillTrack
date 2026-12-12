# WillTrack development

- Preserve original Audacity projects and FLAC files. Save processed edits only to the selected working-copy output (default `-<username>.aup4` under `C:\Data\Audacity4\Projects\<username>`), remember the path per source project, and protect the original even when resuming a custom-named output.
- If the selected output already exists, preserve it and save a new `-YYYYMMDD-hhmmss` version. Keep Saves to and Open buttons pointed at the newly saved output.
- Remember normal window size/monitor choice, fit it inside the usable work area and center it horizontally and vertically at startup. Audacity menu actions use the saved executable selection; Ctrl+Shift+Enter prompts for a new executable.
- Trim near-silence at song edges before creating separate fade-in clips after the first song and fade-out clips before the last song. Default fade duration is two seconds and adjacent songs overlap by four seconds. Keep stereo channels linked. Source split times stay fixed; output tracks move to implement the overlap. Mixing and detection settings are user-editable and persist between runs.
- Run `python -m unittest -v` and `git diff --check` after changes.
- Commit and push completed project changes after each prompt. Do not create empty commits for prompts that do not change files. Never force-push or include unrelated changes or local audio/data.
- Before creating a new GitHub repository, ask William whether it should be Public or Private, with Private as the default. This repository is explicitly Public.

- Derive output suffixes from the current Windows username. Route all `*-<username>*.*` outputs into the username subfolder; recognize legacy `-will` outputs and preferences without ever selecting a processed output as source.

- Keep Source project read-only and tied to the original/unprocessed `.aup4` (including raw FLAC imports). Never replace it with a saved output or resume a generated output as source. Reject processed files by filename and database metadata.
- Keep pip packaging and both launchers working: PowerShell uses Start-WillTrack.ps1; the regular entry point is willtrack.py. Preserve the detached PowerShell launch behavior and avoid hardcoded checkout paths.

- After successful source open or FLAC import/load, wait one second before detecting songs. Cancel stale detection timers when changing source or starting another processing action.
- Middle-click marks a remembered source-time volume section: default five seconds, 90 percent amplitude reduction. Preserve fade ramps across new boundaries, use green clips (Audacity color index 7), and retain removal controls.
- Right-click uses a dedicated Windows WinMM wave-audio device with checked playback state and previews original source audio for the configured right-click duration without editing song splits. Stop and clean up preview audio on replacement, source changes and shutdown.

- Keep a full-width split editor above a lower Songs/Notes column and compact categorized Properties pane. Use small property fonts, dense rows, eight-second tooltips and menu actions with visible shortcuts. Dark Owl is the default; remember the Light Owl/Dark Owl choice.
- Mouse mapping: left adds yellow, middle adds green, right previews, Shift-left removes yellow/green. Keep hit testing aligned with horizontal zoom/pan; Ctrl+wheel and Ctrl+plus/minus zoom, Ctrl+0 fits.

- Maintain wtrack.py as the separate console entry point. Accept conventional flags and legacy NoSplit / Property X=Y / Output path / Open syntax. Reuse GUI preferences, safe source validation and output naming/versioning. CLI property overrides are per-run and must not silently change saved GUI preferences.

- Selected Split includes editable Duration and Title. Enter/focus-out applies them. Duration moves the ending yellow boundary and adjusts the next source row; shortening the final row creates a remaining song. Titles follow source start boundaries and name the saved track and all fade/body/green clips. Keep source files unchanged.

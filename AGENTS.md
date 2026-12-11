# WillTrack development

- Preserve original Audacity projects and FLAC files. Save processed edits only to the selected working-copy output (default `-<username>.aup4` under `C:\Data\Audacity4\Projects\<username>`), remember the path per source project, and protect the original even when resuming a custom-named output.
- If the selected output already exists, preserve it and save a new `-YYYYMMDD-hhmmss` version. Keep Saves to and Open buttons pointed at the newly saved output.
- Remember normal window bounds and fit the entire startup window inside a monitor's usable work area. Both Audacity Open buttons use the saved executable selection; Shift-click prompts for a new executable.
- Trim near-silence at song edges before creating separate fade-in clips after the first song and fade-out clips before the last song. Default fade duration is two seconds and adjacent songs overlap by four seconds. Keep stereo channels linked. Source split times stay fixed; output tracks move to implement the overlap. Mixing and detection settings are user-editable and persist between runs.
- Run `python -m unittest -v` and `git diff --check` after changes.
- Commit and push completed project changes after each prompt. Do not create empty commits for prompts that do not change files. Never force-push or include unrelated changes or local audio/data.
- Before creating a new GitHub repository, ask William whether it should be Public or Private, with Private as the default. This repository is explicitly Public.

- Derive output suffixes from the current Windows username. Route all `*-<username>*.*` outputs into the username subfolder; retain read compatibility with legacy `-will` projects and preferences.

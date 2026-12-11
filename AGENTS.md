# WillTrack development

- Preserve original Audacity projects and FLAC files. Save processed edits only to the corresponding `-will.aup4` working copy.
- Trim near-silence at song edges before creating separate fade-in clips after the first song and fade-out clips before the last song. Default fade duration is two seconds and adjacent songs overlap by four seconds. Keep stereo channels linked. Source split times stay fixed; output tracks move to implement the overlap. Mixing and detection settings are user-editable and persist between runs.
- Run `python -m unittest -v` and `git diff --check` after changes.
- Commit and push completed project changes after each prompt. Do not create empty commits for prompts that do not change files. Never force-push or include unrelated changes or local audio/data.
- Before creating a new GitHub repository, ask William whether it should be Public or Private, with Private as the default. This repository is explicitly Public.

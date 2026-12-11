# WillTrack

Windows desktop song splitter for Audacity 4 `.aup4` projects. Creates `Name-will.aup4` beside the original and continues saving to that same working copy. The original project is opened read-only. Every song gets its own track (a linked stereo pair when the source is stereo), retaining its original timeline position. Every song after the first has its first two seconds split into a separate fade-in clip. Every song before the last has its last two seconds split into a separate fade-out clip. The first opening and final ending are unchanged. A single-song project receives no fades. Clip names identify Body, Fade in and Fade out. Songs must be long enough for the requested separate two-second pieces (four seconds for an interior song); adjust split points if a song is too short.

## Run

Requires Python 3.11+ with Tkinter and NumPy. FLAC conversion additionally requires FFmpeg (`ffmpeg` and `ffprobe`) on PATH.

```powershell
python -m pip install -r requirements.txt
.\Start-WillTrack.ps1
# Or open a project directly:
.\Start-WillTrack.ps1 -ProjectPath 'C:\Data\Audacity4\Projects\Recording.aup4'
```

Close the project in Audacity first. Open it in WillTrack, choose **Detect songs**, review the waveform and song table, then **Save -will project**. Click the waveform to add splits or enter seconds, `MM:SS`, or `HH:MM:SS`. Select a song after the first to move or remove its start split. Lower the silence threshold (more negative) to require quieter gaps; increase the minimum gap to avoid splitting musical pauses. Detection uses peak level in 20 ms windows across all channels; it is not musical song recognition. Continuous DJ mixes need manual split points. Open the saved working project in Audacity after saving.

All original sample blocks remain in the working database; only blocks touched by fades are copied. Fade samples are 32-bit float. Existing clip envelopes and track effects are retained. A private state table keeps the baseline metadata so changing split points and saving again does not compound fades. Later opens of the original automatically resume the existing working copy. Saves use SQLite transactions; the first working copy is staged under a temporary filename before publication.

Projects with recovery data or SQLite sidecars are refused until saved and closed in Audacity. Render pitch/speed/tempo stretching before processing. Gap detection measures underlying audio, before envelopes and realtime effects. Existing multitrack arrangements retain their separate source tracks within each song. External Audacity edits to an app-managed working copy are preserved, but disable rebuilding from its prior baseline to prevent overwriting those edits. This version does not merge external edits back into the baseline. Edits to split points are saved when **Save -will project** is clicked.

Implementation follows the binary field layout documented by Audacity's `ProjectSerializer.cpp`, `WaveClip.cpp`, and `SqliteSampleBlock.cpp`. Audacity 4.0 removed the scripting pipe, so this app edits closed project databases directly. Native project compatibility should be checked in the installed Audacity build before processing an entire collection.

## FLAC import

**Convert flac to project**, next to **Open project**, opens a FLAC picker starting in `C:\Data\Audacity4\Flacs`. The selected mono or stereo FLAC is decoded to embedded 32-bit float audio at its original sample rate, saved to `C:\Data\Audacity4\Projects\<name>-import.aup4`, and opened in WillTrack. The FLAC is preserved. Existing import projects are never overwritten. Processing and later saves use the normal `<name>-import-will.aup4` working copy.

## Checks

```powershell
python -m unittest -v
```

Tests cover binary metadata including Unicode and blobs, gap detection, stereo grouping, actual fade samples, repeated saves, original integrity, rollback, filename handling and refusal of external changes/recovery files.

Local audio, project files, research downloads, logs, and verification artifacts are excluded from Git.

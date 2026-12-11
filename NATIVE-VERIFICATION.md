# Native Audacity verification

Verified on Windows with the installed Audacity 4.0 build on December 11, 2026.

An eight-second, 48 kHz stereo FLAC test signal was converted using WillTrack's FLAC importer. Audacity opened the resulting `.aup4` project and playback activated both stereo track meters and the output meters. The project was saved using Audacity, closed, and reopened successfully.

After the native save, the embedded sample blocks were compared against a fresh FFmpeg float32 decode of the source FLAC. All 384,000 stereo frames matched exactly; SQLite integrity verification returned `ok`. The interleaved float32 audio SHA-256 was `d28fb7942b4309a010b7d6ca66df2044af199d2411b46b38a3d1013da280a961`.

WillTrack then split that project at four seconds and wrote its `-will.aup4` working copy. Audacity opened the result and displayed two linked stereo song tracks, each with two separate clips: song 1 had its body followed by a two-second fade-out; song 2 had a two-second fade-in followed by its body. Their positions remained on the original eight-second timeline.

The automated suite also passed all 11 tests, covering actual fade samples, first/last-song exceptions, mono/stereo FLAC fidelity, import dialog handoff, source integrity, rollback, repeated saves, and refusal to overwrite existing imports.

This was a synthetic compatibility and playback check; it does not establish that automatic silence detection finds the intended musical boundaries in every recording. Test audio, project databases, logs, and local verification output are excluded from the repository.

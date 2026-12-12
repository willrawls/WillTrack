import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
import wave

import numpy as np
from test_willtrack import fixture
from willtrack import App
from willtrack_engine import Project
from willtrack_preview import PreviewPlayer, create_preview, preview_samples


class PreviewTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.source = Path(self.temp.name)/'Source.aup4'
        fixture(self.source)
        routing = patch('willtrack_paths.PROJECT_DIRECTORY',Path(self.temp.name)/'Projects')
        routing.start()
        self.addCleanup(routing.stop)

    def test_original_stereo_audio_and_requested_duration_after_save(self):
        before = hashlib.sha256(self.source.read_bytes()).hexdigest()
        project = Project(self.source,resume=False)
        project.save([],duck_regions=[dict(start=1.,end=6.,reduction=90.)])
        rate,audio = preview_samples(project,1.,3.)
        self.assertEqual(rate,8000)
        self.assertEqual(audio.shape,(24000,2))
        np.testing.assert_allclose(audio[:,0],.5)
        np.testing.assert_allclose(audio[:,1],.25)
        self.assertEqual(hashlib.sha256(self.source.read_bytes()).hexdigest(),before)

    def test_end_clamp_wav_header_and_invalid_input(self):
        project = Project(self.source,resume=False)
        path,duration = create_preview(project,11.,5.)
        self.addCleanup(lambda:path.unlink(missing_ok=True))
        self.assertEqual(duration,1.)
        with wave.open(str(path),'rb') as wav:
            self.assertEqual((wav.getnchannels(),wav.getframerate(),wav.getnframes()),(2,8000,8000))
        for start,duration in ((-1,5),(12,5),(1,0),(1,float('nan'))):
            with self.assertRaises(ValueError):
                preview_samples(project,start,duration)

    def test_player_replaces_previous_audio_and_cleans_files(self):
        first = Path(self.temp.name)/'first.wav'
        second = Path(self.temp.name)/'second.wav'
        first.touch()
        second.touch()
        player = PreviewPlayer()
        with patch.object(player,'_command',side_effect=lambda command:'playing' if command.startswith('status') else '') as play:
            player.play(first)
            player.play(second)
            self.assertFalse(first.exists())
            self.assertTrue(second.exists())
            player.stop()
            self.assertFalse(second.exists())
            self.assertIsNone(player.path)
            self.assertEqual(play.call_args.args,(f'close {player.alias}',))
            self.assertEqual(sum(call.args[0].startswith('play ') for call in play.call_args_list),2)

    def test_playback_failures_report_and_remove_temporary_audio(self):
        path = Path(self.temp.name)/'failed.wav'
        path.touch()
        player = PreviewPlayer()
        with patch.object(player,'_command',side_effect=RuntimeError('No audio device')):
            with self.assertRaisesRegex(RuntimeError,'No audio device'):
                player.play(path)
        self.assertFalse(path.exists())
        self.assertIsNone(player.path)

    def test_stopped_device_is_not_reported_as_playing(self):
        path = Path(self.temp.name)/'stopped.wav'
        path.touch()
        player = PreviewPlayer()
        with patch.object(player,'_command',return_value='stopped'):
            with self.assertRaisesRegex(RuntimeError,'did not enter playback'):
                player.play(path)
        self.assertFalse(path.exists())


class PreviewEditorTests(unittest.TestCase):
    def test_shift_left_click_removes_and_plain_left_click_adds(self):
        app = Mock(busy=False)
        App.add_from_canvas(app,Mock(x=200,state=1))
        app.remove_from_canvas.assert_called_once()
        app.preview_from_canvas.assert_not_called()
        app.add_split.assert_not_called()
        app.time.set.assert_not_called()
        app.preview_from_canvas.reset_mock()
        app.project.start,app.project.end = 0.,20.
        app.canvas.winfo_width.return_value = 1000
        app.canvas.canvasx.side_effect = lambda x:x
        app.zoom = 1.
        App.add_from_canvas(app,Mock(x=200,state=0))
        app.add_split.assert_called_once()
        app.preview_from_canvas.assert_not_called()

    def test_preview_uses_volume_duration_and_schedules_stop(self):
        app = Mock(busy=False)
        app.project.start,app.project.end = 0.,20.
        app.canvas.winfo_width.return_value = 1000
        app.canvas.canvasx.side_effect = lambda x:x
        app.zoom = 1.
        app.duck_seconds.get.return_value = '7'
        app.run.side_effect = lambda job,done:done(job())
        path = Path('preview.wav')
        with patch('willtrack.create_preview',return_value=(path,7.)) as create:
            App.preview_from_canvas(app,Mock(x=250))
        create.assert_called_once_with(app.project,5.,7.)
        app.preview_player.play.assert_called_once_with(path)
        app.root.after.assert_called_once_with(7100,app.stop_preview)


if __name__=='__main__':
    unittest.main()

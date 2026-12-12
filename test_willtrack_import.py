import hashlib
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

import numpy as np
from willtrack_engine import Project, metadata, readonly, samples
from willtrack_format import decode
from willtrack_import import convert_flac
from willtrack_paths import current_username


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'FFmpeg required')
class ImportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        routing = patch('willtrack_paths.PROJECT_DIRECTORY',Path(self.temp.name)/'Projects')
        routing.start()
        self.addCleanup(routing.stop)
        self.folder = Path(self.temp.name)

    def flac(self, channels=2, frames=270001):
        source = self.folder/'音楽 test.flac'
        values = ((np.arange(frames*channels,dtype=np.int32)%30001)-15000).astype('<i2').reshape(-1,channels)
        subprocess.run([shutil.which('ffmpeg'),'-v','error','-f','s16le','-ar','48000','-ac',str(channels),'-i','pipe:0','-c:a','flac',str(source)],input=values.tobytes(),check=True,capture_output=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        return source,values

    def test_mono_and_stereo_audio_roundtrip_with_unicode(self):
        for channels in (1,2):
            with self.subTest(channels=channels):
                source,expected = self.flac(channels)
                before = hashlib.sha256(source.read_bytes()).hexdigest()
                target = convert_flac(source,self.folder/'Projects')
                self.assertEqual(target.name,'音楽 test-import.aup4')
                project = Project(target)
                self.assertAlmostEqual(project.end,len(expected)/48000)
                self.assertEqual(project.destination.name,f'音楽 test-import-{current_username()}.aup4')
                with readonly(target) as c:
                    self.assertEqual(c.execute('PRAGMA integrity_check').fetchone()[0],'ok')
                    tracks = decode(*metadata(c)).find('wavetrack')
                    self.assertEqual(len(tracks),channels)
                    for channel,track in enumerate(tracks):
                        self.assertEqual(track.get('rate'),48000.)
                        sequence = track.find('waveclip')[0].find('sequence')[0]
                        self.assertEqual(len(sequence.find('waveblock')),2)
                        actual = np.concatenate([samples(c,block) for block in sequence.find('waveblock')])
                        np.testing.assert_array_equal(actual,expected[:,channel].astype(np.float32)/32768)
                self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(),before)
                target.unlink()
                source.unlink()

    def test_existing_project_preserved_and_failures_cleaned_up(self):
        source,_ = self.flac(frames=1000)
        projects = self.folder/'Projects'
        target = convert_flac(source,projects)
        before = target.read_bytes()
        with self.assertRaises(FileExistsError):
            convert_flac(source,projects)
        self.assertEqual(target.read_bytes(),before)
        target.unlink()
        def fail(message):
            if 'decoded' in message:
                raise RuntimeError('Simulated conversion interruption')
        with self.assertRaisesRegex(RuntimeError,'interruption'):
            convert_flac(source,projects,progress=fail)
        self.assertEqual(list(projects.iterdir()),[])
        source.write_bytes(b'invalid FLAC')
        with self.assertRaises(ValueError):
            convert_flac(source,projects)
        self.assertEqual(list(projects.iterdir()),[])

    def test_multichannel_rejected(self):
        source,_ = self.flac(channels=3,frames=1000)
        with self.assertRaisesRegex(ValueError,'mono or stereo'):
            convert_flac(source,self.folder/'Projects')


class ButtonTests(unittest.TestCase):
    def test_dialog_defaults_and_success_opens_imported_project(self):
        from willtrack import App
        from willtrack_settings import Settings
        app = Mock()
        app.project_ducks = {}
        app.duck_regions = []
        app.read_settings.return_value = Settings()
        result = Path(r'C:\Data\Audacity4\Projects\song-import.aup4')
        app.run.side_effect = lambda job,done:done(job())
        with patch('willtrack.save_settings'),patch('willtrack.filedialog.askopenfilename',return_value='song.flac') as dialog,patch('willtrack.convert_flac',return_value=result) as converter:
            App.convert_flac(app)
            self.assertEqual(dialog.call_args.kwargs['initialdir'],r'C:\Data\Audacity4\Flacs')
            converter.assert_called_once_with('song.flac',progress=app.progress)
            app.load.assert_called_once_with(result,auto_detect=True)
        app.reset_mock()
        with patch('willtrack.filedialog.askopenfilename',return_value=''),patch('willtrack.convert_flac') as converter:
            App.convert_flac(app)
            converter.assert_not_called()
            app.run.assert_not_called()

    def test_successful_import_load_triggers_detection_but_failed_load_does_not(self):
        from willtrack import App
        app = Mock()
        app.project_ducks = {}
        app.duck_regions = []
        app.project_titles = {}
        app.project_destinations = {}
        project = Mock(cuts=[])
        project.path = Path('song-import.aup4')
        project.destination = Path('song-import-will.aup4')
        app.run.side_effect = lambda job,done:done(job())
        with patch('willtrack.validate_source_project',side_effect=lambda path:Path(path).resolve()), patch('willtrack.Project',return_value=project):
            App.load(app,'song-import.aup4',auto_detect=True)
            app.analyze.assert_not_called()
            app.root.after.assert_called_once_with(1000,app.detect_after_open,project)
            app.busy = False
            App.detect_after_open(app,project)
            app.analyze.assert_called_once_with()
        app.analyze.reset_mock()
        with patch('willtrack.validate_source_project',side_effect=lambda path:Path(path).resolve()), patch('willtrack.Project',side_effect=ValueError('Invalid project')):
            with self.assertRaises(ValueError):
                App.load(app,'bad.aup4',auto_detect=True)
        app.analyze.assert_not_called()

    def test_failed_conversion_does_not_open_or_detect(self):
        from willtrack import App
        from willtrack_settings import Settings
        app = Mock()
        app.project_ducks = {}
        app.duck_regions = []
        app.read_settings.return_value = Settings()
        app.run.side_effect = lambda job,done:done(job())
        with patch('willtrack.save_settings'),patch('willtrack.filedialog.askopenfilename',return_value='bad.flac'),patch('willtrack.convert_flac',side_effect=ValueError('Bad FLAC')):
            with self.assertRaises(ValueError):
                App.convert_flac(app)
        app.load.assert_not_called()
        app.analyze.assert_not_called()


if __name__=='__main__':
    unittest.main()

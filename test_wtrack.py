import hashlib
from io import StringIO
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from test_willtrack import fixture
from willtrack_settings import Settings
from wtrack import main, normalize_arguments, override_settings, parser, process


class CommandTests(unittest.TestCase):
    def test_keyword_and_flag_syntax_agree_and_preserve_values(self):
        classic = ['source.flac','NoSplit','Property','overlap=2','Output','Open','Open']
        expected = ['source.flac','--no-split','--property','overlap=2','--output','Open','--open']
        self.assertEqual(normalize_arguments(classic),expected)
        args = parser().parse_args(normalize_arguments(classic))
        self.assertTrue(args.no_split)
        self.assertTrue(args.open)
        self.assertEqual(args.output,Path('Open'))

    def test_typed_properties_reject_invalid_values_and_internal_state(self):
        original = Settings()
        result = override_settings(original,['Overlap=2.5','TrimSilence=false','Minimum_song=4'])
        self.assertEqual(result.overlap,2.5)
        self.assertFalse(result.trim_silence)
        self.assertEqual(original.overlap,4.)
        for assignment in ['unknown=3','project_destinations={}','','overlap=nan','gap=-2','trim_silence=maybe','fade_seconds=no']:
            with self.subTest(assignment=assignment),self.assertRaises(ValueError):
                override_settings(original,[assignment])

    def test_actual_processing_preserves_source_versions_output_and_skips_detection(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder)/'original.aup4'
            fixture(source)
            digest = hashlib.sha256(source.read_bytes()).hexdigest()
            args = parser().parse_args([str(source),'--no-split'])
            with patch('willtrack_paths.PROJECT_DIRECTORY',Path(folder)/'Projects'),patch('willtrack_engine.Project.analyze') as analyze:
                first = process(args,Settings(),progress=lambda message:None)
                second = process(args,Settings(),progress=lambda message:None)
            analyze.assert_not_called()
            self.assertTrue(first.is_file())
            self.assertTrue(second.is_file())
            self.assertNotEqual(first,second)
            self.assertEqual(first.parent.parent,Path(folder)/'Projects')
            self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(),digest)

    def test_flac_converts_then_detects_and_uses_explicit_output(self):
        with tempfile.TemporaryDirectory() as folder:
            flac = Path(folder)/'source.flac'
            flac.touch()
            source = Path(folder)/'source-import.aup4'
            fixture(source)
            target = Path(folder)/'custom.aup4'
            args = parser().parse_args([str(flac),'--output',str(target)])
            with patch('wtrack.convert_flac',return_value=source) as convert,patch('willtrack_engine.Project.analyze',return_value=([6.],None,None)) as detect:
                result = process(args,Settings(overlap=1),progress=lambda message:None)
            convert.assert_called_once()
            detect.assert_called_once()
            self.assertEqual(result,target)
            self.assertTrue(result.is_file())

    def test_cli_errors_list_properties_and_open_saved_result(self):
        with patch('sys.stdout',new_callable=StringIO) as output:
            self.assertEqual(main(['--list-properties']),0)
            self.assertIn('trim_silence',output.getvalue())
        with patch('sys.stderr',new_callable=StringIO) as error:
            self.assertEqual(main(['missing.aup4']),1)
            self.assertIn('WillTrack:',error.getvalue())
        with patch('wtrack.load_settings',return_value=Settings()),patch('wtrack.process',return_value=Path('saved.aup4')),patch('wtrack.select_audacity',return_value=Path('Audacity.exe')),patch('wtrack.launch_audacity') as launch,patch('wtrack.save_settings') as save:
            self.assertEqual(main(['source.aup4','--open']),0)
            launch.assert_called_once_with(Path('Audacity.exe'),Path('saved.aup4'))
            save.assert_called_once()


if __name__=='__main__':
    unittest.main()

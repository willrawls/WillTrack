from datetime import datetime
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from test_willtrack import fixture
from willtrack import App
from willtrack_engine import Project, available_destination, metadata, readonly
from willtrack_format import decode
from willtrack_settings import Settings
from willtrack_paths import current_username


class VersionTests(unittest.TestCase):
    def test_existing_saves_preserved_and_same_second_collisions(self):
        with tempfile.TemporaryDirectory() as folder, patch('willtrack_paths.PROJECT_DIRECTORY',Path(folder)/'Projects'):
            source = Path(folder)/'Recording.aup4'
            fixture(source)
            project = Project(source)
            first = project.save([6.])
            before = first.read_bytes()
            with patch('willtrack_engine.datetime') as clock:
                clock.now.return_value = datetime(2026,12,11,14,30,12)
                second = project.save([6.],overlap=1.)
                self.assertEqual(second.name,f'Recording-{current_username()}-20261211-143012.aup4')
                second_bytes = second.read_bytes()
                third = project.save([6.],overlap=2.)
                self.assertEqual(third.name,f'Recording-{current_username()}-20261211-143012-2.aup4')
            self.assertEqual(first.read_bytes(),before)
            self.assertEqual(second.read_bytes(),second_bytes)
            self.assertEqual(project.destination,third)
            self.assertEqual(project.path,third)
            with readonly(third) as c:
                self.assertEqual(len(decode(*metadata(c)).find('wavetrack')),4)
            self.assertEqual(Project(third).destination,third)

    def test_unrelated_output_and_publication_race_are_preserved(self):
        with tempfile.TemporaryDirectory() as folder, patch('willtrack_paths.PROJECT_DIRECTORY',Path(folder)/'Projects'):
            source = Path(folder)/'Original.aup4'
            fixture(source)
            project = Project(source)
            output = Path(folder)/'Mix.aup4'
            output.write_bytes(b'Existing unrelated file')
            project.set_destination(output)
            rename = os.rename
            published = []
            def race(temp,target):
                if not published:
                    Path(target).write_bytes(b'Concurrent output')
                    published.append(Path(target))
                    raise FileExistsError(str(target))
                return rename(temp,target)
            with patch('willtrack_engine.os.rename',side_effect=race):
                result = project.save([6.])
            self.assertNotEqual(result,output)
            self.assertEqual(output.read_bytes(),b'Existing unrelated file')
            self.assertEqual(published[0].read_bytes(),b'Concurrent output')
            self.assertNotEqual(result,published[0])
            self.assertEqual(list(Path(folder).glob('*.tmp')),[])

    def test_save_ui_follows_new_version(self):
        app = Mock(project_key='original.aup4',cuts=[6.])
        app.duck_regions = []
        app.read_settings.return_value = Settings()
        app.project_destinations = {}
        app.project.destination = Path(r'C:\Music\Track-will.aup4')
        result = Path(r'C:\Music\Track-will-20261211-143012.aup4')
        app.project.save.return_value = result
        app.run.side_effect = lambda job,done:done(job())
        with patch('willtrack.save_settings'):
            App.save(app)
        app.destination.set.assert_called_once_with(str(result))
        app.path.set.assert_not_called()
        self.assertEqual(app.project_destinations['original.aup4'],str(result))
        self.assertEqual(app.project_destinations[os.path.normcase(str(result.resolve()))],str(result))

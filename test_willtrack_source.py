import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import Mock, patch

from test_willtrack import fixture
from willtrack import App
from willtrack_engine import Project, validate_source_project
from willtrack_paths import current_username


class SourceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        routing = patch('willtrack_paths.PROJECT_DIRECTORY',self.folder/'Projects')
        routing.start()
        self.addCleanup(routing.stop)
        self.source = self.folder/'Original.aup4'
        fixture(self.source)

    def test_original_and_raw_flac_import_are_valid_sources(self):
        self.assertEqual(validate_source_project(self.source),self.source)
        imported = self.folder/'Recording-import.aup4'
        fixture(imported)
        self.assertEqual(validate_source_project(imported),imported)

    def test_generated_sources_are_rejected_even_after_renaming(self):
        output = Project(self.source,resume=False).save([6.])
        renamed = self.folder/'Renamed.aup4'
        shutil.copyfile(output,renamed)
        for generated in (output,renamed):
            with self.subTest(path=generated):
                with self.assertRaisesRegex(ValueError,'original|processed'):
                    validate_source_project(generated)
        for name in (f'Unknown-{current_username()}.aup4','Unknown-will-20261211-120000.aup4'):
            candidate = self.folder/name
            fixture(candidate)
            with self.assertRaisesRegex(ValueError,'original'):
                validate_source_project(candidate)

    def test_load_never_reads_remembered_output_as_source(self):
        output = self.folder/'Existing output.aup4'
        output.write_bytes(b'This is intentionally not a valid SQLite project')
        app = Mock()
        app.project_ducks = {}
        app.duck_regions = []
        app.project_titles = {}
        app.project_destinations = {os.path.normcase(str(self.source.resolve())):str(output)}
        app.run.side_effect = lambda job,done:done(job())
        App.load(app,self.source)
        self.assertEqual(app.project.path,self.source)
        self.assertEqual(app.project.source_path,self.source)
        self.assertEqual(app.project.destination,output)
        app.path.set.assert_called_once_with(str(self.source.resolve()))
        self.assertEqual(output.read_bytes(),b'This is intentionally not a valid SQLite project')

    def test_bad_source_selection_leaves_source_field_unchanged(self):
        generated = Project(self.source,resume=False).save([6.])
        app = Mock()
        app.project_ducks = {}
        app.duck_regions = []
        app.project_titles = {}
        app.project_destinations = {}
        app.run.side_effect = lambda job,done:done(job())
        with self.assertRaises(ValueError):
            App.load(app,generated)
        app.path.set.assert_not_called()

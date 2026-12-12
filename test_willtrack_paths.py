from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import Mock, patch

from test_willtrack import fixture
from willtrack import App
from willtrack_engine import Project
from willtrack_paths import current_username, route_output, user_project_directory, working_path


class UserPathTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)/'Projects'
        routing = patch('willtrack_paths.PROJECT_DIRECTORY',self.root)
        routing.start()
        self.addCleanup(routing.stop)
        username = patch('willtrack_paths.current_username',return_value='willr')
        username.start()
        self.addCleanup(username.stop)

    def test_source_output_and_timestamp_paths_do_not_duplicate_suffix_or_folder(self):
        self.assertEqual(working_path(self.root/'Album.aup4'),self.root/'willr'/'Album-willr.aup4')
        for name in ('Album-willr.aup4','Album-willr-20261211-160000.aup4','Album-willr-20261211-160000-2.aup4'):
            self.assertEqual(working_path(self.root/name),self.root/'willr'/name)
            self.assertEqual(working_path(self.root/'willr'/name),self.root/'willr'/name)
        self.assertEqual(route_output(self.root/'Elsewhere'/'Album-willr.wav'),self.root/'willr'/'Album-willr.wav')
        self.assertEqual(route_output(self.root/'Elsewhere'/'Custom.aup4'),self.root/'Elsewhere'/'Custom.aup4')

    def test_old_preferences_route_new_layout_without_using_legacy_as_source(self):
        self.root.mkdir()
        source = self.root/'Album.aup4'
        fixture(source)
        project = Project(source)
        created = project.save([6.])
        legacy = self.root/'Album-will.aup4'
        shutil.copyfile(created,legacy)
        created.unlink()
        before = legacy.read_bytes()
        app = Mock()
        app.project_ducks = {}
        app.duck_regions = []
        app.project_titles = {}
        app.project_destinations = {str(source.resolve()).lower():str(legacy)}
        app.run.side_effect = lambda job,done:done(job())
        App.load(app,source)
        self.assertEqual(app.project.path,source)
        self.assertEqual(app.project.destination,self.root/'willr'/'Album-willr.aup4')
        saved = app.project.save([6.])
        self.assertTrue(saved.is_file())
        self.assertEqual(legacy.read_bytes(),before)

    def test_new_saves_from_legacy_timestamp_keep_timestamp_and_origin(self):
        self.root.mkdir()
        source = self.root/'Album.aup4'
        fixture(source)
        project = Project(source)
        saved = project.save([6.])
        legacy = self.root/'Album-will-20261211-160000.aup4'
        shutil.copyfile(saved,legacy)
        loaded = Project(legacy)
        self.assertEqual(loaded.destination,self.root/'willr'/'Album-willr-20261211-160000.aup4')
        self.assertEqual(loaded.origin_path,source)
        with self.assertRaisesRegex(ValueError,'original'):
            loaded.set_destination(source)

    def test_windows_username_is_used_and_path_characters_are_sanitized(self):
        # current_username here is the original function, not the patched module attribute.
        with patch.dict('os.environ',{'USERNAME':'willr'}):
            self.assertEqual(current_username(),'willr')
        with patch.dict('os.environ',{'USERNAME':'person/name'}):
            self.assertEqual(current_username(),'person_name')

from pathlib import Path
import os
import tempfile
import unittest
from unittest.mock import Mock, patch

from test_willtrack import fixture
from willtrack import App
from willtrack_desktop import center_rectangle, fit_rectangle, launch_audacity, select_audacity
from willtrack_engine import Project
from willtrack_paths import current_username, working_path
from willtrack_settings import Settings, load_settings, save_settings


class PlacementTests(unittest.TestCase):
    def test_startup_centers_on_saved_monitor_and_clamps_oversize(self):
        areas = [(-1920,0,0,1040),(0,0,1920,1040)]
        self.assertEqual(center_rectangle([20,30,900,740],areas),[510,150,900,740])
        self.assertEqual(center_rectangle([-1800,10,900,740],areas),[-1410,150,900,740])
        self.assertEqual(center_rectangle([-1800,10,900,740],areas[1:]),[510,150,900,740])
        self.assertEqual(center_rectangle([1900,1000,2500,1500],areas),[0,0,1920,1040])
        self.assertEqual(center_rectangle([0,0,901,741],[(0,40,1920,1040)]),[509,169,901,741])

    def test_native_startup_window_is_centered_in_work_area(self):
        import tkinter as tk
        from willtrack_desktop import restore_window,work_areas
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        expected = center_rectangle([20,30,960,700],work_areas(root))
        actual = restore_window(root,[20,30,960,700])
        for value,wanted in zip(actual,expected):
            self.assertLessEqual(abs(value-wanted),1)

    def test_each_offscreen_edge_is_corrected(self):
        work = [(0,0,1920,1040)]
        for bounds,expected in [([-1,20,900,740],[0,20,900,740]),([20,-1,900,740],[20,0,900,740]),([1100,20,900,740],[1020,20,900,740]),([20,400,900,740],[20,300,900,740])]:
            with self.subTest(bounds=bounds):
                self.assertEqual(fit_rectangle(bounds,work),expected)
        self.assertEqual(fit_rectangle([20,30,900,740],work),[20,30,900,740])

    def test_secondary_monitor_removed_monitor_and_oversize(self):
        areas = [(-1920,0,0,1040),(0,0,1920,1040)]
        self.assertEqual(fit_rectangle([-1800,20,900,740],areas),[-1800,20,900,740])
        self.assertEqual(fit_rectangle([-1800,20,900,740],areas[1:]),[0,20,900,740])
        self.assertEqual(fit_rectangle([1900,1000,2500,1500],areas),[0,0,1920,1040])
        # A rectangle across a monitor gap must fit onto a single monitor.
        fitted = fit_rectangle([900,20,500,500],[(0,0,1000,800),(1200,0,2200,800)])
        self.assertEqual(fitted,[1200,20,500,500])


class AudacityTests(unittest.TestCase):
    def test_selection_remembered_shift_reselect_and_cancel(self):
        with tempfile.TemporaryDirectory() as folder, patch('willtrack_paths.PROJECT_DIRECTORY',Path(folder)/'Projects'):
            first,second = Path(folder)/'Audacity.exe',Path(folder)/'Audacity4.exe'
            first.touch()
            second.touch()
            choose = Mock(return_value=str(first))
            self.assertEqual(select_audacity('',choose),first)
            choose.assert_called_once_with()
            choose.reset_mock()
            self.assertEqual(select_audacity(str(first),choose),first)
            choose.assert_not_called()
            choose.return_value = str(second)
            self.assertEqual(select_audacity(str(first),choose,force=True),second)
            choose.assert_called_once_with()
            choose.return_value = ''
            self.assertIsNone(select_audacity(str(first),choose,force=True))
            self.assertIsNone(select_audacity(str(Path(folder)/'missing.exe'),choose))

    def test_launch_uses_argument_list_and_selected_project(self):
        with tempfile.TemporaryDirectory() as folder, patch('willtrack_paths.PROJECT_DIRECTORY',Path(folder)/'Projects'):
            exe = Path(folder)/'Audacity with spaces.exe'
            project = Path(folder)/'My mix.aup4'
            exe.touch()
            project.touch()
            with patch('willtrack_desktop.subprocess.Popen') as launch:
                launch_audacity(exe,project)
                launch.assert_called_once_with([str(exe),str(project.resolve())],cwd=folder)
            project.unlink()
            with patch('willtrack_desktop.subprocess.Popen') as launch:
                with self.assertRaisesRegex(ValueError,'Save the project'):
                    launch_audacity(exe,project)
                launch.assert_not_called()

    def test_shift_handler_and_open_button_remember_executable(self):
        app = Mock(busy=False)
        self.assertEqual(App.shift_open_in_audacity(app,Mock()),'break')
        app.open_in_audacity.assert_called_once_with(force_choose=True)
        with tempfile.TemporaryDirectory() as folder, patch('willtrack_paths.PROJECT_DIRECTORY',Path(folder)/'Projects'):
            exe,project = Path(folder)/'Audacity.exe',Path(folder)/'Mix.aup4'
            exe.touch()
            project.touch()
            app.audacity_executable = ''
            app.project.validate_destination.return_value = project
            app.remember_settings.return_value = True
            with patch('willtrack.filedialog.askopenfilename',return_value=str(exe)) as picker,patch('willtrack.launch_audacity') as launch:
                App.open_in_audacity(app)
                picker.assert_called_once()
                launch.assert_called_once_with(exe,project)
                self.assertEqual(Path(app.audacity_executable),exe)
                app.remember_settings.assert_called_once_with()


class SaveDestinationTests(unittest.TestCase):
    def test_custom_output_resumes_and_never_overwrites_original(self):
        with tempfile.TemporaryDirectory() as folder, patch('willtrack_paths.PROJECT_DIRECTORY',Path(folder)/'Projects'):
            source = Path(folder)/'Original.aup4'
            fixture(source)
            original = source.read_bytes()
            project = Project(source)
            target = Path(folder)/'Other folder'/'Custom mix.aup4'
            project.set_destination(target)
            self.assertEqual(project.save([6.]),target)
            resumed = Project(target)
            self.assertEqual(resumed.destination,target)
            self.assertEqual(resumed.origin_path,source)
            resumed.save([6.],overlap=1.)
            with self.assertRaisesRegex(ValueError,'original'):
                resumed.set_destination(source)
            with self.assertRaises(ValueError):
                resumed.set_destination('relative.aup4')
            self.assertEqual(source.read_bytes(),original)

    def test_remembered_destination_applies_only_to_that_project(self):
        with tempfile.TemporaryDirectory() as folder, patch('willtrack_paths.PROJECT_DIRECTORY',Path(folder)/'Projects'):
            source = Path(folder)/'Original.aup4'
            other = Path(folder)/'Other.aup4'
            fixture(source)
            fixture(other)
            target = Path(folder)/'Custom.aup4'
            project = Project(source)
            project.set_destination(target)
            project.save([6.])
            app = Mock()
            app.project_ducks = {}
            app.duck_regions = []
            app.project_titles = {}
            app.project_destinations = {os.path.normcase(str(source)):str(target)}
            app.run.side_effect = lambda job,done:done(job())
            App.load(app,source)
            self.assertEqual(app.project.path,source)
            self.assertEqual(app.project.destination,target)
            App.load(app,other)
            self.assertEqual(app.project.path,other)
            self.assertEqual(app.project.destination,working_path(other))

    def test_settings_keep_window_launcher_and_project_paths(self):
        with tempfile.TemporaryDirectory() as folder, patch('willtrack_paths.PROJECT_DIRECTORY',Path(folder)/'Projects'):
            path = Path(folder)/'settings.json'
            settings = Settings(audacity_executable=r'C:\Apps\Audacity.exe',window_bounds=[-1500,20,1200,900],project_destinations={'source.aup4':'mix.aup4'})
            save_settings(settings,path)
            self.assertEqual(load_settings(path),settings)

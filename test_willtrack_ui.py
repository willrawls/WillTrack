from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

from willtrack import App
from willtrack_settings import Settings, load_settings, save_settings
from willtrack_ui import event_time, zoom_position


class TimelineTests(unittest.TestCase):
    def test_zoom_preserves_cursor_time_and_clamps_edges(self):
        left = zoom_position(2.,4.,.2,250,1000)
        self.assertAlmostEqual(left+250/4000,.2+250/2000)
        self.assertEqual(zoom_position(4.,1.,.5,500,1000),0.)
        self.assertGreaterEqual(zoom_position(1.,64.,0.,0,1000),0.)

    def test_scrolled_zoomed_time_mapping(self):
        app = Mock(zoom=4.)
        app.project.start,app.project.end = 0.,100.
        app.canvas.winfo_width.return_value = 1000
        app.canvas.canvasx.side_effect = lambda x:x+1000
        self.assertEqual(event_time(app,Mock(x=200)),30.)
        self.assertEqual(event_time(app,Mock(x=1000)),50.)

    def test_shift_left_removes_nearest_yellow_then_green_without_adding(self):
        app = Mock(busy=False,zoom=4.,cuts=[30.],duck_regions=[dict(start=40.,end=45.,reduction=90.)])
        app.project.start,app.project.end = 0.,100.
        app.canvas.winfo_width.return_value = 1000
        app.canvas.canvasx.side_effect = lambda x:x+1000
        App.remove_from_canvas(app,Mock(x=202))
        self.assertEqual(app.cuts,[])
        App.remove_from_canvas(app,Mock(x=650))
        self.assertEqual(app.duck_regions,[])
        app.add_split.assert_not_called()
        app.preview_from_canvas.assert_not_called()

    def test_zoom_actions_and_wheel_direction(self):
        app = Mock(zoom=2.)
        app.canvas.winfo_width.return_value = 1000
        app.canvas.winfo_height.return_value = 300
        app.canvas.xview.return_value = (.2,.7)
        App.zoom_timeline(app,1.25,Mock(x=300))
        self.assertEqual(app.zoom,2.5)
        app.canvas.configure.assert_called_once_with(scrollregion=(0,0,2500.,300))
        app.canvas.xview_moveto.assert_called_once()
        App.zoom_wheel(app,Mock(delta=-120))
        app.zoom_timeline.assert_called_once()
        self.assertEqual(app.zoom_timeline.call_args.args[0],.8)


class WorkspaceTests(unittest.TestCase):
    def test_theme_defaults_and_persistence(self):
        self.assertEqual(Settings().theme,'Dark Owl')
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'settings.json'
            save_settings(Settings(theme='Light Owl'),path)
            self.assertEqual(load_settings(path).theme,'Light Owl')
            with self.assertRaises(ValueError):
                save_settings(Settings(theme='Unknown'),path)

    def test_shortcuts_do_not_delete_splits_while_editing_properties(self):
        app = Mock()
        app.root.focus_get.return_value.winfo_class.return_value = 'TEntry'
        self.assertIsNone(App.keyboard_action(app,'remove',Mock()))
        app.invoke_action.assert_not_called()
        app.root.focus_get.return_value.winfo_class.return_value = 'Treeview'
        self.assertEqual(App.keyboard_action(app,'remove',Mock()),'break')
        app.invoke_action.assert_called_once_with('remove')

    def test_busy_actions_and_output_menu_gates(self):
        app = Mock(busy=True)
        app.action_commands = {'import':(Mock(),'idle'),'save':(Mock(),'project'),'open':(Mock(),'output'),'stop':(Mock(),'always')}
        self.assertFalse(App.action_enabled(app,'import'))
        self.assertFalse(App.action_enabled(app,'save'))
        self.assertTrue(App.action_enabled(app,'stop'))
        app.busy = False
        app.project = None
        self.assertTrue(App.action_enabled(app,'import'))
        self.assertFalse(App.action_enabled(app,'save'))

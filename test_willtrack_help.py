"""Native widget checks for toolbar routing and offline help navigation."""
import tkinter as tk
import unittest
from unittest.mock import Mock, patch

from willtrack import App
from willtrack_help import PAGES, VERSION, show_about, show_documentation
from willtrack_settings import Settings


class HelpWorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.settings = patch('willtrack.load_settings',return_value=Settings())
        self.settings.start()
        self.addCleanup(self.settings.stop)
        self.root = tk.Tk()
        self.root.withdraw()
        self.addCleanup(self.close_root)
        self.app = App(self.root,restore_placement=False)
        self.root.update_idletasks()

    def close_root(self):
        for timer in self.root.tk.call('after','info'):
            self.root.after_cancel(timer)
        self.root.destroy()

    def test_compact_layout_and_eight_second_property_hints(self):
        from unittest.mock import Mock
        from willtrack_ui import ToolTip
        widget = Mock()
        tip = ToolTip(widget,'Relevant help',self.app)
        with patch.object(self.app.root,'after',wraps=self.app.root.after) as after:
            tip.enter()
            after.assert_called_once_with(8000,tip.show)
        self.assertIsNotNone(tip.timer)
        tip.hide()
        self.root.deiconify()
        self.root.geometry('1200x900')
        self.root.update()
        self.root.update_idletasks()
        self.assertGreater(self.app.canvas.winfo_width(),1100)
        self.assertGreater(self.app.property_canvas.winfo_rooty(),self.app.canvas.winfo_rooty()+self.app.canvas.winfo_height())
        self.assertAlmostEqual(self.app.notes.winfo_width(),self.app.table.winfo_width(),delta=3)
        self.assertEqual(self.app.source_entry.cget('style'),'Property.TEntry')
        property_tips = [tip for tip in self.app.tooltips if tip.widget is self.app.source_entry]
        self.assertEqual(property_tips[0].delay,8000)

    def test_toolbar_shares_action_routing_and_busy_state(self):
        button = self.app.toolbar_buttons['import_project']
        command = Mock()
        self.app.action_commands['import_project'] = (command,'idle')
        button.invoke()
        command.assert_called_once_with()
        self.app.busy = True
        self.app.controls()
        self.assertEqual(str(button.cget('state')),'disabled')
        self.assertEqual(str(self.app.toolbar_buttons['help'].cget('state')),'normal')
        button.invoke()
        command.assert_called_once()
        self.assertEqual(str(self.app.toolbar_buttons['save'].cget('state')),'disabled')

    def test_documentation_opens_index_navigates_and_reuses_window(self):
        window = show_documentation(self.app)
        self.assertEqual(window.current_page,'Contents')
        for topic,(title,body) in PAGES.items():
            window.show_page(topic)
            self.assertEqual(window.current_page,topic)
            self.assertEqual(window.article.get('1.0','end-1c'),body)
        self.assertIs(show_documentation(self.app),window)
        self.assertEqual(window.current_page,'Contents')
        self.app.theme.set('Light Owl')
        self.assertEqual(window.article.cget('background'),self.app.palette['panel'])

    def test_help_menu_actions_and_about_version(self):
        self.app.invoke_action('help')
        self.assertTrue(self.app.documentation_window.winfo_exists())
        self.app.invoke_action('about')
        window = self.app.about_window
        self.assertIs(show_about(self.app),window)
        def labels(widget):
            for child in widget.winfo_children():
                if child.winfo_class()=='TLabel':
                    yield child.cget('text')
                yield from labels(child)
        self.assertIn(f'Version {VERSION}  •  By William Rawls',list(labels(window)))
        window.destroy()
        self.assertIsNot(show_about(self.app),window)


if __name__=='__main__':
    unittest.main()

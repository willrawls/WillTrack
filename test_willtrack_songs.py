from pathlib import Path
import hashlib
import os
import tempfile
import tkinter as tk
import unittest
from unittest.mock import Mock, patch

from test_willtrack import fixture
from willtrack import App, clock
from willtrack_engine import Project, metadata, readonly
from willtrack_format import decode
from willtrack_settings import Settings, load_settings, save_settings


class SongPropertyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.source = Path(self.temp.name)/'Original.aup4'
        fixture(self.source)
        self.digest = hashlib.sha256(self.source.read_bytes()).hexdigest()
        for item in (patch('willtrack.load_settings',return_value=Settings()),patch('willtrack.save_settings'),patch('willtrack_paths.PROJECT_DIRECTORY',Path(self.temp.name)/'Projects')):
            item.start()
            self.addCleanup(item.stop)
        self.root = tk.Tk()
        self.root.withdraw()
        self.addCleanup(self.close_root)
        self.app = App(self.root,restore_placement=False)
        self.app.project = Project(self.source,resume=False)
        self.app.project_key = os.path.normcase(str(self.source.resolve()))
        self.app.cuts = [4.,8.]
        self.app.refresh()
        self.app.controls()

    def close_root(self):
        self.app.closing = True
        self.app.stop_preview()
        for timer in self.root.tk.call('after','info'):
            self.root.after_cancel(timer)
        self.root.destroy()

    def select(self,index):
        self.app.table.selection_set(str(index))
        self.app.select_song()

    def test_duration_changes_boundary_following_row_and_timeline(self):
        self.root.deiconify()
        self.root.update()
        self.select(1)
        self.app.song_name.set('Next title')
        self.app.apply_song_title()
        self.select(0)
        self.assertEqual(self.app.song_duration.get(),clock(4.))
        self.app.song_duration.set('00:03')
        self.assertTrue(self.app.apply_song_duration())
        self.assertEqual(self.app.cuts,[3.,8.])
        self.assertEqual(self.app.table.item('0','values')[2:],(clock(3.),clock(3.)))
        self.assertEqual(self.app.table.item('1','values')[1:],(clock(3.),clock(8.),clock(5.)))
        self.assertEqual(self.app.song_title(1),'Next title')
        self.assertTrue(self.app.canvas.find_withtag('song_title'))

    def test_last_song_can_split_off_remainder_without_losing_source(self):
        self.select(2)
        self.app.song_duration.set('2')
        self.assertTrue(self.app.apply_song_duration())
        self.assertEqual(self.app.cuts,[4.,8.,10.])
        self.assertEqual(len(self.app.table.get_children()),4)
        self.assertEqual(self.app.table.item('3','values')[1:],(clock(10.),clock(12.),clock(2.)))
        self.assertEqual(self.app.project.end,12.)

    def test_invalid_duration_and_empty_title_preserve_rows_and_block_save(self):
        for value in ('0','-1','nan','inf','12','bad'):
            self.app.song_duration.set(value)
            self.assertFalse(self.app.apply_song_duration())
            self.assertEqual(self.app.cuts,[4.,8.])
        with patch.object(self.app,'run') as run:
            self.app.save()
            run.assert_not_called()
        self.app.song_name.set('   ')
        self.assertFalse(self.app.apply_song_title())
        self.assertEqual(self.app.song_title(0),'Song 1')

    def test_title_applies_to_tracks_fades_and_green_sections_and_persists(self):
        title = "I don't know you — café"
        self.app.song_name.set(title)
        self.assertTrue(self.app.apply_song_title())
        self.assertIn(title,self.app.table.item('0','values')[0])
        settings = self.app.read_settings()
        path = Path(self.temp.name)/'settings.json'
        save_settings(settings,path)
        self.assertEqual(load_settings(path).project_titles[self.app.project_key]['0.0'],title)
        target = self.app.project.save(self.app.cuts,trim_threshold_db=None,overlap=0,fade_seconds=.5,duck_regions=[dict(start=1.,end=2.,reduction=90.)],song_titles=[self.app.song_title(i) for i in range(3)])
        with readonly(target) as connection:
            tracks = decode(*metadata(connection)).find('wavetrack')
        self.assertTrue(all(title in track.get('name') for track in tracks[:2]))
        clips = tracks[0].find('waveclip')
        self.assertTrue(all(title in clip.get('name') for clip in clips))
        self.assertTrue(any('Fade out' in clip.get('name') for clip in clips))
        self.assertTrue(any('Volume reduced' in clip.get('name') for clip in clips))
        self.assertEqual(hashlib.sha256(self.source.read_bytes()).hexdigest(),self.digest)

    def test_enter_binding_commits_title_and_engine_rejects_invalid_titles(self):
        self.root.deiconify()
        self.root.update()
        self.app.title_entry.focus_force()
        self.root.update()
        self.app.song_name.set('New title')
        self.app.title_entry.event_generate('<Return>')
        self.root.update()
        self.assertEqual(self.app.song_title(0),'New title')
        for titles in (['Only one'],['A','','C'],['A','B\nC','D']):
            with self.assertRaises(ValueError):
                self.app.project.save(self.app.cuts,song_titles=titles)

    def test_gui_save_commits_pending_properties_and_passes_titles_to_engine(self):
        self.app.trim_silence.set(False)
        self.app.fade.set('.5')
        self.app.overlap.set('0')
        self.app.destination.set(str(self.app.project.destination))
        self.app.song_duration.set('3')
        self.app.song_name.set('Pending title')
        with patch.object(self.app,'run',side_effect=lambda job,done:done(job())):
            self.app.save()
        self.assertEqual(self.app.cuts,[3.,8.])
        with readonly(self.app.project.destination) as connection:
            tracks = decode(*metadata(connection)).find('wavetrack')
        self.assertIn('Pending title',tracks[0].get('name'))
        self.assertEqual(self.app.path.get(),'')  # Saving never replaces the source path.
        self.assertEqual(hashlib.sha256(self.source.read_bytes()).hexdigest(),self.digest)

    def test_removing_boundary_retains_left_title_and_drops_right_title(self):
        self.app.song_name.set('Left')
        self.app.apply_song_title()
        self.select(1)
        self.app.song_name.set('Right')
        self.app.apply_song_title()
        self.app.remove_split()
        self.assertEqual(self.app.cuts,[8.])
        self.assertEqual(self.app.song_title(0),'Left')
        self.assertNotIn('4.0',self.app.song_titles)

    def test_invalid_persisted_title_shapes_are_rejected(self):
        for titles in ([],{'source':[]},{'source':{'not a time':'Title'}},{'source':{'0.0':''}}):
            with self.subTest(titles=titles),self.assertRaises(ValueError):
                Settings(project_titles=titles).validate()


if __name__=='__main__':
    unittest.main()

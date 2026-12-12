from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import Mock, patch

import numpy as np
from test_willtrack import fixture
from willtrack import App
from willtrack_engine import Project, clip_info, metadata, readonly, samples
from willtrack_format import decode
from willtrack_settings import Settings, load_settings, save_settings


class VolumeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.source = Path(self.temp.name)/'Source.aup4'
        fixture(self.source)
        routing = patch('willtrack_paths.PROJECT_DIRECTORY',Path(self.temp.name)/'Projects')
        routing.start()
        self.addCleanup(routing.stop)
        # Constant audio makes gain verification exact, including the fixture's gap.
        with closing(sqlite3.connect(self.source)) as c,c:
            for ident,amplitude in [(1,.5),(2,.25)]:
                c.execute('UPDATE sampleblocks SET samples=? WHERE blockid=?',(np.full(96000,amplitude,dtype='<f4').tobytes(),ident))

    def test_five_second_green_clip_has_ten_percent_amplitude(self):
        target = Project(self.source).save([],duck_regions=[dict(start=2.,end=7.,reduction=90.)])
        with readonly(target) as c:
            tracks = decode(*metadata(c)).find('wavetrack')
            for channel,track in enumerate(tracks):
                clips = track.find('waveclip')
                self.assertEqual([clip_info(track,clip)[3:] for clip in clips],[(0.,2.),(2.,7.),(7.,12.)])
                self.assertEqual(clips[1].get('colorindex'),7)
                self.assertIn('Volume reduced',clips[1].get('name'))
                for index,clip in enumerate(clips):
                    seq,rate,offset,start,end = clip_info(track,clip)
                    values = samples(c,seq.find('waveblock')[0])
                    lo,hi = round(start*rate),round(end*rate)
                    expected = (.5 if channel==0 else .25)*(.1 if index==1 else 1.)
                    np.testing.assert_allclose(values[lo:hi],expected,atol=1e-7)

    def test_volume_and_fades_combine_without_restarting_fade(self):
        target = Project(self.source).save([6.],overlap=0,duck_regions=[dict(start=5.,end=8.,reduction=90.)])
        with readonly(target) as c:
            tracks = decode(*metadata(c)).find('wavetrack')
            for track in (tracks[0],tracks[2]):
                for clip in track.find('waveclip'):
                    seq,rate,offset,start,end = clip_info(track,clip)
                    lo,hi = round(clip.get('trimLeft')*rate),96000-round(clip.get('trimRight')*rate)
                    times = np.arange(lo,hi)/rate
                    gain = np.ones(len(times))
                    if 'Fade out' in clip.get('name'):
                        gain = np.clip((6-1/rate-times)/(2-1/rate),0,1)
                    elif 'Fade in' in clip.get('name'):
                        gain = np.clip((times-6)/(2-1/rate),0,1)
                    gain *= np.where((times>=5)&(times<8),.1,1.)
                    np.testing.assert_allclose(samples(c,seq.find('waveblock')[0])[lo:hi],.5*gain,atol=1e-7)

    def test_overlapping_volume_regions_use_strongest_reduction(self):
        target = Project(self.source).save([],duck_regions=[dict(start=2.,end=7.,reduction=90.),dict(start=4.,end=9.,reduction=50.)])
        with readonly(target) as c:
            track = decode(*metadata(c)).find('wavetrack')[0]
            clip = next(clip for clip in track.find('waveclip') if clip_info(track,clip)[3:]==(4.,7.))
            values = samples(c,clip.find('sequence')[0].find('waveblock')[0])
            np.testing.assert_allclose(values[32000:56000],.05,atol=1e-7)
        with self.assertRaises(ValueError):
            Project(self.source).save([],duck_regions=[dict(start=10.,end=15.,reduction=90.)])


class EditorTests(unittest.TestCase):
    def test_middle_click_adds_region_and_shift_left_removes_it(self):
        app = Mock(busy=False,project_key='source.aup4',duck_regions=[],project_ducks={})
        app.project.start,app.project.end = 0.,20.
        app.canvas.winfo_width.return_value = 1000
        app.canvas.canvasx.side_effect = lambda x:x
        app.zoom = 1.
        app.cuts = []
        app.read_settings.return_value = Settings()
        App.add_volume_from_canvas(app,Mock(x=250,state=0))
        self.assertEqual(app.duck_regions,[dict(start=5.,end=10.,reduction=90.)])
        App.remember_volume_sections(app)
        self.assertEqual(app.project_ducks['source.aup4'],app.duck_regions)
        App.remove_from_canvas(app,Mock(x=350,state=1))
        self.assertEqual(app.duck_regions,[])
        App.add_volume_from_canvas(app,Mock(x=900,state=0))
        app.report_error.assert_called_once()
        self.assertEqual(app.duck_regions,[])

    def test_volume_preferences_and_regions_persist(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'settings.json'
            settings = Settings(duck_seconds=7.,duck_reduction=80.,project_ducks={'source':[dict(start=2.,end=9.,reduction=80.)]})
            save_settings(settings,path)
            self.assertEqual(load_settings(path),settings)
            for invalid in (Settings(duck_seconds=0),Settings(duck_reduction=101)):
                with self.assertRaises(ValueError):
                    save_settings(invalid,path)
            self.assertEqual(load_settings(path),settings)

    def test_delayed_detection_ignores_old_project_or_busy_operation(self):
        app = Mock(busy=False)
        project = object()
        app.project = project
        App.detect_after_open(app,object())
        app.analyze.assert_not_called()
        app.busy = True
        App.detect_after_open(app,project)
        app.analyze.assert_not_called()
        app.busy = False
        App.detect_after_open(app,project)
        app.analyze.assert_called_once_with()

from contextlib import closing
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
from test_willtrack import fixture
from willtrack_engine import Project, clip_info, metadata, readonly, samples
from willtrack_format import decode
from willtrack_settings import Settings, load_settings, save_settings


class MixTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        routing = patch('willtrack_paths.PROJECT_DIRECTORY',Path(self.temp.name)/'Projects')
        routing.start()
        self.addCleanup(routing.stop)
        self.source = Path(self.temp.name)/'Music.aup4'
        fixture(self.source)

    def ranges(self,track):
        return [clip_info(track,clip)[3:] for clip in track.find('waveclip')]

    def test_trim_precedes_fades_and_exact_four_second_overlap(self):
        before = hashlib.sha256(self.source.read_bytes()).hexdigest()
        project = Project(self.source)
        dest = project.save([6.])
        with readonly(dest) as c:
            tracks = decode(*metadata(c)).find('wavetrack')
            # The source gap is [5.5,6.5]; fade-out ends at 5.5 and
            # song 2's first audible sample moves from 6.5 to 1.5.
            self.assertEqual(self.ranges(tracks[0]),[(0.,3.5),(3.5,5.5)])
            self.assertEqual(self.ranges(tracks[2]),[(1.5,3.5),(3.5,7.)])
            self.assertEqual(self.ranges(tracks[1]),self.ranges(tracks[0]))
            self.assertEqual(self.ranges(tracks[3]),self.ranges(tracks[2]))
            self.assertEqual(self.ranges(tracks[0])[-1][1]-self.ranges(tracks[2])[0][0],4.)
            for track in (tracks[0],tracks[2]):
                fade = next(clip for clip in track.find('waveclip') if 'Fade' in clip.get('name'))
                seq,rate,offset,start,end = clip_info(track,fade)
                values = samples(c,seq.find('waveblock')[0])
                lo = round(fade.get('trimLeft')*rate)
                hi = len(values)-round(fade.get('trimRight')*rate)
                expected = np.linspace(.5,0,16000) if 'Fade out' in fade.get('name') else np.linspace(0,.5,16000)
                np.testing.assert_allclose(values[lo:hi],expected,atol=1e-7)
        # Save again from the original baseline; timing/fades must not accumulate.
        dest = Project(dest).save([6.])
        with readonly(dest) as c:
            self.assertEqual(self.ranges(decode(*metadata(c)).find('wavetrack')[2]),[(1.5,3.5),(3.5,7.)])
        self.assertEqual(hashlib.sha256(self.source.read_bytes()).hexdigest(),before)

    def test_edges_trim_across_channels_and_threshold_changes(self):
        with closing(sqlite3.connect(self.source)) as c,c:
            for ident,amplitude in [(1,.5),(2,.25)]:
                values = np.full(96000,amplitude,dtype='<f4')
                values[:8000] = .001  # -60 dB, near-silence at default threshold.
                values[-8000:] = .001
                if ident==2:
                    values[4000:8000] = amplitude
                c.execute('UPDATE sampleblocks SET samples=? WHERE blockid=?',(values.tobytes(),ident))
        project = Project(self.source)
        self.assertEqual(project.trim_intervals([(0.,12.)],-42),[(.5,11.)])
        self.assertEqual(project.trim_intervals([(0.,12.)],-70),[(0.,12.)])
        dest = project.save([],overlap=0)
        with readonly(dest) as c:
            # Both channels use the union of audible bounds and move together.
            tracks = decode(*metadata(c)).find('wavetrack')
            self.assertEqual(self.ranges(tracks[0]),[(0.,10.5)])
            self.assertEqual(self.ranges(tracks[1]),[(0.,10.5)])

    def test_custom_overlap_fades_and_silence_failures(self):
        project = Project(self.source)
        dest = project.save([6.],overlap=1.,fade_seconds=1.)
        with readonly(dest) as c:
            tracks = decode(*metadata(c)).find('wavetrack')
            self.assertEqual(self.ranges(tracks[0]),[(0.,4.5),(4.5,5.5)])
            self.assertEqual(self.ranges(tracks[2]),[(4.5,5.5),(5.5,10.)])
        before = dest.read_bytes()
        for options in ({'overlap':6.},{'overlap':float('nan')},{'fade_seconds':0},{'trim_threshold_db':-101}):
            with self.assertRaises(ValueError):
                project.save([6.],**options)
            self.assertEqual(dest.read_bytes(),before)
        with self.assertRaisesRegex(ValueError,'only near-silence'):
            project.save([5.6,6.4],overlap=0,fade_seconds=.1)
        self.assertEqual(dest.read_bytes(),before)


class SettingsTests(unittest.TestCase):
    def test_preferences_survive_fresh_python_process(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'settings.json'
            settings = Settings(threshold_db=-50.,gap=2.,minimum_song=30.,trim_silence=False,trim_threshold_db=-48.,overlap=3.,fade_seconds=1.5)
            save_settings(settings,path)
            self.assertEqual(load_settings(path),settings)
            script = 'import sys,json; from dataclasses import asdict; from willtrack_settings import load_settings; print(json.dumps(asdict(load_settings(sys.argv[1]))))'
            result = subprocess.run([sys.executable,'-c',script,str(path)],capture_output=True,text=True,check=True)
            self.assertEqual(json.loads(result.stdout),json.loads(path.read_text(encoding='utf-8')))
            self.assertEqual(list(Path(folder).glob('*.tmp')),[])

    def test_bad_settings_preserve_previous_valid_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'settings.json'
            save_settings(Settings(),path)
            before = path.read_bytes()
            for settings in (Settings(overlap=-1),Settings(fade_seconds=0),Settings(trim_threshold_db=float('nan')),Settings(gap=0),Settings(minimum_song=0)):
                with self.assertRaises(ValueError):
                    save_settings(settings,path)
                self.assertEqual(path.read_bytes(),before)
            path.write_text('broken json',encoding='utf-8')
            self.assertEqual(load_settings(path),Settings())

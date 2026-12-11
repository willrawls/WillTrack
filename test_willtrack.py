import hashlib
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from willtrack_paths import current_username, user_project_directory

import numpy as np
from willtrack_engine import Project, clip_info, insert_block, metadata, readonly, samples, working_path
from willtrack_format import Attr, Node, decode, encode


def node(tag, **attrs):
    n = Node(tag)
    for key,value in attrs.items():
        n.set(key,value)
    return n


def fixture(path):
    root = node('project',rate=8000.)
    with closing(sqlite3.connect(path)) as c, c:
        c.executescript('''CREATE TABLE project(id INTEGER PRIMARY KEY,dict BLOB,doc BLOB);
        CREATE TABLE autosave(id INTEGER PRIMARY KEY,dict BLOB,doc BLOB);
        CREATE TABLE sampleblocks(blockid INTEGER PRIMARY KEY AUTOINCREMENT,sampleformat INTEGER,summin REAL,summax REAL,sumrms REAL,summary256 BLOB,summary64k BLOB,samples BLOB);''')
        for channel in range(2):
            track = node('wavetrack',name='Stereo',rate=8000.,linked=3 if channel==0 else 0,channel=channel)
            clip = node('waveclip',offset=0.,trimLeft=0.,trimRight=0.,clipStretchRatio=1.,name='Original')
            values = np.full(96000,.5 if channel==0 else .25,dtype=np.float32)
            values[44000:52000] = 0
            ident = insert_block(c,values)
            seq = node('sequence',numsamples=len(values),sampleformat=262159)
            seq.children.append(node('waveblock',start=0,length=len(values),blockid=ident))
            clip.children.extend([seq,node('envelope',numpoints=0)])
            track.children.append(clip)
            root.children.append(track)
        c.execute('INSERT INTO project VALUES (1,?,?)',encode(root))
    return root


class Tests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        routing = patch('willtrack_paths.PROJECT_DIRECTORY',Path(self.temp.name)/'Projects')
        routing.start()
        self.addCleanup(routing.stop)
        self.path = Path(self.temp.name)/'Recording.aup4'
        self.original = fixture(self.path)

    def test_format_roundtrip_unicode_blob_scopes(self):
        self.original.set('name','William — 音楽')
        self.original.children.append((16,'thumbnail',b'\x00\xff\x80'))
        self.assertEqual(decode(*encode(self.original)),self.original)
        # Nested name dictionaries emitted by Audacity's WriteSubTree.
        d,doc = encode(node('project'))
        child_d,child_doc = encode(node('tags',name='music'))
        nested = doc[:-3]+b'\x0d'+child_d+child_doc+b'\x0e'+doc[-3:]
        self.assertEqual(decode(d,nested).find('tags')[0].get('name'),'music')

    def test_detect_fades_stereo_repeat_save_and_original_unchanged(self):
        original_hash = hashlib.sha256(self.path.read_bytes()).hexdigest()
        project = Project(self.path)
        cuts,_,_ = project.analyze(-42, .8,2)
        self.assertEqual(len(cuts),1)
        self.assertAlmostEqual(cuts[0],6,places=2)
        dest = project.save(cuts,trim_threshold_db=None,overlap=0)
        with readonly(dest) as c:
            result = decode(*metadata(c))
            tracks = result.find('wavetrack')
            self.assertEqual(len(tracks),4)
            self.assertEqual([t.get('channel') for t in tracks],[0,1,0,1])
            self.assertEqual([t.get('linked') for t in tracks],[3,0,3,0])
            for i,track in enumerate(tracks):
                clips = track.find('waveclip')
                expected = [(0,4,'Body'),(4,6,'Fade out')] if i<2 else [(6,8,'Fade in'),(8,12,'Body')]
                self.assertEqual(len(clips),2)
                amplitude = .5 if track.get('channel')==0 else .25
                for clip,(left,right,kind) in zip(clips,expected):
                    seq,rate,offset,start,end = clip_info(track,clip)
                    self.assertEqual((start,end),(left,right))
                    self.assertTrue(clip.get('name').endswith(kind))
                    values = samples(c,seq.find('waveblock')[0])
                    original_values = samples(c,self.original.find('wavetrack')[i%2].find('waveclip')[0].find('sequence')[0].find('waveblock')[0])
                    lo,hi = round(start*rate),round(end*rate)
                    times = np.arange(lo,hi)/rate
                    gain = np.ones(hi-lo)
                    if kind=='Fade in':
                        gain = (times-left)/(2-1/rate)
                    elif kind=='Fade out':
                        gain = (right-1/rate-times)/(2-1/rate)
                    np.testing.assert_allclose(values[lo:hi],original_values[lo:hi]*gain,atol=1e-7)
                # The first opening and final ending must retain original audio.
                edge_clip = clips[0] if i<2 else clips[-1]
                edge_values = samples(c,edge_clip.find('sequence')[0].find('waveblock')[0])
                self.assertEqual(edge_values[0 if i<2 else -1],amplitude)
        reopened = Project(self.path)
        self.assertEqual(reopened.path,dest)
        self.assertEqual(reopened.cuts,cuts)
        dest = reopened.save([4.,8.],trim_threshold_db=None,overlap=0)
        dest = reopened.save([4.,8.],trim_threshold_db=None,overlap=0)
        with readonly(dest) as c:
            self.assertEqual(len(decode(*metadata(c)).find('wavetrack')),6)
            self.assertEqual([len(t.find('waveclip')) for t in decode(*metadata(c)).find('wavetrack')],[2]*6)
            self.assertEqual(c.execute('SELECT count(*) FROM willtrack_blocks').fetchone()[0],8)
            self.assertEqual(c.execute('SELECT count(*) FROM sampleblocks').fetchone()[0],10)
        self.assertEqual(hashlib.sha256(self.path.read_bytes()).hexdigest(),original_hash)

    def test_single_song_has_no_splits_or_fades(self):
        dest = Project(self.path).save([],trim_threshold_db=None,overlap=0)
        with readonly(dest) as c:
            tracks = decode(*metadata(c)).find('wavetrack')
            self.assertEqual(len(tracks),2)
            self.assertEqual(c.execute('SELECT count(*) FROM willtrack_blocks').fetchone()[0],0)
            for track in tracks:
                clips = track.find('waveclip')
                self.assertEqual(len(clips),1)
                self.assertEqual(clip_info(track,clips[0])[3:],(0.,12.))
                self.assertEqual(clips[0].find('sequence')[0],self.original.find('wavetrack')[int(track.get('channel'))].find('waveclip')[0].find('sequence')[0])

    def test_interior_song_has_two_exact_fades_and_body(self):
        dest = Project(self.path).save([3.,9.],trim_threshold_db=None,overlap=0)
        with readonly(dest) as c:
            tracks = decode(*metadata(c)).find('wavetrack')
            for track in tracks[2:4]:
                clips = track.find('waveclip')
                self.assertEqual([clip_info(track,clip)[3:] for clip in clips],[(3.,5.),(5.,7.),(7.,9.)])
                self.assertEqual([clip.get('name').rsplit(' — ',1)[-1] for clip in clips],['Fade in','Body','Fade out'])
                amplitude = .5 if track.get('channel')==0 else .25
                for clip in (clips[0],clips[-1]):
                    seq,rate,offset,start,end = clip_info(track,clip)
                    values = samples(c,seq.find('waveblock')[0])
                    lo,hi = round(start*rate),round(end*rate)
                    expected = np.linspace(0,amplitude,hi-lo) if clip==clips[0] else np.linspace(amplitude,0,hi-lo)
                    np.testing.assert_allclose(values[lo:hi],expected,atol=1e-7)
        with self.assertRaisesRegex(ValueError,'too short'):
            Project(self.path).save([5.,7.],trim_threshold_db=None,overlap=0)

    def test_transaction_rollback_on_failure(self):
        project = Project(self.path)
        dest = project.save([6.],trim_threshold_db=None,overlap=0)
        before = dest.read_bytes()
        def fail(message):
            if 'song 2/' in message:
                raise RuntimeError('Simulated failure')
        with self.assertRaises(RuntimeError):
            project.save([4.,8.],progress=fail,trim_threshold_db=None,overlap=0)
        self.assertEqual(dest.read_bytes(),before)

    def test_rejects_invalid_splits_recovery_and_external_changes(self):
        project = Project(self.path)
        for cuts in ([-1.],[13.],[6.,6.],[float('nan')]):
            with self.assertRaises(ValueError):
                project.save(cuts,trim_threshold_db=None,overlap=0)
        Path(str(self.path)+'-wal').touch()
        with self.assertRaises(ValueError):
            Project(self.path)
        Path(str(self.path)+'-wal').unlink()
        dest = project.save([6.],trim_threshold_db=None,overlap=0)
        with closing(sqlite3.connect(dest)) as c, c:
            root = decode(*metadata(c))
            root.set('name','Edited in Audacity')
            c.execute('UPDATE project SET dict=?,doc=?',encode(root))
        with self.assertRaises(ValueError):
            Project(dest)

    def test_working_filename(self):
        self.assertEqual(working_path(self.path).name,f'Recording-{current_username()}.aup4')
        self.assertEqual(working_path(self.path.with_name(f'Recording-{current_username()}.aup4')).name,f'Recording-{current_username()}.aup4')


if __name__=='__main__':
    unittest.main()

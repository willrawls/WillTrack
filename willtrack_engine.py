"""Offline Audacity project editing. Source files are only ever opened read-only."""
from __future__ import annotations
import copy
from contextlib import contextmanager
from datetime import datetime
import hashlib
import math
import os
import re
from pathlib import Path
import shutil
import sqlite3
import uuid

import numpy as np
from willtrack_format import Node, decode, encode
from willtrack_paths import is_user_output, route_output, working_path


def available_destination(path):
    """Preserve an existing output and choose a local-time version name."""
    path = Path(path)
    if not path.exists():
        return path
    stem = re.sub(r'-\d{8}-\d{6}(?:-\d+)?$','',path.stem)
    timestamp = datetime.now().strftime('%Y%m%d-%H%M%S')
    candidate = path.with_name(f'{stem}-{timestamp}{path.suffix}')
    counter = 2
    while candidate.exists():
        candidate = path.with_name(f'{stem}-{timestamp}-{counter}{path.suffix}')
        counter += 1
    return candidate


def ensure_closed(path):
    for suffix in ('-wal', '-shm', '-journal'):
        if Path(str(path)+suffix).exists():
            raise ValueError(f'Close this project in Audacity first: {path.name}')


@contextmanager
def readonly(path):
    ensure_closed(path)
    connection = sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
    try:
        yield connection
    finally:
        connection.close()


def stamp(path):
    s = Path(path).stat()
    return s.st_size, s.st_mtime_ns


def digest(dictionary, document):
    return hashlib.sha256(dictionary+document).hexdigest()


def metadata(connection):
    if connection.execute('SELECT count(*) FROM autosave').fetchone()[0]:
        raise ValueError('This project has unsaved recovery data. Open, save and close it in Audacity first.')
    rows = connection.execute('SELECT dict,doc FROM project').fetchall()
    if len(rows) != 1:
        raise ValueError('Expected one Audacity project document')
    return rows[0]


def has_state(connection):
    return bool(connection.execute("SELECT 1 FROM sqlite_master WHERE name='willtrack_state'").fetchone())


def validate_source_project(path):
    """Only unprocessed Audacity projects can be selected as source material."""
    path = Path(path).resolve()
    if path.suffix.lower()!='.aup4':
        raise ValueError('Choose an original Audacity .aup4 source project')
    if is_user_output(path) or re.search(r'-will(?:-\d{8}-\d{6}(?:-\d+)?)?$',path.stem,re.IGNORECASE):
        raise ValueError('Choose the original source project, not a generated working copy')
    with readonly(path) as connection:
        if has_state(connection) or connection.execute("SELECT 1 FROM sqlite_master WHERE name IN ('willtrack_origin','willtrack_blocks')").fetchone():
            raise ValueError('This file was processed by WillTrack. Choose the original source project')
        metadata(connection)
    return path


def samples(connection, block):
    ident = int(block.get('blockid'))
    if ident <= 0:
        return np.zeros(int(block.get('length', -ident)),dtype=np.float32)
    row = connection.execute('SELECT sampleformat,samples FROM sampleblocks WHERE blockid=?',(ident,)).fetchone()
    if not row:
        raise ValueError(f'Missing audio block {ident}')
    fmt, raw = row
    if fmt == 262159:
        result = np.frombuffer(raw,dtype='<f4')
    elif fmt == 131073:
        result = np.frombuffer(raw,dtype='<i2').astype(np.float32)/32768
    elif fmt == 262145:
        result = np.frombuffer(raw,dtype='<i4').astype(np.float32)/8388608
    else:
        raise ValueError(f'Unsupported sample format {fmt}')
    if not np.isfinite(result).all():
        raise ValueError(f'Non-finite audio samples in block {ident}')
    return result


def clip_info(track, clip):
    rate = float(track.get('rate'))
    sequences = clip.find('sequence')
    if len(sequences) != 1 or rate <= 0:
        raise ValueError('Unsupported channel or sample-rate layout')
    if abs(float(clip.get('clipStretchRatio',1))-1) > 1e-9 or clip.get('centShift',0) != 0:
        raise ValueError('Render pitch/speed changes in Audacity before splitting this project')
    if clip.get('clipStretchToMatchTempo',0) and abs(float(clip.get('clipTempo',120))-float(clip.get('rawAudioTempo',120))) > 1e-9:
        raise ValueError('Render tempo-stretched clips in Audacity before splitting')
    seq = sequences[0]
    offset = float(clip.get('offset',0))
    start = offset+float(clip.get('trimLeft',0))
    end = offset+int(seq.get('numsamples'))/rate-float(clip.get('trimRight',0))
    return seq, rate, offset, start, end


def song_pieces(start, end, index, count, fade_seconds=2.):
    """Actual clip boundaries; only internal song transitions receive fades."""
    fade_in, fade_out = index > 0, index < count-1
    if end-start < fade_seconds*(fade_in+fade_out)-1e-9:
        raise ValueError(f'Song {index+1} is too short for separate {fade_seconds:g}-second fade clips; adjust its splits or fade duration')
    pieces = []
    left, right = start, end
    if fade_in:
        pieces.append((start,start+fade_seconds,'Fade in'))
        left += fade_seconds
    if fade_out:
        right -= fade_seconds
    if right-left > 1e-9:
        pieces.append((left,right,'Body'))
    if fade_out:
        pieces.append((end-fade_seconds,end,'Fade out'))
    return pieces


def make_piece(connection, track, clip, left, right, kind, song, shift=0., *, fade_bounds=None, duck_gain=1., ducked=False, title=None):
    seq,rate,offset,start,end = clip_info(track,clip)
    visible_left,visible_right = max(left,start),min(right,end)
    if visible_right-visible_left < 1/rate:
        return None
    result = copy.deepcopy(clip)
    title = title if title is not None else f'Song {song}'
    result.set('name',f'{song:02d} — {title} — {kind}'+(' — Volume reduced' if ducked else ''))
    if ducked:
        result.set('colorindex',7)  # Audacity 4's Green clip color.
    result.set('trimLeft',max(0.,visible_left-offset))
    result.set('trimRight',max(0.,offset+int(seq.get('numsamples'))/rate-visible_right))
    result.set('offset',offset+shift)
    if kind == 'Body' and duck_gain==1.:
        return result
    new_seq = result.find('sequence')[0]
    for block in new_seq.find('waveblock'):
        block_start = int(block.get('start'))
        length = int(block.get('length',0))
        if not length:
            length = len(samples(connection,block))
        t0,t1 = offset+block_start/rate,offset+(block_start+length)/rate
        if t1 <= visible_left or t0 >= visible_right:
            continue
        values = samples(connection,block).copy()
        times = offset+(block_start+np.arange(len(values)))/rate
        fade_left,fade_right = fade_bounds or (left,right)
        denominator = max(fade_right-fade_left-1/rate,1/rate)
        if kind=='Body':
            gain = np.ones(len(values),dtype=np.float32)
        else:
            gain = (times-fade_left)/denominator if kind == 'Fade in' else (fade_right-1/rate-times)/denominator
        values *= (np.clip(gain,0,1)*duck_gain).astype(np.float32)
        ident = insert_block(connection,values)
        block.set('blockid',ident)
        connection.execute('INSERT INTO willtrack_blocks VALUES (?)',(ident,))
        new_seq.set('sampleformat',262159)
    return result


class Project:
    def __init__(self, path, *, resume=True):
        requested = Path(path).resolve()
        self.source_path = requested
        self.source_stamp = stamp(requested) if requested.exists() else None
        self.destination = working_path(requested)
        # Once the working copy exists, always continue from that copy.
        self.path = self.destination if resume and self.destination.exists() else requested
        if resume and self.path==requested and not is_user_output(requested) and not requested.stem.lower().endswith('-will'):
            legacy = requested.with_name(requested.stem+'-will'+requested.suffix)
            if legacy.exists():
                self.path = legacy
        if resume and self.path!=requested and requested.exists():
            with readonly(requested) as c:
                if has_state(c):
                    self.path = requested  # A custom-named managed copy owns its own saves.
        self.file_stamp = stamp(self.path)
        self.origin_path = None
        with readonly(self.path) as c:
            dictionary, document = metadata(c)
            self.current_digest = digest(dictionary,document)
            if has_state(c):
                self.destination = route_output(self.path)
                d, doc, saved_hash, saved_cuts = c.execute('SELECT base_dict,base_doc,saved_hash,cuts FROM willtrack_state WHERE id=1').fetchone()
                if saved_hash != self.current_digest:
                    raise ValueError('Audacity changed the working copy since WillTrack last saved it. Its edits are preserved; automatic rebuilding is disabled.')
                self.root = decode(d,doc)
                self.cuts = [float(x) for x in saved_cuts.split(',') if x]
                if c.execute("SELECT 1 FROM sqlite_master WHERE name='willtrack_origin'").fetchone():
                    row = c.execute('SELECT source_path FROM willtrack_origin WHERE id=1').fetchone()
                    if row and row[0]:
                        self.origin_path = Path(row[0]).resolve()
                elif self.path.stem.lower().endswith('-will'):
                    self.origin_path = self.path.with_name(self.path.stem[:-5]+self.path.suffix)
            else:
                self.root = decode(dictionary,document)
                self.cuts = []
                if not self.path.stem.lower().endswith('-will') and not is_user_output(self.path):
                    self.origin_path = self.path
        self.base_dict, self.base_doc = encode(self.root)
        self.tracks = self.root.find('wavetrack')
        if not self.tracks:
            raise ValueError('No audio tracks in project')
        self.groups = []
        for track in self.tracks:
            if self.groups and int(self.groups[-1][-1].get('linked',0)) != 0:
                self.groups[-1].append(track)
            else:
                self.groups.append([track])
        if any(len(g)>2 for g in self.groups):
            raise ValueError('Unsupported linked-channel layout')
        infos = [clip_info(t,cl) for t in self.tracks for cl in t.find('waveclip')]
        if not infos:
            raise ValueError('No audio clips in project')
        self.start = min(x[3] for x in infos)
        self.end = max(x[4] for x in infos)

    def validate_destination(self, value):
        path = Path(value).expanduser()
        if not str(value).strip() or not path.is_absolute() or path.suffix.lower()!='.aup4':
            raise ValueError('Enter a full save path ending in .aup4')
        path = path.resolve()
        if self.origin_path is not None and path==self.origin_path:
            raise ValueError('The save path cannot overwrite the original project')
        path = route_output(path)
        if self.origin_path is not None and path==self.origin_path:
            raise ValueError('The save path cannot overwrite the original project')
        return path

    def set_destination(self, value):
        self.destination = self.validate_destination(value)
        return self.destination

    def check(self):
        ensure_closed(self.path)
        if stamp(self.path) != self.file_stamp:
            raise ValueError('Project changed on disk. Reopen it before continuing.')

    def analyze(self, threshold_db=-42., gap=1.0, minimum_song=20., progress=lambda s:None):
        if not (-100 <= threshold_db <= 0 and gap >= .02 and minimum_song > 0):
            raise ValueError('Invalid silence-detection settings')
        self.check()
        step = .02
        levels = np.zeros(math.ceil((self.end-self.start)/step)+1,dtype=np.float32)
        total = sum(len(cl.find('sequence')[0].children) for t in self.tracks for cl in t.find('waveclip'))
        done = 0
        with readonly(self.path) as c:
            for track in self.tracks:
                for clip in track.find('waveclip'):
                    seq, rate, offset, start, end = clip_info(track,clip)
                    for block in seq.find('waveblock'):
                        values = samples(c,block)
                        block_start = int(block.get('start'))
                        lo = max(0,round((start-offset)*rate)-block_start)
                        hi = min(len(values),round((end-offset)*rate)-block_start)
                        # Bin by absolute sample time so stereo/track boundaries align.
                        if hi > lo:
                            first = math.floor((offset+(block_start+lo)/rate-self.start)/step)
                            last = math.floor((offset+(block_start+hi-1)/rate-self.start)/step)
                            edges = np.arange(first,last+2,dtype=np.int64)
                            indices = np.clip(np.ceil((self.start+edges*step-offset)*rate).astype(np.int64)-block_start,lo,hi)
                            indices[0],indices[-1] = lo,hi
                            for j,a,b in zip(range(first,last+1),indices[:-1],indices[1:]):
                                if b>a and 0<=j<len(levels):
                                    levels[j] = max(levels[j],float(np.max(np.abs(values[a:b]))))
                        done += 1
                        if done % 50 == 0:
                            progress(f'Analyzing audio: {done}/{total} blocks')
        self.check()
        quiet = levels < 10**(threshold_db/20)
        changes = np.diff(np.r_[False,quiet,False].astype(np.int8))
        cuts = []
        for a,b in zip(np.flatnonzero(changes==1),np.flatnonzero(changes==-1)):
            midpoint = self.start+(a+b)*step/2
            if (b-a)*step >= gap and midpoint-(cuts[-1] if cuts else self.start)>=minimum_song and self.end-midpoint>=minimum_song:
                cuts.append(midpoint)
        return cuts, levels, step

    def trim_intervals(self, intervals, threshold_db, progress=lambda s:None):
        """Find audible edges across every channel, before creating fade clips."""
        threshold = 10**(threshold_db/20)
        trimmed = []
        with readonly(self.path) as c:
            for index,(left,right) in enumerate(intervals,1):
                progress(f'Trimming near-silence: song {index}/{len(intervals)}')
                first,last = math.inf,-math.inf
                for track in self.tracks:
                    for clip in track.find('waveclip'):
                        seq,rate,offset,start,end = clip_info(track,clip)
                        a,b = max(left,start),min(right,end)
                        if b<=a:
                            continue
                        for block in seq.find('waveblock'):
                            block_start = int(block.get('start'))
                            length = int(block.get('length',0))
                            if length and (offset+(block_start+length)/rate<=a or offset+block_start/rate>=b):
                                continue
                            values = samples(c,block)
                            lo = max(0,math.ceil((a-offset)*rate-1e-7)-block_start)
                            hi = min(len(values),math.ceil((b-offset)*rate-1e-7)-block_start)
                            audible = np.flatnonzero(np.abs(values[lo:hi])>=threshold)
                            if len(audible):
                                first = min(first,offset+(block_start+lo+int(audible[0]))/rate)
                                last = max(last,offset+(block_start+lo+int(audible[-1])+1)/rate)
                if not math.isfinite(first):
                    raise ValueError(f'Song {index} contains only near-silence at {threshold_db:g} dB; adjust the trim threshold or splits')
                trimmed.append((max(left,first),min(right,last)))
        return trimmed

    def save(self, cuts, progress=lambda s:None, *, trim_threshold_db=-42., overlap=4., fade_seconds=2., duck_regions=None, song_titles=None):
        self.check()
        if not math.isfinite(overlap) or overlap<0 or not math.isfinite(fade_seconds) or fade_seconds<=0:
            raise ValueError('Overlap must be non-negative and fade duration must be positive')
        if trim_threshold_db is not None and (not math.isfinite(trim_threshold_db) or not -100<=trim_threshold_db<=0):
            raise ValueError('Trim threshold must be between -100 and 0 dB')
        cuts = sorted(float(x) for x in cuts)
        ducks = []
        for region in duck_regions or []:
            if not isinstance(region,dict) or set(region)!= {'start','end','reduction'}:
                raise ValueError('Invalid volume section')
            a,b,reduction = (float(region[key]) for key in ('start','end','reduction'))
            if not all(math.isfinite(v) for v in (a,b,reduction)) or a<self.start or b>self.end or b<=a or not 0<=reduction<=100:
                raise ValueError('Volume sections must fit inside the source and reduce volume by 0 to 100 percent')
            ducks.append((a,b,reduction))
        if any(not math.isfinite(x) for x in cuts) or any(b-a < .001 for a,b in zip([self.start]+cuts,cuts+[self.end])):
            raise ValueError('Split points must be unique and inside the recording')
        intervals = list(zip([self.start]+cuts,cuts+[self.end]))
        if trim_threshold_db is not None:
            intervals = self.trim_intervals(intervals,trim_threshold_db,progress)
            self.check()
        titles = list(song_titles) if song_titles is not None else [f'Song {i+1}' for i in range(len(intervals))]
        if len(titles)!=len(intervals) or any(not isinstance(title,str) or not title.strip() or '\n' in title or '\r' in title for title in titles):
            raise ValueError('Provide one nonempty, single-line title per song')
        pieces = [song_pieces(a,b,i,len(intervals),fade_seconds) for i,(a,b) in enumerate(intervals)]
        shifts = []
        output_end = None
        previous_duration = None
        for index,(a,b) in enumerate(intervals):
            duration = b-a
            if index and overlap>=min(previous_duration,duration):
                raise ValueError(f'Overlap must be shorter than both adjacent songs (transition {index} to {index+1}); reduce overlap or adjust splits')
            output_start = self.start if output_end is None else output_end-overlap
            shifts.append(output_start-a)
            output_end = output_start+duration
            previous_duration = duration
        requested_destination = self.validate_destination(self.destination)
        destination = available_destination(requested_destination)
        initial = self.path != destination
        temp = destination.with_name(destination.name+'.'+uuid.uuid4().hex+'.tmp') if initial else destination
        try:
            if initial:
                progress('Creating working copy; large projects can take a minute…')
                destination.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(self.path,temp)
                self.check()
            c = sqlite3.connect(temp)
            try:
                c.execute('PRAGMA journal_mode=DELETE')
                c.execute('BEGIN IMMEDIATE')
                # Existing generated edge blocks are disposable; baseline blocks stay intact.
                c.execute('CREATE TABLE IF NOT EXISTS willtrack_blocks (blockid INTEGER PRIMARY KEY)')
                c.execute('DELETE FROM sampleblocks WHERE blockid IN (SELECT blockid FROM willtrack_blocks)')
                c.execute('DELETE FROM willtrack_blocks')
                result = copy.deepcopy(self.root)
                result.children = [n for n in result.children if not isinstance(n,Node) or n.tag not in ('wavetrack','thumbnail')]
                audio = []
                for song,(a,b) in enumerate(intervals,1):
                    progress(f'Applying fades: song {song}/{len(intervals)}')
                    song_tracks = []
                    for group in self.groups:
                        created = []
                        for track in group:
                            new_track = copy.deepcopy(track)
                            new_track.children = [n for n in new_track.children if not isinstance(n,Node) or n.tag!='waveclip']
                            new_track.set('name',f'{song:02d} — {titles[song-1]}')
                            new_track.set('isSelected',0)
                            for left,right,kind in pieces[song-1]:
                                boundaries = sorted({left,right}|{point for a,b,reduction in ducks for point in (a,b) if left<point<right})
                                for a,b in zip(boundaries,boundaries[1:]):
                                    midpoint = (a+b)/2
                                    reductions = [reduction for start,end,reduction in ducks if start<=midpoint<end]
                                    gain = 1-max(reductions)/100 if reductions else 1.
                                    for clip in track.find('waveclip'):
                                        new_clip = make_piece(c,track,clip,a,b,kind,song,shifts[song-1],fade_bounds=(left,right),duck_gain=gain,ducked=bool(reductions),title=titles[song-1])
                                        if new_clip is not None:
                                            new_track.children.append(new_clip)
                            if new_track.find('waveclip'):
                                created.append(new_track)
                        if created:
                            if len(created)!=len(group):
                                raise ValueError('Stereo channels have incompatible clip boundaries')
                            song_tracks.extend(created)
                    if not song_tracks:
                        raise ValueError(f'Song {song} contains no audio; adjust the split points')
                    audio.extend(song_tracks)
                result.children.extend(audio)
                result.set('viewstate_hpos',self.start)
                result.set('sel0',self.start)
                result.set('sel1',self.start)
                dictionary,document = encode(result)
                # Roundtrip before committing anything.
                if decode(dictionary,document)!=result:
                    raise ValueError('Project metadata verification failed')
                c.execute('UPDATE project SET dict=?,doc=?',(dictionary,document))
                c.execute('DELETE FROM autosave')
                c.execute('CREATE TABLE IF NOT EXISTS willtrack_state (id INTEGER PRIMARY KEY,base_dict BLOB,base_doc BLOB,saved_hash TEXT,cuts TEXT)')
                c.execute('INSERT OR REPLACE INTO willtrack_state VALUES (1,?,?,?,?)',(self.base_dict,self.base_doc,digest(dictionary,document),','.join(map(str,cuts))))
                c.execute('CREATE TABLE IF NOT EXISTS willtrack_origin (id INTEGER PRIMARY KEY, source_path TEXT)')
                c.execute('INSERT OR REPLACE INTO willtrack_origin VALUES (1,?)',(str(self.origin_path) if self.origin_path is not None else None,))
                if c.execute('PRAGMA quick_check').fetchone()[0]!='ok':
                    raise ValueError('SQLite verification failed')
                c.commit()
            except BaseException:
                c.rollback()
                raise
            finally:
                c.close()
            if initial:
                self.check()
                # Windows rename refuses to overwrite a destination created concurrently.
                while True:
                    try:
                        os.rename(temp,destination)
                        break
                    except FileExistsError:
                        destination = available_destination(destination)
            self.destination = destination
            self.path = self.destination
            self.file_stamp = stamp(self.path)
            self.current_digest = digest(dictionary,document)
            self.cuts = cuts
            return self.destination
        finally:
            if initial and temp.exists():
                temp.unlink()


def insert_block(connection, values):
    def summary(size):
        padded = np.pad(values,(0,(-len(values))%size)).reshape(-1,size)
        # Audacity pads partial summary frames with zeros.
        return np.column_stack((padded.min(axis=1),padded.max(axis=1),np.sqrt(np.mean(padded.astype(np.float64)**2,axis=1)))).astype('<f4').tobytes()
    result = connection.execute('INSERT INTO sampleblocks (sampleformat,summin,summax,sumrms,summary256,summary64k,samples) VALUES (?,?,?,?,?,?,?)',
        (262159,float(values.min()),float(values.max()),float(np.sqrt(np.mean(values.astype(np.float64)**2))),summary(256),summary(65536),values.astype('<f4').tobytes()))
    return result.lastrowid

"""Stream FLAC audio into a new, self-contained Audacity 4 project."""
import json
from contextlib import closing
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import tempfile

import numpy as np
from willtrack_engine import insert_block
from willtrack_format import Node, encode
from willtrack_paths import PROJECT_DIRECTORY, route_output

FLAC_DIRECTORY = Path(r'C:\Data\Audacity4\Flacs')
BLOCK_SAMPLES = 262144


def node(tag, **attrs):
    result = Node(tag)
    for key,value in attrs.items():
        result.set(key,value)
    return result


def convert_flac(source, destination_directory=PROJECT_DIRECTORY, progress=lambda message:None):
    source = Path(source).resolve(strict=True)
    if source.suffix.lower() != '.flac':
        raise ValueError('Choose a .flac file')
    destination = route_output(Path(destination_directory).resolve()/(source.stem+'-import.aup4'))
    if destination.exists():
        raise FileExistsError(f'{destination.name} already exists. Rename it or choose another FLAC; existing projects are preserved.')
    ffmpeg,ffprobe = shutil.which('ffmpeg'),shutil.which('ffprobe')
    if not ffmpeg or not ffprobe:
        raise ValueError('FLAC conversion requires ffmpeg and ffprobe on PATH')
    flags = {'creationflags':getattr(subprocess,'CREATE_NO_WINDOW',0)}
    probe = subprocess.run([ffprobe,'-v','error','-select_streams','a:0','-show_entries','stream=sample_rate,channels,codec_name','-of','json',str(source)],capture_output=True,**flags)
    if probe.returncode:
        raise ValueError('Cannot read FLAC: '+probe.stderr.decode('utf-8',errors='replace').strip())
    streams = json.loads(probe.stdout).get('streams',[])
    if not streams or streams[0].get('codec_name')!='flac':
        raise ValueError('The selected file does not contain FLAC audio')
    rate,channels = int(streams[0]['sample_rate']),int(streams[0]['channels'])
    if channels not in (1,2) or rate <= 0:
        raise ValueError('Choose a mono or stereo FLAC file')
    original_stamp = source.stat().st_size,source.stat().st_mtime_ns
    destination.parent.mkdir(parents=True,exist_ok=True)
    fd,temporary_name = tempfile.mkstemp(prefix=destination.stem+'-',suffix='.tmp',dir=destination.parent)
    os.close(fd)
    temporary = Path(temporary_name)
    try:
        progress(f'Converting {source.name}…')
        connection = sqlite3.connect(temporary)
        try:
            connection.executescript('''
                PRAGMA page_size=65536;
                PRAGMA application_id=1096107097;
                PRAGMA user_version=67108865;
                CREATE TABLE project(id INTEGER PRIMARY KEY,dict BLOB,doc BLOB);
                CREATE TABLE autosave(id INTEGER PRIMARY KEY,dict BLOB,doc BLOB);
                CREATE TABLE sampleblocks(blockid INTEGER PRIMARY KEY AUTOINCREMENT,sampleformat INTEGER,summin REAL,summax REAL,sumrms REAL,summary256 BLOB,summary64k BLOB,samples BLOB);
                CREATE TABLE project_history(generation INTEGER PRIMARY KEY AUTOINCREMENT,saved_at INTEGER,dict BLOB,doc BLOB);
            ''')
            root = node('project',xmlns='http://audacity.sourceforge.net/xml/',version='2.0.0',audacityversion='4.0.2',rate=float(rate),sel0=0.,sel1=0.,viewstate_hpos=0.,viewstate_zoom=40.,time_signature_tempo=120.,time_signature_upper=4,time_signature_lower=4)
            root.children.append(node('tags'))
            sequences = []
            for channel in range(channels):
                track = node('wavetrack',name=source.stem,rate=float(rate),channel=channel,linked=3 if channels==2 and channel==0 else 0,mute=0,solo=0,gain=1.,pan=0.,sampleformat=262159)
                track.children.append(node('effects',active=1))
                clip = node('waveclip',name=source.stem,offset=0.,trimLeft=0.,trimRight=0.,centShift=0,clipStretchRatio=1.,clipStretchToMatchTempo=0,groupId=-1,colorindex=0,isSelected=0)
                sequence = node('sequence',maxsamples=BLOCK_SAMPLES,sampleformat=262159,effectivesampleformat=262159,numsamples=0)
                sequences.append(sequence)
                clip.children.extend([sequence,node('envelope',numpoints=0)])
                track.children.append(clip)
                root.children.append(track)
            root.children.append(node('effects',active=1))
            total = 0
            # File-backed stderr prevents deadlock if a decoder emits many errors.
            with tempfile.TemporaryFile() as errors:
                process = subprocess.Popen([ffmpeg,'-v','error','-nostdin','-i',str(source),'-map','0:a:0','-f','f32le','-acodec','pcm_f32le','pipe:1'],stdout=subprocess.PIPE,stderr=errors,**flags)
                try:
                    block_bytes = BLOCK_SAMPLES*channels*4
                    while True:
                        raw = bytearray()
                        while len(raw)<block_bytes:
                            part = process.stdout.read(block_bytes-len(raw))
                            if not part:
                                break
                            raw.extend(part)
                        if not raw:
                            break
                        if len(raw)%(channels*4):
                            raise ValueError('Decoder returned an incomplete audio frame')
                        frames = np.frombuffer(raw,dtype='<f4').reshape(-1,channels)
                        if not np.isfinite(frames).all():
                            raise ValueError('FLAC contains non-finite samples')
                        for channel,sequence in enumerate(sequences):
                            ident = insert_block(connection,frames[:,channel])
                            sequence.children.append(node('waveblock',start=total,length=len(frames),blockid=ident))
                        total += len(frames)
                        progress(f'Converting {source.name}: {total/rate:.1f} seconds decoded')
                    if process.wait()!=0:
                        errors.seek(0)
                        raise ValueError('FLAC conversion failed: '+errors.read().decode('utf-8',errors='replace').strip())
                finally:
                    process.stdout.close()
                    if process.poll() is None:
                        process.kill()
                    process.wait()
            if total == 0:
                raise ValueError('FLAC contains no audio')
            for sequence in sequences:
                sequence.set('numsamples',total)
            connection.execute('INSERT INTO project VALUES (1,?,?)',encode(root))
            connection.commit()
            if connection.execute('PRAGMA quick_check').fetchone()[0]!='ok':
                raise ValueError('Imported project failed SQLite verification')
        finally:
            connection.close()
        if (source.stat().st_size,source.stat().st_mtime_ns)!=original_stamp:
            raise ValueError('FLAC changed during conversion; please retry')
        # The staging suffix is .tmp; validate its document before publication.
        from willtrack_format import decode
        with closing(sqlite3.connect(temporary)) as check:
            parsed = decode(*check.execute('SELECT dict,doc FROM project').fetchone())
            if len(parsed.find('wavetrack'))!=channels:
                raise ValueError('Imported project channel verification failed')
        # On Windows rename refuses to replace a destination that appeared meanwhile.
        os.rename(temporary,destination)
        progress(f'Created {destination.name}')
        return destination
    finally:
        if temporary.exists():
            temporary.unlink()

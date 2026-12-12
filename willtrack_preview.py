"""Bounded source-audio previews using Windows' built-in WAV playback."""
import ctypes
import uuid
import math
import os
from pathlib import Path
import tempfile
import wave

import numpy as np
from willtrack_engine import clip_info, readonly, samples, stamp


def preview_samples(project, start, duration):
    source = project.source_path
    if stamp(source)!=project.source_stamp:
        raise ValueError('The source changed on disk. Reopen it before previewing.')
    if not math.isfinite(start) or not math.isfinite(duration) or duration<=0 or not project.start<=start<project.end:
        raise ValueError('Choose a point inside the source and a positive preview duration')
    end = min(project.end,start+duration)
    rate = round(float(project.root.get('rate',48000)))
    if rate<=0:
        raise ValueError('Invalid source playback sample rate')
    count = max(1,math.ceil((end-start)*rate-1e-7))
    mixed = np.zeros((count,2),dtype=np.float32)
    solo = any(track.get('solo',0) for track in project.tracks)
    with readonly(source) as connection:
        for group in project.groups:
            for channel,track in enumerate(group):
                if track.get('mute',0) or (solo and not track.get('solo',0)):
                    continue
                gain = float(track.get('gain',1.))
                pan = float(track.get('pan',0.))
                for clip in track.find('waveclip'):
                    sequence,source_rate,offset,left,right = clip_info(track,clip)
                    left,right = max(left,start),min(right,end)
                    if right<=left:
                        continue
                    first = max(0,math.floor((left-offset)*source_rate))
                    last = min(int(sequence.get('numsamples')),math.ceil((right-offset)*source_rate)+1)
                    segment = np.zeros(last-first,dtype=np.float32)
                    for block in sequence.find('waveblock'):
                        block_start = int(block.get('start'))
                        length = int(block.get('length',0))
                        if length and (block_start>=last or block_start+length<=first):
                            continue
                        values = samples(connection,block)
                        a,b = max(first,block_start),min(last,block_start+len(values))
                        if b>a:
                            segment[a-first:b-first] = values[a-block_start:b-block_start]
                    lo = max(0,math.ceil((left-start)*rate-1e-7))
                    hi = min(count,math.ceil((right-start)*rate-1e-7))
                    positions = (start+np.arange(lo,hi)/rate-offset)*source_rate-first
                    audio = np.interp(positions,np.arange(len(segment)),segment).astype(np.float32)*gain
                    if len(group)==2:
                        mixed[lo:hi,channel] += audio*(1-max(0.,pan) if channel==0 else 1+min(0.,pan))
                    else:
                        mixed[lo:hi,0] += audio*(1-max(0.,pan))
                        mixed[lo:hi,1] += audio*(1+min(0.,pan))
    if stamp(source)!=project.source_stamp:
        raise ValueError('The source changed while preparing the preview. Reopen it first.')
    return rate,mixed


def create_preview(project, start, duration):
    rate,audio = preview_samples(project,start,duration)
    descriptor,name = tempfile.mkstemp(prefix='willtrack-preview-',suffix='.wav')
    os.close(descriptor)
    path = Path(name)
    try:
        with wave.open(str(path),'wb') as stream:
            stream.setnchannels(2)
            stream.setsampwidth(2)
            stream.setframerate(rate)
            stream.writeframes(np.rint(np.clip(audio,-1.,1.)*32767).astype('<i2').tobytes())
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    return path,len(audio)/rate


class PreviewPlayer:
    """Dedicated WinMM wave-audio device with checked playback commands.

    Unlike PlaySound, this owns a playback device and reports device failures
    instead of relying on Windows' shared sound-event playback channel.
    """
    def __init__(self):
        self.path = None
        self.alias = 'willtrack_'+uuid.uuid4().hex
        self._api = None

    def _command(self,command):
        if self._api is None:
            self._api = ctypes.WinDLL('winmm')
            self._api.mciSendStringW.argtypes = [ctypes.c_wchar_p,ctypes.c_wchar_p,ctypes.c_uint,ctypes.c_void_p]
            self._api.mciSendStringW.restype = ctypes.c_uint
            self._api.mciGetErrorStringW.argtypes = [ctypes.c_uint,ctypes.c_wchar_p,ctypes.c_uint]
            self._api.mciGetErrorStringW.restype = ctypes.c_int
        result = ctypes.create_unicode_buffer(512)
        error = self._api.mciSendStringW(command,result,len(result),None)
        if error:
            self._api.mciGetErrorStringW(error,result,len(result))
            raise RuntimeError(f'Windows audio: {result.value or error}')
        return result.value

    def play(self,path):
        self.stop()
        self.path = Path(path)
        opened = False
        try:
            self._command(f'open "{self.path.resolve()}" type waveaudio alias {self.alias}')
            opened = True
            self._command(f'play {self.alias} from 0')
            if self._command(f'status {self.alias} mode').lower()!='playing':
                raise RuntimeError('Windows audio did not enter playback mode. Check the default playback device and volume mixer.')
        except BaseException:
            if opened:
                self.stop()
            else:
                self.path.unlink(missing_ok=True)
                self.path = None
            raise

    def stop(self):
        if self.path is not None:
            try:
                self._command(f'close {self.alias}')
            except RuntimeError:
                pass  # A removed device must not prevent cleanup or shutdown.
            finally:
                try:
                    self.path.unlink(missing_ok=True)
                except OSError:
                    pass
                self.path = None

"""Validated per-user settings, stored outside projects and Git."""
from dataclasses import asdict, dataclass, fields
import json
import math
import os
from pathlib import Path
import tempfile


def settings_path():
    return Path(os.environ.get('APPDATA',str(Path.home()/'.config')))/'WillTrack'/'settings.json'


@dataclass
class Settings:
    threshold_db: float = -42.
    gap: float = 1.
    minimum_song: float = 20.
    trim_silence: bool = True
    trim_threshold_db: float = -42.
    overlap: float = 4.
    fade_seconds: float = 2.

    def validate(self):
        numeric = [v for k,v in asdict(self).items() if k!='trim_silence']
        if any(isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) for v in numeric):
            raise ValueError('Settings must contain finite numbers')
        if not isinstance(self.trim_silence,bool):
            raise ValueError('Trim silence must be enabled or disabled')
        if not -100<=self.threshold_db<=0 or not -100<=self.trim_threshold_db<=0:
            raise ValueError('Silence thresholds must be between -100 and 0 dB')
        if self.gap<.02 or self.minimum_song<=0 or self.overlap<0 or self.fade_seconds<=0:
            raise ValueError('Gap must be at least 0.02 seconds; song and fade durations must be positive; overlap cannot be negative')
        return self


def load_settings(path=None):
    try:
        values = json.loads(Path(path or settings_path()).read_text(encoding='utf-8'))
        allowed = {f.name for f in fields(Settings)}
        return Settings(**{k:v for k,v in values.items() if k in allowed}).validate()
    except (OSError,ValueError,TypeError,AttributeError):
        return Settings()


def save_settings(settings, path=None):
    settings.validate()
    target = Path(path or settings_path())
    target.parent.mkdir(parents=True,exist_ok=True)
    fd,name = tempfile.mkstemp(prefix='settings-',suffix='.tmp',dir=target.parent)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as stream:
            json.dump(asdict(settings),stream,indent=2,allow_nan=False)
            stream.write('\n')
        os.replace(name,target)
    finally:
        if Path(name).exists():
            Path(name).unlink()

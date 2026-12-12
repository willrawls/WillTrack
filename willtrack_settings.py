"""Validated per-user settings, stored outside projects and Git."""
from dataclasses import asdict, dataclass, field, fields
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
    audacity_executable: str = ''
    window_bounds: list | None = None
    project_destinations: dict = field(default_factory=dict)
    duck_seconds: float = 5.
    duck_reduction: float = 90.
    project_ducks: dict = field(default_factory=dict)
    theme: str = 'Dark Owl'
    project_titles: dict = field(default_factory=dict)

    def validate(self):
        if self.theme not in ('Dark Owl','Light Owl'):
            raise ValueError('Choose Dark Owl or Light Owl')
        numeric = [getattr(self,k) for k in ('threshold_db','gap','minimum_song','trim_threshold_db','overlap','fade_seconds','duck_seconds','duck_reduction')]
        if any(isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) for v in numeric):
            raise ValueError('Settings must contain finite numbers')
        if not isinstance(self.trim_silence,bool):
            raise ValueError('Trim silence must be enabled or disabled')
        if not -100<=self.threshold_db<=0 or not -100<=self.trim_threshold_db<=0:
            raise ValueError('Silence thresholds must be between -100 and 0 dB')
        if self.gap<.02 or self.minimum_song<=0 or self.overlap<0 or self.fade_seconds<=0:
            raise ValueError('Gap must be at least 0.02 seconds; song and fade durations must be positive; overlap cannot be negative')
        if not isinstance(self.audacity_executable,str):
            raise ValueError('Audacity executable must be a file path')
        if self.window_bounds is not None and (not isinstance(self.window_bounds,list) or len(self.window_bounds)!=4 or any(type(v) is not int for v in self.window_bounds) or min(self.window_bounds[2:])<=0):
            raise ValueError('Window placement must contain x, y, width and height')
        if not isinstance(self.project_destinations,dict) or any(not isinstance(k,str) or not isinstance(v,str) for k,v in self.project_destinations.items()):
            raise ValueError('Project destinations must map source paths to save paths')
        if self.duck_seconds<=0 or not 0<=self.duck_reduction<=100:
            raise ValueError('Volume section duration must be positive and reduction must be between 0 and 100 percent')
        if not isinstance(self.project_ducks,dict):
            raise ValueError('Volume sections must be stored per source project')
        for key,regions in self.project_ducks.items():
            if not isinstance(key,str) or not isinstance(regions,list):
                raise ValueError('Invalid saved volume sections')
            for region in regions:
                if not isinstance(region,dict) or set(region)!= {'start','end','reduction'} or any(isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) for v in region.values()) or region['end']<=region['start'] or not 0<=region['reduction']<=100:
                    raise ValueError('Invalid saved volume section')
        if not isinstance(self.project_titles,dict):
            raise ValueError('Song titles must be stored per source project')
        for key,titles in self.project_titles.items():
            if not isinstance(key,str) or not isinstance(titles,dict):
                raise ValueError('Invalid saved song titles')
            for start,title in titles.items():
                try:
                    valid_start = isinstance(start,str) and math.isfinite(float(start))
                except (ValueError,TypeError):
                    valid_start = False
                if not valid_start or not isinstance(title,str) or not title.strip() or '\n' in title or '\r' in title:
                    raise ValueError('Invalid saved song title')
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

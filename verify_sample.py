"""Validate a real sample without writing beside the source projects."""
import hashlib
import json
from pathlib import Path
from willtrack_engine import Project, metadata, readonly
from willtrack_format import decode


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(8*1024*1024),b''):
            h.update(chunk)
    return h.hexdigest()


if __name__=='__main__':
    source = Path(r'C:\data\Audacity4\Projects\CrazyStuff01.aup4')
    out = Path(__file__).parent/'verification'
    out.mkdir(exist_ok=True)
    project = Project(source)
    project.destination = out/'CrazyStuff01-will.aup4'
    before = sha(source)
    cuts,levels,step = project.analyze(progress=lambda s:print(s,flush=True))
    print('cuts',cuts,flush=True)
    target = project.save(cuts,progress=lambda s:print(s,flush=True))
    with readonly(target) as c:
        root = decode(*metadata(c))
        integrity = c.execute('PRAGMA integrity_check').fetchone()[0]
    report = dict(source=str(source),output=str(target),cuts=cuts,songs=len(cuts)+1,channel_tracks=len(root.find('wavetrack')),sqlite_integrity=integrity,source_sha256_before=before,source_sha256_after=sha(source))
    (out/'report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report,indent=2))

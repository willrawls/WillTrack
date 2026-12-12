#!/usr/bin/env python3
"""Console processing for WillTrack; no GUI is created unless --open needs a picker."""
import argparse
from dataclasses import replace
import os
from pathlib import Path
import re
import sqlite3
import sys

from willtrack_desktop import launch_audacity, select_audacity
from willtrack_engine import Project, validate_source_project
from willtrack_import import convert_flac
from willtrack_settings import load_settings, save_settings

PROPERTIES = {
    'threshold_db':'Quiet-gap threshold in dB (-100 to 0)',
    'gap':'Minimum quiet gap in seconds (at least 0.02)',
    'minimum_song':'Minimum detected song duration in seconds',
    'trim_silence':'Trim quiet song edges (true/false)',
    'trim_threshold_db':'Edge-trim threshold in dB (-100 to 0)',
    'overlap':'Adjacent song overlap in seconds (zero or greater)',
    'fade_seconds':'Fade clip duration in seconds (positive)',
    'duck_seconds':'New green section / preview duration in seconds',
    'duck_reduction':'Green section amplitude reduction percentage (0 to 100)',
    'audacity_executable':'Audacity .exe path used by --open',
}


def normalize_arguments(arguments):
    """Accept the original NoSplit / Property X=Y / Output path / Open spelling."""
    result = []
    aliases = {'nosplit':'--no-split','property':'--property','output':'--output','open':'--open'}
    takes_value = {'--property','-p','--output','-o'}
    expect_value = False
    for index,token in enumerate(arguments):
        if expect_value:
            result.append(token)
            expect_value = False
            continue
        value = aliases.get(token.lower(),token) if index else token
        result.append(value)
        expect_value = value in takes_value
    return result


def parser():
    result = argparse.ArgumentParser(description='Import an original .aup4 or FLAC, detect songs and save a separate trimmed, fading, overlapping project.',epilog='Property overrides apply to this run only. Quote paths and X=Y values containing spaces. Legacy NoSplit, Property, Output and Open keywords are also accepted.')
    result.add_argument('source',nargs='?',help='Original .aup4 or .flac to import')
    result.add_argument('--no-split',action='store_true',help='Skip song detection and save as one song')
    result.add_argument('--property','-p',action='append',default=[],metavar='X=Y',help='Override a property; may be repeated')
    result.add_argument('--output','-o',type=Path,help='Output .aup4 path; defaults to the GUI path/naming rules')
    result.add_argument('--open',action='store_true',help='Open the saved result in Audacity (asks for its executable if unknown)')
    result.add_argument('--list-properties',action='store_true',help='List supported properties and exit')
    return result


def override_settings(settings,assignments):
    normalize = lambda value:re.sub(r'[^a-z0-9]','',value.lower())
    names = {normalize(name):name for name in PROPERTIES}
    values = {}
    for assignment in assignments:
        key,separator,value = assignment.partition('=')
        name = names.get(normalize(key))
        if not separator or name is None:
            raise ValueError(f'Invalid property {assignment!r}; use --list-properties for supported X=Y names')
        value = value.strip()
        if name=='trim_silence':
            choices = {'true':True,'false':False,'yes':True,'no':False,'1':True,'0':False}
            if value.lower() not in choices:
                raise ValueError('trim_silence must be true or false')
            values[name] = choices[value.lower()]
        elif name=='audacity_executable':
            values[name] = value
        else:
            try:
                values[name] = float(value)
            except ValueError:
                raise ValueError(f'{name} must be a number') from None
    return replace(settings,**values).validate()


def choose_executable():
    import tkinter as tk
    from tkinter import filedialog
    root = tk.Tk()
    root.withdraw()
    try:
        return filedialog.askopenfilename(parent=root,title='Where is the Audacity program file?',filetypes=[('Windows programs','*.exe')])
    finally:
        root.destroy()


def process(args,preferences,progress=print):
    source = Path(args.source).expanduser().resolve(strict=True)
    if source.suffix.lower() not in ('.flac','.aup4'):
        raise ValueError('Input must be an original .aup4 project or .flac file')
    if args.output is not None and args.output.suffix.lower()!='.aup4':
        raise ValueError('Output must end in .aup4')
    if source.suffix.lower()=='.flac':
        source = convert_flac(source,progress=progress)
    source = validate_source_project(source)
    project = Project(source,resume=False)
    key = os.path.normcase(str(source))
    output = args.output or preferences.project_destinations.get(key)
    if output:
        project.set_destination(Path(output).expanduser().resolve())
    cuts = [] if args.no_split else project.analyze(preferences.threshold_db,preferences.gap,preferences.minimum_song,progress=progress)[0]
    points = [project.start]+cuts
    titles = [preferences.project_titles.get(key,{}).get(str(float(start)),f'Song {i+1}') for i,start in enumerate(points)]
    progress(f'Saving {len(cuts)+1} song(s)…')
    target = project.save(cuts,progress=progress,trim_threshold_db=preferences.trim_threshold_db if preferences.trim_silence else None,overlap=preferences.overlap,fade_seconds=preferences.fade_seconds,duck_regions=preferences.project_ducks.get(key,[]),song_titles=titles)
    progress(f'Saved: {target}')
    return target


def main(argv=None):
    command = parser()
    args = command.parse_args(normalize_arguments(list(sys.argv[1:] if argv is None else argv)))
    if args.list_properties:
        for name,description in PROPERTIES.items():
            print(f'{name}: {description}')
        return 0
    if not args.source:
        command.error('provide an original .aup4 or .flac input')
    try:
        saved_preferences = load_settings()
        preferences = override_settings(saved_preferences,args.property)
        target = process(args,preferences)
        if args.open:
            executable = select_audacity(preferences.audacity_executable,choose_executable)
            if executable is None:
                print(f'Saved successfully; opening Audacity was canceled. {target}')
                return 0
            launch_audacity(executable,target)
            save_settings(replace(saved_preferences,audacity_executable=str(executable)))
        return 0
    except (ValueError,OSError,RuntimeError,sqlite3.Error) as error:
        print(f'WillTrack: {error}',file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print('WillTrack: interrupted',file=sys.stderr)
        return 130


if __name__=='__main__':
    raise SystemExit(main())

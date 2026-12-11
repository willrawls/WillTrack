"""Username-based working-copy names and output routing."""
import getpass
import os
from pathlib import Path
import re

PROJECT_DIRECTORY = Path(r'C:\Data\Audacity4\Projects')


def current_username():
    value = os.environ.get('USERNAME') or getpass.getuser()
    value = re.sub(r'[<>:"/\\|?*\x00-\x1f]','_',value).strip(' .')
    if not value or value in ('.','..'):
        raise ValueError('The current Windows username cannot be used as a folder name')
    return value


def user_project_directory():
    return PROJECT_DIRECTORY/current_username()


def is_user_output(path):
    return '-'+current_username().casefold() in Path(path).name.casefold()


def route_output(path):
    path = Path(path).resolve()
    # Existing -will preferences remain usable, but future saves use the username.
    stem = re.sub(r'-will(?=(?:-\d{8}-\d{6}(?:-\d+)?)?$)',lambda match:'-'+current_username(),path.stem,flags=re.IGNORECASE)
    path = path.with_name(stem+path.suffix)
    return user_project_directory()/path.name if is_user_output(path) else path


def working_path(path):
    path = Path(path).resolve()
    if path.suffix.lower()!='.aup4':
        raise ValueError('Choose an Audacity .aup4 project')
    routed = route_output(path)
    if is_user_output(routed):
        return routed
    return user_project_directory()/(path.stem+'-'+current_username()+path.suffix)

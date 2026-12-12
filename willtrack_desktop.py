"""Window work-area placement and explicit Audacity launching."""
import ctypes
from pathlib import Path
import subprocess
import sys


def fit_rectangle(bounds, work_areas):
    """Fit an outer window rectangle onto one monitor, including all edges."""
    x,y,width,height = bounds
    areas = [area for area in work_areas if area[2]>area[0] and area[3]>area[1]]
    if not areas:
        raise ValueError('No usable monitor work area')
    for left,top,right,bottom in areas:
        if left<=x and top<=y and x+width<=right and y+height<=bottom:
            return list(bounds)
    def score(area):
        left,top,right,bottom = area
        overlap = max(0,min(x+width,right)-max(x,left))*max(0,min(y+height,bottom)-max(y,top))
        distance = max(left-(x+width/2),0,x+width/2-right)**2+max(top-(y+height/2),0,y+height/2-bottom)**2
        return overlap,-distance
    left,top,right,bottom = max(areas,key=score)
    width,height = min(width,right-left),min(height,bottom-top)
    return [max(left,min(x,right-width)),max(top,min(y,bottom-height)),width,height]


def center_rectangle(bounds,areas):
    """Retain size/monitor choice while centering within its usable work area."""
    x,y,width,height = fit_rectangle(bounds,areas)
    left,top,right,bottom = next(area for area in areas if area[0]<=x and area[1]<=y and x+width<=area[2] and y+height<=area[3])
    return [left+(right-left-width)//2,top+(bottom-top-height)//2,width,height]


def _windows_api(root):
    from ctypes import wintypes
    api = ctypes.WinDLL('user32',use_last_error=True)
    api.GetAncestor.argtypes = [wintypes.HWND,wintypes.UINT]
    api.GetAncestor.restype = wintypes.HWND
    api.GetWindowRect.argtypes = [wintypes.HWND,ctypes.POINTER(wintypes.RECT)]
    api.GetWindowRect.restype = wintypes.BOOL
    api.SetWindowPos.argtypes = [wintypes.HWND,wintypes.HWND,ctypes.c_int,ctypes.c_int,ctypes.c_int,ctypes.c_int,wintypes.UINT]
    api.SetWindowPos.restype = wintypes.BOOL
    hwnd = api.GetAncestor(root.winfo_id(),2) or root.winfo_id()
    return api,hwnd


def window_bounds(root):
    if sys.platform=='win32':
        from ctypes import wintypes
        api,hwnd = _windows_api(root)
        rect = wintypes.RECT()
        if not api.GetWindowRect(hwnd,ctypes.byref(rect)):
            raise ctypes.WinError(ctypes.get_last_error())
        return [rect.left,rect.top,rect.right-rect.left,rect.bottom-rect.top]
    return [root.winfo_x(),root.winfo_y(),root.winfo_width(),root.winfo_height()]


def work_areas(root):
    if sys.platform!='win32':
        return [(0,0,root.winfo_screenwidth(),root.winfo_screenheight())]
    from ctypes import wintypes
    class MonitorInfo(ctypes.Structure):
        _fields_ = [('size',wintypes.DWORD),('monitor',wintypes.RECT),('work',wintypes.RECT),('flags',wintypes.DWORD)]
    api,_ = _windows_api(root)
    api.GetMonitorInfoW.argtypes = [wintypes.HANDLE,ctypes.POINTER(MonitorInfo)]
    api.GetMonitorInfoW.restype = wintypes.BOOL
    areas = []
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL,wintypes.HANDLE,wintypes.HDC,ctypes.POINTER(wintypes.RECT),wintypes.LPARAM)
    def visit(monitor,device,rectangle,data):
        info = MonitorInfo()
        info.size = ctypes.sizeof(info)
        if api.GetMonitorInfoW(monitor,ctypes.byref(info)):
            rect = info.work
            areas.append((rect.left,rect.top,rect.right,rect.bottom))
        return True
    callback = callback_type(visit)
    api.EnumDisplayMonitors.argtypes = [wintypes.HDC,ctypes.POINTER(wintypes.RECT),callback_type,wintypes.LPARAM]
    api.EnumDisplayMonitors.restype = wintypes.BOOL
    if not api.EnumDisplayMonitors(None,None,callback,0) or not areas:
        raise ctypes.WinError(ctypes.get_last_error())
    return areas


def restore_window(root, saved_bounds=None):
    root.update_idletasks()
    root.deiconify()
    root.update_idletasks()
    current = window_bounds(root)
    fitted = center_rectangle(saved_bounds or current,work_areas(root))
    x,y,width,height = fitted
    # Smaller monitors may require shrinking below the usual minimum size.
    border_width = max(0,current[2]-root.winfo_width())
    border_height = max(0,current[3]-root.winfo_height())
    root.minsize(min(900,max(1,width-border_width)),min(740,max(1,height-border_height)))
    if sys.platform=='win32':
        api,hwnd = _windows_api(root)
        if not api.SetWindowPos(hwnd,None,x,y,width,height,0x0014):
            raise ctypes.WinError(ctypes.get_last_error())
    else:
        root.geometry(f'{width}x{height}+{x}+{y}')
    root.update_idletasks()
    return window_bounds(root)


def select_audacity(saved_path, choose, force=False):
    path = Path(saved_path) if saved_path else None
    if force or path is None or path.suffix.lower()!='.exe' or not path.is_file():
        selection = choose()
        if not selection:
            return None
        path = Path(selection)
    if path.suffix.lower()!='.exe' or not path.is_file():
        raise ValueError('Select the Audacity program executable (.exe)')
    return path.resolve()


def launch_audacity(executable, project):
    project = Path(project).resolve()
    if not project.is_file():
        raise ValueError('Save the project before opening it in Audacity')
    return subprocess.Popen([str(executable),str(project)],cwd=str(Path(executable).parent))

#!/usr/bin/env python3
"""WillTrack desktop application. Run with python willtrack.py [project.aup4]."""
import queue
import argparse
import math
import os
from dataclasses import replace
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from tkinter import font
from pathlib import Path

from willtrack_engine import Project, validate_source_project
from willtrack_import import FLAC_DIRECTORY, convert_flac
from willtrack_settings import Settings, load_settings, save_settings
from willtrack_desktop import launch_audacity, restore_window, select_audacity, window_bounds
from willtrack_paths import current_username
from willtrack_preview import PreviewPlayer, create_preview
from willtrack_ui import build_workspace, apply_theme, draw_timeline, event_time, zoom_position


def clock(seconds):
    sign = '-' if seconds < 0 else ''
    seconds = abs(seconds)
    return f'{sign}{int(seconds//60):02d}:{seconds%60:06.3f}'


def parse_time(value):
    parts = value.strip().split(':')
    if not 1 <= len(parts) <= 3:
        raise ValueError('Enter seconds, MM:SS or HH:MM:SS')
    result = 0.
    for part in parts:
        result = result*60+float(part)
    return result


class App:
    def __init__(self, root, restore_placement=True):
        self.root,self.project,self.levels,self.cuts = root,None,None,[]
        self.messages = queue.Queue()
        self.busy = False
        self.closing = False
        self.preview_player = PreviewPlayer()
        self.preview_timer = None
        preferences = load_settings()
        self.audacity_executable = preferences.audacity_executable
        self.window_placement = preferences.window_bounds
        self.project_destinations = preferences.project_destinations.copy()
        self.project_ducks = {key:[dict(region) for region in regions] for key,regions in preferences.project_ducks.items()}
        self.duck_regions = []
        self.project_titles = {key:dict(titles) for key,titles in preferences.project_titles.items()}
        self.song_titles = {}
        self._selected_song = None
        self.detection_timer = None
        self.project_key = None
        self.restoring_window = restore_placement
        self.zoom = 1.
        self._scroll_region = None
        self._redraw_pending = False
        self._last_view = None
        build_workspace(self,root,preferences)
        self.settings_timer = None
        for var in (self.threshold,self.gap,self.minimum,self.trim_silence,self.trim_threshold,self.overlap,self.fade,self.duck_seconds,self.duck_reduction,self.theme):
            var.trace_add('write',self.settings_changed)
        self.theme.trace_add('write',lambda *args:self.apply_theme())
        self.destination.trace_add('write',self.destination_changed)
        root.bind('<Configure>',self.window_configured,add='+')
        self.controls()
        self.root.after(100,self.poll)
        if restore_placement:
            root.after(0,self.restore_placement)

    def append_note(self):
        message = self.status.get()
        if not message:
            return
        self.notes.configure(state='normal')
        self.notes.insert('end',message+'\n')
        if int(self.notes.index('end-1c').split('.')[0])>200:
            self.notes.delete('1.0','2.0')
        self.notes.see('end')
        self.notes.configure(state='disabled')

    def report_error(self,title,message):
        self.status.set(f'{title}: {message}')

    def apply_theme(self):
        apply_theme(self)

    def action_enabled(self,key):
        category = self.action_commands[key][1]
        if category=='always':
            return True
        if self.busy:
            return False
        if category=='idle':
            return True
        if not self.project:
            return False
        if category=='output':
            try:
                return bool(self.destination.get() and Path(self.destination.get()).is_file())
            except OSError:
                return False
        return True

    def invoke_action(self,key):
        if self.action_enabled(key):
            self.action_commands[key][0]()

    def keyboard_action(self,key,event):
        if key=='remove' and self.root.focus_get() is not None and self.root.focus_get().winfo_class() in ('Entry','TEntry','Text','TCombobox','Spinbox','TSpinbox'):
            return None
        self.invoke_action(key)
        return 'break'

    def schedule_draw(self):
        if not self._redraw_pending:
            self._redraw_pending = True
            self.root.after_idle(self.draw)

    def scroll_timeline(self,*args):
        self.canvas.xview(*args)
        self.schedule_draw()

    def timeline_scrolled(self,first,last):
        self.timeline_scroll.set(first,last)
        view = (float(first),float(last))
        if view!=self._last_view:
            self._last_view = view
            self.schedule_draw()

    def zoom_timeline(self,factor,event=None):
        if not self.project:
            return 'break'
        visible = max(1,self.canvas.winfo_width())
        anchor = event.x if event is not None else visible/2
        zoom = max(1.,min(64.,self.zoom*factor))
        position = zoom_position(self.zoom,zoom,self.canvas.xview()[0],anchor,visible)
        self.zoom = zoom
        self._scroll_region = (0,0,visible*zoom,max(1,self.canvas.winfo_height()))
        self.canvas.configure(scrollregion=self._scroll_region)
        self.canvas.xview_moveto(position)
        self.draw()
        return 'break'

    def fit_timeline(self):
        self.zoom = 1.
        self.canvas.xview_moveto(0)
        self.draw()

    def zoom_wheel(self,event):
        return self.zoom_timeline(1.25 if event.delta>0 else .8,event)

    def pan_wheel(self,event):
        if event.state & 4:
            return self.zoom_wheel(event)
        self.canvas.xview_scroll(-int(event.delta/120)*60,'units')
        self.schedule_draw()
        return 'break'

    def restore_placement(self):
        try:
            self.window_placement = restore_window(self.root,self.window_placement)
        except OSError as error:
            self.status.set(f'Could not restore window position: {error}')
            self.root.deiconify()
        finally:
            self.restoring_window = False

    def window_configured(self,event):
        if event.widget is self.root and not self.restoring_window and self.root.state()=='normal':
            try:
                self.window_placement = window_bounds(self.root)
                self.settings_changed()
            except OSError:
                pass

    def destination_changed(self,*args):
        if self.project and self.project_key:
            try:
                path = self.project.validate_destination(self.destination.get())
                self.project_destinations[self.project_key] = str(path)
                self.settings_changed()
            except ValueError:
                pass  # Do not remember an incomplete path while it is being edited.
        self.controls()

    def read_settings(self):
        return Settings(threshold_db=float(self.threshold.get()),gap=float(self.gap.get()),minimum_song=float(self.minimum.get()),trim_silence=self.trim_silence.get(),trim_threshold_db=float(self.trim_threshold.get()),overlap=float(self.overlap.get()),fade_seconds=float(self.fade.get()),audacity_executable=self.audacity_executable,window_bounds=self.window_placement,project_destinations=self.project_destinations.copy(),duck_seconds=float(self.duck_seconds.get()),duck_reduction=float(self.duck_reduction.get()),project_ducks={key:[dict(region) for region in regions] for key,regions in self.project_ducks.items()},theme=self.theme.get(),project_titles={key:dict(titles) for key,titles in self.project_titles.items()}).validate()

    def settings_changed(self,*args):
        if self.settings_timer is not None:
            self.root.after_cancel(self.settings_timer)
        self.settings_timer = self.root.after(500,self.remember_settings)

    def remember_settings(self):
        self.settings_timer = None
        try:
            try:
                preferences = self.read_settings()
            except ValueError:
                preferences = replace(load_settings(),audacity_executable=self.audacity_executable,window_bounds=self.window_placement,project_destinations=self.project_destinations.copy(),project_ducks={key:[dict(region) for region in regions] for key,regions in self.project_ducks.items()},theme=self.theme.get(),project_titles={key:dict(titles) for key,titles in self.project_titles.items()})
            save_settings(preferences)
            return True
        except ValueError:
            return False
        except OSError as error:
            self.status.set(f'Could not remember settings: {error}')
            return False

    def close(self):
        if self.busy:
            self.status.set('Please wait for processing to finish before closing.')
        else:
            self.stop_preview()
            self.cancel_auto_detection()
            self.remember_settings()
            self.closing = True
            self.root.destroy()

    def controls(self):
        self.destination_entry.configure(state='normal' if self.project and not self.busy else 'disabled')
        for entry in (self.duration_entry,self.title_entry):
            entry.configure(state='normal' if self.project and not self.busy else 'disabled')
        for key,button in getattr(self,'toolbar_buttons',{}).items():
            button.configure(state='normal' if self.action_enabled(key) else 'disabled')
        for menu,index,key in self.menu_actions:
            menu.entryconfigure(index,state='normal' if self.action_enabled(key) else 'disabled')

    def run(self, job, done):
        self.busy = True
        self.controls()
        def worker():
            try:
                result = job()
                self.messages.put(('done',done,result))
            except Exception as error:
                self.messages.put(('error',str(error)))
        threading.Thread(target=worker,daemon=True).start()

    def progress(self, value):
        self.messages.put(('status',value))

    def poll(self):
        try:
            while True:
                event = self.messages.get_nowait()
                if event[0]=='status':
                    self.status.set(event[1])
                elif event[0]=='error':
                    self.busy = False
                    self.controls()
                    self.status.set('Operation stopped; '+event[1])

                else:
                    self.busy = False
                    self.controls()
                    event[1](event[2])
        except queue.Empty:
            pass
        self.root.after(100,self.poll)

    def browse(self):
        self.stop_preview()
        self.cancel_auto_detection()
        path = filedialog.askopenfilename(title='Import project',initialdir=r'C:\data\Audacity4\Projects',filetypes=[('Audacity 4 projects','*.aup4')])
        if path:
            self.load(path)

    def cancel_auto_detection(self):
        if self.detection_timer is not None:
            self.root.after_cancel(self.detection_timer)
            self.detection_timer = None

    def detect_after_open(self,project):
        self.detection_timer = None
        if self.project is project and not self.busy:
            self.analyze()

    def load(self,path,auto_detect=True):
        self.stop_preview()
        self.cancel_auto_detection()
        self.status.set('Reading project…')
        key = os.path.normcase(str(Path(path).resolve()))
        remembered = self.project_destinations.get(key)
        def read_project():
            source = validate_source_project(path)
            project = Project(source,resume=False)
            if remembered:
                project.set_destination(remembered)
            return project
        def loaded(project):
            self.project = project
            self.project_key = key
            self.song_titles = dict(self.project_titles.get(key,{}))
            self._selected_song = None
            self.duck_regions = [dict(region) for region in self.project_ducks.get(key,[])]
            self.path.set(str(Path(path).resolve()))
            self.destination.set(str(project.destination))
            self.cuts,self.levels = project.cuts.copy(),None
            self.fit_timeline()
            self.refresh()
            self.controls()
            self.status.set('Project opened. Detecting songs in one second…' if auto_detect else 'Project opened.')
            if auto_detect:
                self.detection_timer = self.root.after(1000,self.detect_after_open,project)
        self.run(read_project,loaded)

    def shift_open_in_audacity(self,event):
        self.open_in_audacity(force_choose=True)
        return 'break'

    def open_in_audacity(self,force_choose=False):
        if self.busy or not self.project:
            return
        try:
            target = self.project.validate_destination(self.destination.get())
            if not target.is_file():
                raise ValueError('Save the project before opening it in Audacity')
            def choose():
                current = Path(self.audacity_executable) if self.audacity_executable else None
                return filedialog.askopenfilename(parent=self.root,title='Where is the Audacity program file?',initialdir=str(current.parent) if current else r'C:\Program Files',filetypes=[('Windows programs','*.exe')])
            executable = select_audacity(self.audacity_executable,choose,force=force_choose)
            if executable is None:
                return
            launch_audacity(executable,target)
            self.audacity_executable = str(executable)
            if self.remember_settings():
                self.status.set(f'Opened {target.name} in Audacity')
        except (ValueError,OSError) as error:
            self.report_error('Open in Audacity',str(error))

    def convert_flac(self):
        self.stop_preview()
        self.cancel_auto_detection()
        path = filedialog.askopenfilename(parent=self.root,title='Import Flac',initialdir=str(FLAC_DIRECTORY),filetypes=[('FLAC audio','*.flac')])
        if path:
            try:
                save_settings(self.read_settings())
            except (ValueError,OSError) as error:
                self.report_error('Settings',str(error))
                return
            self.status.set('Converting FLAC to Audacity project…')
            self.run(lambda:convert_flac(path,progress=self.progress),lambda result:self.load(result,auto_detect=True))

    def analyze(self):
        self.stop_preview()
        self.cancel_auto_detection()
        try:
            preferences = self.read_settings()
            save_settings(preferences)
        except (ValueError,OSError) as error:
            self.report_error('Settings',str(error))
            return
        self.status.set('Analyzing audio…')
        def done(result):
            self.cuts,self.levels,self.step = result
            self.refresh()
            self.status.set(f'Detected {len(self.cuts)+1} songs. Review and adjust splits; continuous mixes may need manual splits.')
        self.run(lambda:self.project.analyze(preferences.threshold_db,preferences.gap,preferences.minimum_song,progress=self.progress),done)

    def song_title(self,index):
        start = self.cuts[index-1] if index else self.project.start
        return self.song_titles.get(str(float(start)),f'Song {index+1}')

    def remember_song_titles(self):
        if self.project_key:
            self.project_titles[self.project_key] = self.song_titles.copy()
            self.remember_settings()

    def move_title_start(self,old,new):
        title = self.song_titles.pop(str(float(old)),None)
        if title is not None:
            self.song_titles[str(float(new))] = title
        self.remember_song_titles()

    def drop_song_title(self,start):
        self.song_titles.pop(str(float(start)),None)
        self.remember_song_titles()

    def refresh(self):
        self.cuts.sort()
        self.table.delete(*self.table.get_children())
        if self.project:
            points = [self.project.start]+self.cuts+[self.project.end]
            for i,(a,b) in enumerate(zip(points,points[1:])):
                self.table.insert('','end',iid=str(i),values=(f'{i+1:02d} — {self.song_title(i)}',clock(a),clock(b),clock(b-a)))
            index = min(self._selected_song or 0,len(self.cuts))
            self.table.selection_set(str(index))
            self.table.focus(str(index))
            self.select_song()
        self.draw()

    def draw(self):
        self._redraw_pending = False
        draw_timeline(self,clock)

    def select_song(self,event=None):
        selected = self.table.selection()
        if selected and self.project:
            i = int(selected[0])
            self._selected_song = i
            start = self.cuts[i-1] if i else self.project.start
            end = self.cuts[i] if i<len(self.cuts) else self.project.end
            self.time.set(clock(start))
            self.song_duration.set(clock(end-start))
            self.song_name.set(self.song_title(i))

    def apply_song_title(self,event=None):
        if self.closing or self.busy or not self.project or self._selected_song is None:
            return True
        index = self._selected_song
        title = self.song_name.get().strip()
        if not title or '\n' in title or '\r' in title:
            self.report_error('Song title','Enter a nonempty, single-line title')
            return False
        if title!=self.song_title(index):
            start = self.cuts[index-1] if index else self.project.start
            self.song_titles[str(float(start))] = title
            self.remember_song_titles()
            self.refresh()
            self.status.set(f'Renamed song {index+1}: {title}')
        return True

    def apply_song_duration(self,event=None):
        if self.closing or self.busy or not self.project or self._selected_song is None:
            return True
        try:
            index = self._selected_song
            start = self.cuts[index-1] if index else self.project.start
            old_end = self.cuts[index] if index<len(self.cuts) else self.project.end
            duration = parse_time(self.song_duration.get())
            if not math.isfinite(duration) or duration<.001:
                raise ValueError('Duration must be at least 0.001 seconds')
            end = round(start+duration,3)
            if abs(end-old_end)<.0005:
                self.song_duration.set(clock(old_end-start))
                return True
            limit = self.cuts[index+1] if index+1<len(self.cuts) else self.project.end
            if index<len(self.cuts):
                if end<=start or limit-end<.001:
                    raise ValueError('The ending split must leave at least 0.001 seconds in the following song')
                self.cuts[index] = end
                self.move_title_start(old_end,end)
            else:
                if end>self.project.end or self.project.end-end<.001:
                    raise ValueError('Duration must fit inside the source and leave a remaining song of at least 0.001 seconds')
                self.cuts.append(end)
            self.stop_preview()
            self.cancel_auto_detection()
            self.refresh()
            self.status.set(f'Changed song {index+1} duration to {clock(end-start)}')
        except ValueError as error:
            self.report_error('Song duration',str(error))
            return False
        return True

    def validated_time(self):
        value = parse_time(self.time.get())
        import math
        if not math.isfinite(value) or not self.project.start<value<self.project.end:
            raise ValueError('Split must be inside the recording')
        if any(abs(value-cut)<.001 for cut in self.cuts):
            raise ValueError('There is already a split at this time')
        return value

    def add_from_canvas(self,event):
        if self.project and not self.busy:
            if event.state & 1:
                self.remove_from_canvas(event)
                return
            self.time.set(clock(event_time(self,event)))
            self.add_split()

    def remove_from_canvas(self,event):
        if not self.project or self.busy:
            return
        position = event_time(self,event)
        tolerance = 8*(self.project.end-self.project.start)/(max(1,self.canvas.winfo_width())*self.zoom)
        if self.cuts:
            nearest = min(self.cuts,key=lambda cut:abs(cut-position))
            if abs(nearest-position)<=tolerance:
                self.drop_song_title(nearest)
                self.cuts.remove(nearest)
                self.refresh()
                self.status.set(f'Removed yellow split at {clock(nearest)}')
                return
        for index in range(len(self.duck_regions)-1,-1,-1):
            section = self.duck_regions[index]
            if section['start']-tolerance<=position<=section['end']+tolerance:
                del self.duck_regions[index]
                self.remember_volume_sections()
                self.status.set('Removed green volume section')
                return
        self.status.set('No yellow or green split at this point. Zoom in for finer selection.')

    def stop_preview(self):
        if self.preview_timer is not None:
            self.root.after_cancel(self.preview_timer)
            self.preview_timer = None
        self.preview_player.stop()

    def preview_from_canvas(self,event):
        if not self.project or self.busy:
            return
        try:
            duration = float(self.duck_seconds.get())
            if not math.isfinite(duration) or duration<=0:
                raise ValueError('Enter a positive volume-section duration for the preview')
            position = event_time(self,event)
            if not self.project.start<=position<self.project.end:
                raise ValueError('Choose a preview point inside the source')
        except ValueError as error:
            self.report_error('Audio preview',str(error))
            return
        self.cancel_auto_detection()
        self.stop_preview()
        self.status.set(f'Preparing source preview at {clock(position)}…')
        def ready(result):
            path,seconds = result
            try:
                self.preview_player.play(path)
                self.preview_timer = self.root.after(math.ceil(seconds*1000)+100,self.stop_preview)
                self.status.set(f'Playing source audio: {clock(position)}–{clock(position+seconds)}')
            except (OSError,RuntimeError) as error:
                path.unlink(missing_ok=True)
                self.status.set('Audio preview could not start')
                self.report_error('Audio preview',str(error))
        self.run(lambda:create_preview(self.project,position,duration),ready)

    def remember_volume_sections(self):
        self.project_ducks[self.project_key] = [dict(region) for region in self.duck_regions]
        self.remember_settings()
        self.draw()

    def add_volume_from_canvas(self,event):
        if not self.project or self.busy:
            return
        position = round(event_time(self,event),3)
        try:
            preferences = self.read_settings()
            end = position+preferences.duck_seconds
            if position<self.project.start or end>self.project.end:
                raise ValueError('The volume section must fit inside the source. Choose an earlier point or a shorter duration.')
            self.duck_regions.append(dict(start=position,end=end,reduction=preferences.duck_reduction))
            self.duck_regions.sort(key=lambda region:region['start'])
            self.remember_volume_sections()
            self.status.set(f'Added green volume section: {clock(position)}–{clock(end)}, reduced by {preferences.duck_reduction:g}%')
        except ValueError as error:
            self.report_error('Volume section',str(error))

    def clear_volume_sections(self):
        if self.project and not self.busy:
            self.duck_regions = []
            self.remember_volume_sections()
            self.status.set('Cleared green volume sections')

    def add_split(self):
        try:
            position = self.validated_time()
            self.cuts.append(position)
            self.refresh()
            self.status.set(f'Added yellow split at {clock(position)}')
        except ValueError as error:
            self.report_error('Split time',str(error))

    def selected_cut(self):
        selected = self.table.selection()
        if not selected or int(selected[0])==0:
            raise ValueError('Select a song after the first one to edit its start split')
        return int(selected[0])-1

    def move_split(self):
        try:
            index = self.selected_cut()
            value = self.validated_time()
            self.move_title_start(self.cuts[index],value)
            self.cuts[index] = value
            self.refresh()
        except ValueError as error:
            self.report_error('Split time',str(error))

    def remove_split(self):
        try:
            index = self.selected_cut()
            self.drop_song_title(self.cuts[index])
            del self.cuts[index]
            self.refresh()
        except ValueError as error:
            self.report_error('Split time',str(error))

    def save(self):
        pending_title = self.song_name.get()
        if self.apply_song_duration() is False:
            return
        self.song_name.set(pending_title)
        if self.apply_song_title() is False:
            return
        self.stop_preview()
        self.cancel_auto_detection()
        try:
            self.project.set_destination(self.destination.get())
            self.project_destinations[self.project_key] = str(self.project.destination)
            preferences = self.read_settings()
            save_settings(preferences)
        except (ValueError,OSError) as error:
            self.report_error('Settings',str(error))
            return
        cuts = self.cuts.copy()
        titles = [self.song_title(i) for i in range(len(cuts)+1)]
        ducks = [dict(region) for region in self.duck_regions]
        self.status.set('Saving working project…')
        def done(path):
            self.project_destinations[self.project_key] = str(path)
            self.destination.set(str(path))
            self.project_destinations[os.path.normcase(str(Path(path).resolve()))] = str(path)
            self.remember_settings()
            self.controls()
            self.status.set(f'Saved {len(cuts)+1} songs with fades to {path.name}')
        self.run(lambda:self.project.save(cuts,progress=self.progress,trim_threshold_db=preferences.trim_threshold_db if preferences.trim_silence else None,overlap=preferences.overlap,fade_seconds=preferences.fade_seconds,duck_regions=ducks,song_titles=titles),done)


def main(argv=None):
    parser = argparse.ArgumentParser(description='WillTrack: split an original Audacity .aup4 project into trimmed, fading, overlapping song tracks.')
    parser.add_argument('project',nargs='?',help='Original/unprocessed .aup4 source project')
    args = parser.parse_args(argv)
    root = tk.Tk()
    root.withdraw()
    app = App(root)
    if args.project:
        root.after(100,lambda:app.load(args.project))
    root.mainloop()


if __name__=='__main__':
    main()

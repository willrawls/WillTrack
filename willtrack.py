"""WillTrack desktop application. Run with python willtrack.py [project.aup4]."""
import queue
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from tkinter import font
from pathlib import Path

from willtrack_engine import Project
from willtrack_import import FLAC_DIRECTORY, convert_flac
from willtrack_settings import Settings, load_settings, save_settings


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
    def __init__(self, root):
        self.root,self.project,self.levels,self.cuts = root,None,None,[]
        self.messages = queue.Queue()
        self.busy = False
        preferences = load_settings()
        root.title('WillTrack — Audacity song splitter')
        root.geometry(f'{min(1200,root.winfo_screenwidth()-80)}x{min(920,root.winfo_screenheight()-100)}')
        root.minsize(900,740)
        root.protocol('WM_DELETE_WINDOW',self.close)
        style = ttk.Style()
        style.theme_use('vista' if 'vista' in style.theme_names() else 'clam')
        style.configure('Treeview',rowheight=font.nametofont('TkDefaultFont').metrics('linespace')+10)
        frame = ttk.Frame(root,padding=18)
        frame.pack(fill='both',expand=True)
        ttk.Label(frame,text='WillTrack',font=('Segoe UI',22,'bold')).pack(anchor='w')
        ttk.Label(frame,text='One song per track · Trim quiet edges · Separate fade clips · Overlapping transitions').pack(anchor='w',pady=(0,16))
        pathbar = ttk.Frame(frame)
        pathbar.pack(fill='x')
        self.path = tk.StringVar()
        ttk.Entry(pathbar,textvariable=self.path).pack(side='left',fill='x',expand=True)
        self.open_button = ttk.Button(pathbar,text='Open project…',command=self.browse)
        self.open_button.pack(side='left',padx=(8,0))
        self.convert_button = ttk.Button(pathbar,text='Convert flac to project',command=self.convert_flac)
        self.convert_button.pack(side='left',padx=(8,0))
        self.destination = tk.StringVar(value='Choose an .aup4 project to begin.')
        ttk.Label(frame,textvariable=self.destination,wraplength=1000).pack(anchor='w',pady=8)
        settings = ttk.Frame(frame)
        settings.pack(fill='x',pady=8)
        self.threshold,self.gap,self.minimum = [tk.StringVar(value=f'{v:g}') for v in (preferences.threshold_db,preferences.gap,preferences.minimum_song)]
        for title,var in [('Silence threshold (dB)',self.threshold),('Minimum gap (sec)',self.gap),('Minimum song (sec)',self.minimum)]:
            ttk.Label(settings,text=title).pack(side='left',padx=(0,5))
            ttk.Entry(settings,textvariable=var,width=7).pack(side='left',padx=(0,16))
        self.analyze_button = ttk.Button(settings,text='Detect songs',command=self.analyze)
        self.analyze_button.pack(side='right')
        mixing = ttk.Frame(frame)
        mixing.pack(fill='x',pady=(0,8))
        self.trim_silence = tk.BooleanVar(value=preferences.trim_silence)
        ttk.Checkbutton(mixing,text='Trim near-silence',variable=self.trim_silence).pack(side='left',padx=(0,12))
        self.trim_threshold,self.overlap,self.fade = [tk.StringVar(value=f'{v:g}') for v in (preferences.trim_threshold_db,preferences.overlap,preferences.fade_seconds)]
        for title,var in [('Trim threshold (dB)',self.trim_threshold),('Overlap (sec)',self.overlap),('Fade clips (sec)',self.fade)]:
            ttk.Label(mixing,text=title).pack(side='left',padx=(0,5))
            ttk.Entry(mixing,textvariable=var,width=7).pack(side='left',padx=(0,16))
        self.canvas = tk.Canvas(frame,height=155,background='#17212b',highlightthickness=0)
        self.canvas.pack(fill='x',pady=8)
        self.canvas.bind('<Configure>',lambda e:self.draw())
        self.canvas.bind('<Button-1>',self.add_from_canvas)
        ttk.Label(frame,text='Split times refer to the source. Saving trims quiet edges and moves songs to overlap. Click the overview to add a split.').pack(anchor='w')
        tableframe = ttk.Frame(frame)
        tableframe.pack(fill='both',expand=True,pady=8)
        self.table = ttk.Treeview(tableframe,columns=('song','start','end','duration'),show='headings',selectmode='browse',height=5)
        for key,title in [('song','Track'),('start','Start'),('end','End'),('duration','Duration')]:
            self.table.heading(key,text=title)
            self.table.column(key,width=170,anchor='w')
        self.table.pack(side='left',fill='both',expand=True)
        scrollbar = ttk.Scrollbar(tableframe,orient='vertical',command=self.table.yview)
        scrollbar.pack(side='right',fill='y')
        self.table.configure(yscrollcommand=scrollbar.set)
        self.table.bind('<<TreeviewSelect>>',self.select_song)
        edit = ttk.Frame(frame)
        edit.pack(fill='x')
        ttk.Label(edit,text='Split time:').pack(side='left')
        self.time = tk.StringVar()
        ttk.Entry(edit,textvariable=self.time,width=16).pack(side='left',padx=8)
        self.edit_buttons = []
        for title,command in [('Add split',self.add_split),('Move selected start',self.move_split),('Remove selected start',self.remove_split)]:
            button = ttk.Button(edit,text=title,command=command)
            button.pack(side='left',padx=(0,8))
            self.edit_buttons.append(button)
        self.save_button = ttk.Button(edit,text='Save -will project',command=self.save)
        self.save_button.pack(side='right')
        self.status = tk.StringVar(value='Ready')
        ttk.Label(frame,textvariable=self.status,wraplength=1000).pack(anchor='w',pady=(12,0))
        self.root.after(100,self.poll)
        self.controls()
        self.settings_timer = None
        for var in (self.threshold,self.gap,self.minimum,self.trim_silence,self.trim_threshold,self.overlap,self.fade):
            var.trace_add('write',self.settings_changed)

    def read_settings(self):
        return Settings(threshold_db=float(self.threshold.get()),gap=float(self.gap.get()),minimum_song=float(self.minimum.get()),trim_silence=self.trim_silence.get(),trim_threshold_db=float(self.trim_threshold.get()),overlap=float(self.overlap.get()),fade_seconds=float(self.fade.get())).validate()

    def settings_changed(self,*args):
        if self.settings_timer is not None:
            self.root.after_cancel(self.settings_timer)
        self.settings_timer = self.root.after(500,self.remember_settings)

    def remember_settings(self):
        self.settings_timer = None
        try:
            save_settings(self.read_settings())
        except ValueError:
            pass  # Keep the last valid settings while a number is being edited.
        except OSError as error:
            self.status.set(f'Could not remember settings: {error}')

    def close(self):
        if self.busy:
            messagebox.showinfo('Processing','Please wait for processing to finish before closing.')
        else:
            self.remember_settings()
            self.root.destroy()

    def controls(self):
        self.open_button.configure(state='disabled' if self.busy else 'normal')
        self.convert_button.configure(state='disabled' if self.busy else 'normal')
        for button in [self.analyze_button,self.save_button]+self.edit_buttons:
            button.configure(state='normal' if self.project and not self.busy else 'disabled')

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
                    messagebox.showerror('WillTrack',event[1])
                else:
                    self.busy = False
                    self.controls()
                    event[1](event[2])
        except queue.Empty:
            pass
        self.root.after(100,self.poll)

    def browse(self):
        path = filedialog.askopenfilename(initialdir=r'C:\data\Audacity4\Projects',filetypes=[('Audacity 4 projects','*.aup4')])
        if path:
            self.load(path)

    def load(self,path,auto_detect=False):
        self.status.set('Reading project…')
        def loaded(project):
            self.project = project
            self.path.set(str(project.path))
            self.destination.set('Saves to: '+str(project.destination))
            self.cuts,self.levels = project.cuts.copy(),None
            self.refresh()
            self.controls()
            self.status.set('Project opened. Detect songs, then review the split points before saving.')
            if auto_detect:
                self.analyze()
        self.run(lambda:Project(path),loaded)

    def convert_flac(self):
        path = filedialog.askopenfilename(parent=self.root,title='Convert flac to project',initialdir=str(FLAC_DIRECTORY),filetypes=[('FLAC audio','*.flac')])
        if path:
            try:
                save_settings(self.read_settings())
            except (ValueError,OSError) as error:
                messagebox.showerror('Settings',str(error))
                return
            self.status.set('Converting FLAC to Audacity project…')
            self.run(lambda:convert_flac(path,progress=self.progress),lambda result:self.load(result,auto_detect=True))

    def analyze(self):
        try:
            preferences = self.read_settings()
            save_settings(preferences)
        except (ValueError,OSError) as error:
            messagebox.showerror('Settings',str(error))
            return
        self.status.set('Analyzing audio…')
        def done(result):
            self.cuts,self.levels,self.step = result
            self.refresh()
            self.status.set(f'Detected {len(self.cuts)+1} songs. Review and adjust splits; continuous mixes may need manual splits.')
        self.run(lambda:self.project.analyze(preferences.threshold_db,preferences.gap,preferences.minimum_song,progress=self.progress),done)

    def refresh(self):
        self.cuts.sort()
        self.table.delete(*self.table.get_children())
        if self.project:
            points = [self.project.start]+self.cuts+[self.project.end]
            for i,(a,b) in enumerate(zip(points,points[1:])):
                self.table.insert('','end',iid=str(i),values=(f'{i+1:02d} — Song {i+1}',clock(a),clock(b),clock(b-a)))
        self.draw()

    def draw(self):
        self.canvas.delete('all')
        if not self.project:
            self.canvas.create_text(20,30,text='Audio overview appears after detection',anchor='w',fill='#d7e2ed')
            return
        width,height = self.canvas.winfo_width(),self.canvas.winfo_height()
        duration = self.project.end-self.project.start
        if self.levels is not None:
            import numpy as np
            edges = np.linspace(0,len(self.levels),max(2,width//2),dtype=int)
            for x,(a,b) in enumerate(zip(edges,edges[1:])):
                level = min(1,float(self.levels[a:b].max())) if b>a else 0
                amplitude = level*(height/2-15)
                self.canvas.create_line(x*2,height/2-amplitude,x*2,height/2+amplitude,fill='#63bdc7')
        for cut in self.cuts:
            x = (cut-self.project.start)/duration*width
            self.canvas.create_line(x,0,x,height,fill='#ffbf69',width=2)
        self.canvas.create_text(8,8,text=clock(self.project.start),anchor='nw',fill='white')
        self.canvas.create_text(width-8,8,text=clock(self.project.end),anchor='ne',fill='white')

    def select_song(self,event=None):
        selected = self.table.selection()
        if selected and self.project:
            i = int(selected[0])
            self.time.set(clock(self.cuts[i-1] if i else self.project.start))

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
            self.time.set(clock(self.project.start+event.x/self.canvas.winfo_width()*(self.project.end-self.project.start)))
            self.add_split()

    def add_split(self):
        try:
            self.cuts.append(self.validated_time())
            self.refresh()
        except ValueError as error:
            messagebox.showerror('Split time',str(error))

    def selected_cut(self):
        selected = self.table.selection()
        if not selected or int(selected[0])==0:
            raise ValueError('Select a song after the first one to edit its start split')
        return int(selected[0])-1

    def move_split(self):
        try:
            index = self.selected_cut()
            value = self.validated_time()
            self.cuts[index] = value
            self.refresh()
        except ValueError as error:
            messagebox.showerror('Split time',str(error))

    def remove_split(self):
        try:
            del self.cuts[self.selected_cut()]
            self.refresh()
        except ValueError as error:
            messagebox.showerror('Split time',str(error))

    def save(self):
        try:
            preferences = self.read_settings()
            save_settings(preferences)
        except (ValueError,OSError) as error:
            messagebox.showerror('Settings',str(error))
            return
        cuts = self.cuts.copy()
        self.status.set('Saving working project…')
        def done(path):
            self.path.set(str(path))
            self.status.set(f'Saved {len(cuts)+1} songs with fades to {path.name}')
        self.run(lambda:self.project.save(cuts,progress=self.progress,trim_threshold_db=preferences.trim_threshold_db if preferences.trim_silence else None,overlap=preferences.overlap,fade_seconds=preferences.fade_seconds),done)


if __name__=='__main__':
    root = tk.Tk()
    app = App(root)
    if len(sys.argv)>1:
        root.after(100,lambda:app.load(sys.argv[1]))
    root.mainloop()

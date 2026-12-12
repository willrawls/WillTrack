"""Native workspace layout, menus, themes, and horizontal timeline coordinates."""
import math
import tkinter as tk
from tkinter import font, ttk
from willtrack_help import show_documentation, show_about

THEMES = {
    'Dark Owl': dict(bg='#011627',panel='#0b253a',entry='#102f44',text='#d6deeb',muted='#8ba6b9',accent='#82aaff',border='#244457',selection='#24516a',wave='#7fdbca',yellow='#ecc48d',green='#82d49a',green_fill='#174a38'),
    'Light Owl': dict(bg='#fbfbfb',panel='#eef2f6',entry='#ffffff',text='#403f53',muted='#65758a',accent='#2867ad',border='#cbd5df',selection='#d5e6fa',wave='#267f8b',yellow='#ad7f00',green='#258342',green_fill='#daf0df'),
}


def event_time(app,event):
    width = max(1,app.canvas.winfo_width())*app.zoom
    fraction = max(0.,min(1.,app.canvas.canvasx(event.x)/width))
    return app.project.start+fraction*(app.project.end-app.project.start)


def zoom_position(old_zoom,new_zoom,left_fraction,anchor,visible_width):
    """Preserve the time under the cursor while zooming, unless at an edge."""
    old_width,new_width = visible_width*old_zoom,visible_width*new_zoom
    anchor_fraction = left_fraction+anchor/old_width
    return max(0.,min(1.-visible_width/new_width,anchor_fraction-anchor/new_width))


def build_workspace(app,root,preferences):
    root.title('WillTrack — Audio workspace')
    root.geometry(f'{min(1320,root.winfo_screenwidth()-80)}x{min(920,root.winfo_screenheight()-100)}')
    root.minsize(920,680)
    root.protocol('WM_DELETE_WINDOW',app.close)
    app.style = ttk.Style(root)
    app.style.theme_use('clam')
    app.path,app.destination,app.time = tk.StringVar(),tk.StringVar(),tk.StringVar()
    app.song_duration,app.song_name = tk.StringVar(),tk.StringVar()
    app.theme = tk.StringVar(value=preferences.theme)
    app.status = tk.StringVar()
    for name,value in [('threshold',preferences.threshold_db),('gap',preferences.gap),('minimum',preferences.minimum_song),('trim_threshold',preferences.trim_threshold_db),('overlap',preferences.overlap),('fade',preferences.fade_seconds),('duck_seconds',preferences.duck_seconds),('duck_reduction',preferences.duck_reduction)]:
        setattr(app,name,tk.StringVar(value=f'{value:g}'))
    app.trim_silence = tk.BooleanVar(value=preferences.trim_silence)
    shell = ttk.Frame(root,padding=16)
    shell.pack(fill='both',expand=True)
    header = ttk.Frame(shell)
    header.pack(fill='x',pady=(0,12))
    ttk.Label(header,text='WillTrack',style='Brand.TLabel').pack(side='left')
    ttk.Label(header,text='AUDIO WORKSPACE',style='Muted.TLabel').pack(side='left',padx=16)
    toolbar = ttk.Frame(shell)
    toolbar.pack(fill='x',pady=(0,14))
    app.toolbar_frame = toolbar
    app.tooltips = []
    app.editor_layout = ttk.Panedwindow(shell,orient='vertical')
    app.editor_layout.pack(fill='both',expand=True)
    editor = ttk.Frame(app.editor_layout)
    app.workspace = ttk.Panedwindow(app.editor_layout,orient='horizontal')
    app.editor_layout.add(editor,weight=2)
    app.editor_layout.add(app.workspace,weight=3)
    main = ttk.Panedwindow(app.workspace,orient='vertical')
    properties = ttk.Frame(app.workspace,width=460)
    app.workspace.add(main,weight=3)
    app.workspace.add(properties,weight=2)
    editor.columnconfigure(0,weight=1)
    editor.rowconfigure(1,weight=1)
    title = ttk.Frame(editor)
    title.grid(row=0,column=0,sticky='ew',pady=(0,3))
    ttk.Label(title,text='Split editor',style='Section.TLabel').pack(side='left')
    app.zoom_text = tk.StringVar(value='100%')
    ttk.Label(title,textvariable=app.zoom_text,style='Muted.TLabel').pack(side='right')
    app.canvas = tk.Canvas(editor,height=170,highlightthickness=0,xscrollincrement=1)
    app.canvas.grid(row=1,column=0,sticky='nsew')
    app.timeline_scroll = ttk.Scrollbar(editor,orient='horizontal',command=app.scroll_timeline)
    app.timeline_scroll.grid(row=2,column=0,sticky='ew',pady=(2,6))
    app.canvas.configure(xscrollcommand=app.timeline_scrolled)
    app.canvas.bind('<Configure>',lambda event:app.schedule_draw())
    app.canvas.bind('<Button-1>',app.add_from_canvas)
    app.canvas.bind('<Button-2>',app.add_volume_from_canvas)
    app.canvas.bind('<Button-3>',app.preview_from_canvas)
    app.canvas.bind('<Control-MouseWheel>',app.zoom_wheel)
    app.canvas.bind('<MouseWheel>',app.pan_wheel)
    app.canvas.bind('<Control-Button-4>',lambda event:app.zoom_timeline(1.25,event))
    app.canvas.bind('<Control-Button-5>',lambda event:app.zoom_timeline(.8,event))
    songs = ttk.Frame(main,padding=(0,0,8,4))
    main.add(songs,weight=3)
    ttk.Label(songs,text='Songs',style='Section.TLabel').pack(anchor='w',pady=(0,3))
    tableframe = ttk.Frame(songs)
    tableframe.pack(fill='both',expand=True)
    app.table = ttk.Treeview(tableframe,columns=('song','start','end','duration'),show='headings',selectmode='browse',height=6)
    for key,label,width in [('song','TRACK',130),('start','SOURCE START',105),('end','SOURCE END',105),('duration','DURATION',95)]:
        app.table.heading(key,text=label)
        app.table.column(key,width=width,minwidth=70,anchor='w')
    app.table.pack(side='left',fill='both',expand=True)
    table_scroll = ttk.Scrollbar(tableframe,orient='vertical',command=app.table.yview)
    table_scroll.pack(side='right',fill='y')
    app.table.configure(yscrollcommand=table_scroll.set)
    app.table.bind('<<TreeviewSelect>>',app.select_song)
    ttk.Label(properties,text='Properties',style='Section.TLabel').pack(anchor='w',pady=(0,3))
    propbody = ttk.Frame(properties)
    propbody.pack(fill='both',expand=True)
    app.property_canvas = tk.Canvas(propbody,highlightthickness=0,width=460)
    app.property_canvas.pack(side='left',fill='both',expand=True)
    prop_scroll = ttk.Scrollbar(propbody,orient='vertical',command=app.property_canvas.yview)
    prop_scroll.pack(side='right',fill='y')
    app.property_canvas.configure(yscrollcommand=prop_scroll.set)
    inner = ttk.Frame(app.property_canvas)
    prop_window = app.property_canvas.create_window(0,0,window=inner,anchor='nw')
    inner.bind('<Configure>',lambda event:app.property_canvas.configure(scrollregion=app.property_canvas.bbox('all')))
    app.property_canvas.bind('<Configure>',lambda event:app.property_canvas.itemconfigure(prop_window,width=event.width))
    def wheel(event):
        app.property_canvas.yview_scroll(-int(event.delta/120),'units')
        return 'break'
    app.property_canvas.bind('<MouseWheel>',wheel)
    def hint(widget,text):
        app.tooltips.append(ToolTip(widget,text,app))
        if widget not in (getattr(app,'notes',None),getattr(app,'table',None)):
            widget.bind('<MouseWheel>',wheel)
        return widget
    def group(label):
        frame = ttk.Frame(inner)
        frame.pack(fill='x',pady=(0,2))
        ttk.Label(frame,text=label,style='Category.TLabel',padding=(4,2)).pack(fill='x')
        return frame
    def field(parent,label,var,tip,wide=False,readonly=False):
        row = ttk.Frame(parent)
        row.pack(fill='x')
        row.columnconfigure(1,weight=1)
        hint(ttk.Label(row,text=label,style='Property.TLabel',width=21 if not wide else 14),tip).grid(row=0,column=0,sticky='w',padx=(4,4))
        entry = ttk.Entry(row,textvariable=var,width=9,justify='left' if wide else 'right',style='Property.TEntry',font=('Segoe UI',9),state='readonly' if readonly else 'normal')
        entry.grid(row=0,column=1,sticky='ew',padx=(0,2))
        return hint(entry,tip)
    files = group('PROJECT')
    app.source_entry = field(files,'Source project',app.path,lambda:'Original source (read-only): '+app.path.get(),wide=True,readonly=True)
    app.destination_entry = field(files,'Saves to',app.destination,lambda:'Processed output; existing files get a timestamped version. '+app.destination.get(),wide=True)
    detection = group('SONG DETECTION')
    field(detection,'Silence threshold · dB',app.threshold,'Audio below this level counts as quiet. More negative values require quieter gaps.')
    field(detection,'Minimum gap · sec',app.gap,'Minimum length of a quiet gap used to propose a yellow song split.')
    field(detection,'Minimum song · sec',app.minimum,'Shortest song allowed by automatic detection. Run Detect songs after changing these settings.')
    mixing = group('TRIM & TRANSITIONS')
    hint(ttk.Checkbutton(mixing,text='Trim near-silence',variable=app.trim_silence,style='Property.TCheckbutton'),'Trim quiet samples from song edges before creating fade clips.').pack(anchor='w',padx=4)
    field(mixing,'Trim threshold · dB',app.trim_threshold,'Audio below this level is removed from song edges when trimming is enabled.')
    field(mixing,'Overlap · sec',app.overlap,'How many seconds adjacent output song tracks overlap. Must be shorter than either song.')
    field(mixing,'Fade clips · sec',app.fade,'Duration of separate fade-in and fade-out clips. The first song has no fade-in; the last has no fade-out.')
    volume = group('VOLUME & PREVIEW')
    field(volume,'Section / preview · sec',app.duck_seconds,'Duration of new middle-click green sections and right-click source audio previews.')
    field(volume,'Volume reduction · %',app.duck_reduction,'Reduction for new green sections. 90% leaves 10% amplitude; 100% silences the section.')
    selected = group('SELECTED SPLIT')
    field(selected,'Source time',app.time,'Seconds, MM:SS or HH:MM:SS. Use Add split or Move start to apply this source time.')
    app.duration_entry = field(selected,'Duration',app.song_duration,'Source duration in seconds, MM:SS or HH:MM:SS. Enter or leave the field to move the ending split. Shortening the last song creates a remaining song.')
    app.title_entry = field(selected,'Title',app.song_name,'Song title for this track and all its fade and green clips. Enter or leave the field to apply.',wide=True)
    for widget,callback in ((app.duration_entry,app.apply_song_duration),(app.title_entry,app.apply_song_title)):
        widget.bind('<Return>',lambda event,apply=callback:(apply(), 'break')[1])
        widget.bind('<FocusOut>',callback)
    appearance = group('APPEARANCE')
    app.theme_picker = ttk.Combobox(appearance,textvariable=app.theme,values=list(THEMES),state='readonly',style='Property.TCombobox',font=('Segoe UI',9))
    app.theme_picker.pack(fill='x',padx=2)
    hint(app.theme_picker,'Choose the remembered Light Owl or Dark Owl appearance.')
    notes_frame = ttk.Frame(main,padding=(0,4,8,0))
    main.add(notes_frame,weight=2)
    ttk.Label(notes_frame,text='Notes',style='Section.TLabel').pack(anchor='w',pady=(0,3))
    notes_body = ttk.Frame(notes_frame)
    notes_body.pack(fill='both',expand=True)
    app.notes = tk.Text(notes_body,height=8,wrap='word',state='disabled',relief='flat',padx=6,pady=5,font=('Segoe UI',9))
    notes_scroll = ttk.Scrollbar(notes_body,command=app.notes.yview)
    notes_scroll.pack(side='right',fill='y')
    app.notes.configure(yscrollcommand=notes_scroll.set)
    app.notes.pack(fill='both',expand=True)
    hint(app.notes,'Processing progress, saved file paths and errors. Scroll to review earlier messages.')
    hint(app.table,'Select a song to edit its starting yellow boundary. Times refer to the original source.')
    app.status.trace_add('write',lambda *args:app.append_note())
    build_menus(app,root)
    build_toolbar(app)
    apply_theme(app)
    app.status.set('Import a project or FLAC from File. Left: yellow split · Middle: green volume section · Right: preview · Shift-left: remove. Ctrl+wheel or Ctrl+plus/minus: zoom.')



def build_menus(app,root):
    app.menus,app.menu_actions,app.action_commands = [],[],{}
    bar = tk.Menu(root,tearoff=False)
    root.configure(menu=bar)
    app.menus.append(bar)
    def menu(label):
        value = tk.Menu(bar,tearoff=False)
        bar.add_cascade(label=label,menu=value)
        app.menus.append(value)
        return value
    def action(menu,key,label,shortcut,command,category='project',bindings=()):
        app.action_commands[key] = (command,category)
        menu.add_command(label=label,accelerator=shortcut,command=lambda:app.invoke_action(key))
        app.menu_actions.append((menu,menu.index('end'),key))
        for binding in bindings:
            root.bind(binding,lambda event,action_key=key:app.keyboard_action(action_key,event))
    file = menu('File')
    action(file,'import_project','Import project…','Ctrl+O',app.browse,'idle',('<Control-o>',))
    action(file,'import_flac','Import Flac…','Ctrl+I',app.convert_flac,'idle',('<Control-i>',))
    file.add_separator()
    action(file,'save','Save processed project','Ctrl+S',app.save,bindings=('<Control-s>',))
    action(file,'audacity','Open in Audacity','Ctrl+Enter',app.open_in_audacity,'output',('<Control-Return>',))
    action(file,'choose_audacity','Choose Audacity program…','Ctrl+Shift+Enter',lambda:app.open_in_audacity(force_choose=True),'output',('<Control-Shift-Return>',))
    file.add_separator()
    action(file,'exit','Exit','Alt+F4',app.close,'always')
    edit = menu('Edit')
    action(edit,'detect','Detect songs','Ctrl+D',app.analyze,bindings=('<Control-d>',))
    edit.add_separator()
    action(edit,'add','Add yellow split at source time','Ctrl+B',app.add_split,bindings=('<Control-b>',))
    action(edit,'move','Move selected song start','Ctrl+M',app.move_split,bindings=('<Control-m>',))
    action(edit,'remove','Remove selected song start','Delete',app.remove_split,bindings=('<Delete>',))
    action(edit,'clear_green','Clear green sections','Ctrl+Shift+G',app.clear_volume_sections,bindings=('<Control-Shift-G>',))
    edit.add_separator()
    action(edit,'stop','Stop preview','Esc',app.stop_preview,'always',('<Escape>',))
    view = menu('View')
    action(view,'zoom_in','Zoom in','Ctrl++',lambda:app.zoom_timeline(1.25),bindings=('<Control-plus>','<Control-equal>','<Control-KP_Add>'))
    action(view,'zoom_out','Zoom out','Ctrl+-',lambda:app.zoom_timeline(.8),bindings=('<Control-minus>','<Control-KP_Subtract>'))
    action(view,'fit','Fit recording','Ctrl+0',app.fit_timeline,bindings=('<Control-0>',))
    theme = tk.Menu(view,tearoff=False)
    view.add_cascade(label='Theme',menu=theme)
    app.menus.append(theme)
    for name in THEMES:
        theme.add_radiobutton(label=name,variable=app.theme,value=name)
    help_menu = menu('Help')
    action(help_menu,'help','Documentation','F1',lambda:show_documentation(app),'always',('<F1>',))
    action(help_menu,'about','About WillTrack…','',lambda:show_about(app),'always')


def apply_theme(app):
    palette = THEMES[app.theme.get()]
    app.palette = palette
    style = app.style
    style.configure('.',background=palette['bg'],foreground=palette['text'],font=('Segoe UI',10),bordercolor=palette['border'])
    style.configure('TFrame',background=palette['bg'])
    style.configure('TLabel',background=palette['bg'],foreground=palette['text'])
    style.configure('Brand.TLabel',font=('Segoe UI',23,'bold'),foreground=palette['accent'])
    style.configure('Section.TLabel',font=('Segoe UI',11,'bold'))
    style.configure('Muted.TLabel',foreground=palette['muted'])
    style.configure('TLabelframe',background=palette['bg'],bordercolor=palette['border'],lightcolor=palette['border'],darkcolor=palette['border'])
    style.configure('TLabelframe.Label',background=palette['bg'],foreground=palette['accent'],font=('Segoe UI',9,'bold'))
    style.configure('TEntry',fieldbackground=palette['entry'],foreground=palette['text'],insertcolor=palette['text'],bordercolor=palette['border'],lightcolor=palette['border'],darkcolor=palette['border'],padding=5)
    style.map('TEntry',fieldbackground=[('readonly',palette['panel']),('disabled',palette['panel'])],foreground=[('disabled',palette['muted'])])
    style.configure('TCombobox',fieldbackground=palette['entry'],foreground=palette['text'],arrowcolor=palette['text'],padding=5)
    style.map('TCombobox',fieldbackground=[('readonly',palette['entry'])],selectbackground=[('readonly',palette['entry'])],selectforeground=[('readonly',palette['text'])])
    style.configure('TCheckbutton',background=palette['bg'],foreground=palette['text'])
    style.map('TCheckbutton',background=[('active',palette['panel'])])
    style.configure('Treeview',background=palette['panel'],fieldbackground=palette['panel'],foreground=palette['text'],font=('Segoe UI',9),rowheight=font.Font(family='Segoe UI',size=9).metrics('linespace')+2,borderwidth=0,lightcolor=palette['border'],darkcolor=palette['border'])
    style.map('Treeview',background=[('selected',palette['selection'])],foreground=[('selected',palette['text'])])
    style.configure('Treeview.Heading',background=palette['entry'],foreground=palette['muted'],padding=3,font=('Segoe UI',9,'bold'))
    style.map('Treeview.Heading',background=[('active',palette['selection'])])
    style.configure('Toolbar.TButton',padding=(10,7),background=palette['entry'],foreground=palette['text'],bordercolor=palette['border'],lightcolor=palette['border'],darkcolor=palette['border'])
    style.map('Toolbar.TButton',background=[('active',palette['selection']),('disabled',palette['bg'])],foreground=[('disabled',palette['muted'])])
    style.configure('Primary.Toolbar.TButton',foreground=palette['bg'],background=palette['accent'])
    style.map('Primary.Toolbar.TButton',background=[('disabled',palette['entry']),('active',palette['wave'])],foreground=[('disabled',palette['muted'])])
    style.configure('TScrollbar',background=palette['border'],troughcolor=palette['bg'],arrowcolor=palette['muted'])
    style.configure('Property.TLabel',font=('Segoe UI',9))
    style.configure('Category.TLabel',font=('Segoe UI',8,'bold'),background=palette['entry'],foreground=palette['accent'])
    style.configure('Property.TEntry',font=('Segoe UI',9),padding=1)
    style.configure('Property.TCheckbutton',font=('Segoe UI',9),padding=0)
    style.configure('Property.TCombobox',font=('Segoe UI',9),padding=1)
    app.root.configure(background=palette['bg'])
    app.canvas.configure(background=palette['panel'],highlightbackground=palette['border'])
    app.property_canvas.configure(background=palette['bg'])
    app.notes.configure(background=palette['panel'],foreground=palette['text'],insertbackground=palette['text'])
    app.root.option_add('*TCombobox*Listbox.background',palette['entry'])
    app.root.option_add('*TCombobox*Listbox.foreground',palette['text'])
    for menu in app.menus:
        menu.configure(background=palette['panel'],foreground=palette['text'],activebackground=palette['selection'],activeforeground=palette['text'],disabledforeground=palette['muted'])
    for name in ('documentation_window','about_window'):
        window = getattr(app,name,None)
        if window is not None and window.winfo_exists():
            window.refresh_theme()
    app.schedule_draw()


def draw_timeline(app,format_time):
    canvas = app.canvas
    canvas.delete('all')
    visible,height = max(1,canvas.winfo_width()),max(1,canvas.winfo_height())
    width = visible*app.zoom
    region = (0,0,width,height)
    if app._scroll_region!=region:
        app._scroll_region = region
        canvas.configure(scrollregion=region)
    app.zoom_text.set(f'{app.zoom:.0%}')
    colors = app.palette
    if not app.project:
        canvas.create_text(24,30,text='Import a project to explore its waveform',anchor='w',fill=colors['muted'])
        return
    duration = app.project.end-app.project.start
    if duration<=0:
        return
    left,right = canvas.canvasx(0),canvas.canvasx(visible)
    for section in app.duck_regions:
        x0 = (section['start']-app.project.start)/duration*width
        x1 = (section['end']-app.project.start)/duration*width
        canvas.create_rectangle(x0,0,x1,height,fill=colors['green_fill'],outline=colors['green'],width=2)
        if x1>=left and x0<=right:
            canvas.create_text(max(x0+6,left+6),height-12,text=f"−{section['reduction']:g}%",anchor='sw',fill=colors['green'])
    center = height/2
    canvas.create_line(left,center,right,center,fill=colors['border'])
    if app.levels is not None:
        import numpy as np
        for x in range(max(0,int(left)//2*2),min(math.ceil(width),math.ceil(right))+1,2):
            a,b = int(x/width*len(app.levels)),min(len(app.levels),max(int((x+2)/width*len(app.levels)),int(x/width*len(app.levels))+1))
            amplitude = min(1,float(app.levels[a:b].max()))*(height/2-35) if b>a else 0
            canvas.create_line(x,center-amplitude,x,center+amplitude,fill=colors['wave'])
    for cut in app.cuts:
        x = (cut-app.project.start)/duration*width
        canvas.create_line(x,0,x,height,fill=colors['yellow'],width=2)
    points = [app.project.start]+app.cuts+[app.project.end]
    label_font = font.nametofont('TkDefaultFont')
    for index,(a,b) in enumerate(zip(points,points[1:])):
        x0,x1 = (a-app.project.start)/duration*width,(b-app.project.start)/duration*width
        room = min(x1,right)-max(x0,left)-12
        if room>40:
            title = f'{index+1:02d} {app.song_title(index)}'
            while title and label_font.measure(title)>room:
                title = title[:-1]
            canvas.create_text(max(x0,left)+6,height-6,text=title,anchor='sw',fill=colors['yellow'],tags='song_title')
    label_width = font.nametofont('TkDefaultFont').measure(format_time(app.project.end))
    ticks = max(2,min(9,int(visible/max(180,label_width*1.7))+1))
    for index in range(ticks):
        x = left+(right-left)*index/(ticks-1)
        seconds = app.project.start+min(1,x/width)*duration
        canvas.create_text(x+(6 if index==0 else -6 if index==ticks-1 else 0),10,text=format_time(seconds),anchor='nw' if index==0 else 'ne' if index==ticks-1 else 'n',fill=colors['muted'])


class ToolTip:
    """Delayed shortcut hints, dismissed before invoking any action."""
    def __init__(self,widget,text,app,delay=8000):
        self.widget,self.text,self.app = widget,text,app
        self.timer,self.window = None,None
        self.delay = delay
        widget.bind('<Enter>',self.enter)
        for event in ('<Leave>','<ButtonPress>','<FocusOut>','<Destroy>'):
            widget.bind(event,self.hide,add='+')

    def enter(self,event=None):
        self.hide()
        self.timer = self.app.root.after(self.delay,self.show)

    def show(self):
        self.timer = None
        self.window = tk.Toplevel(self.widget)
        self.window.overrideredirect(True)
        self.window.attributes('-topmost',True)
        label = tk.Label(self.window,text=self.text() if callable(self.text) else self.text,wraplength=550,justify='left',padx=9,pady=6,bg=self.app.palette['selection'],fg=self.app.palette['text'],font=('Segoe UI',9))
        label.pack()
        self.window.update_idletasks()
        x = min(self.widget.winfo_rootx(),self.widget.winfo_screenwidth()-self.window.winfo_reqwidth()-8)
        y = self.widget.winfo_rooty()+self.widget.winfo_height()+5
        self.window.geometry(f'+{max(0,x)}+{max(0,y)}')

    def hide(self,event=None):
        if self.timer is not None:
            self.app.root.after_cancel(self.timer)
            self.timer = None
        if self.window is not None:
            self.window.destroy()
            self.window = None


def build_toolbar(app):
    app.toolbar_buttons = {}
    groups = [
        [('import_project','↥  Project','Import project · Ctrl+O'),('import_flac','↥  Flac','Import Flac · Ctrl+I')],
        [('save','Save project','Save processed project · Ctrl+S'),('audacity','Open in Audacity','Open saved project · Ctrl+Enter; Shift-click to choose Audacity')],
        [('detect','Detect songs','Detect songs · Ctrl+D'),('help','?  Guide','Documentation · F1')],
        [('add','+  Split','Add yellow split at entered source time · Ctrl+B'),('move','Move start','Move selected song start · Ctrl+M'),('remove','Remove start','Remove selected song start · Delete')],
        [('clear_green','Clear green','Clear green volume sections · Ctrl+Shift+G'),('stop','■  Stop','Stop audio preview · Esc')],
        [('zoom_out','−','Zoom out · Ctrl+-'),('zoom_in','+','Zoom in · Ctrl++'),('fit','Fit','Fit recording · Ctrl+0')],
    ]
    for index,items in enumerate(groups):
        group = ttk.Frame(app.toolbar_frame)
        group.grid(row=index//3,column=index%3,sticky='w',padx=(0,16),pady=(0,6))
        for key,label,hint in items:
            button = ttk.Button(group,text=label,width=3 if key in ('zoom_in','zoom_out') else None,style='Primary.Toolbar.TButton' if key=='save' else 'Toolbar.TButton',command=lambda action=key:app.invoke_action(action))
            button.pack(side='left',padx=(0,4))
            if key=='audacity':
                def shifted(event):
                    if app.action_enabled('choose_audacity'):
                        app.invoke_action('choose_audacity')
                    return 'break'
                button.bind('<Shift-Button-1>',shifted)
            app.toolbar_buttons[key] = button
            app.tooltips.append(ToolTip(button,hint,app))

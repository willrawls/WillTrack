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
    app.workspace = ttk.Panedwindow(shell,orient='horizontal')
    app.workspace.pack(fill='both',expand=True)
    main = ttk.Frame(app.workspace,padding=(0,0,14,0))
    properties = ttk.Frame(app.workspace,width=330)
    app.workspace.add(main,weight=4)
    app.workspace.add(properties,weight=1)
    main.columnconfigure(0,weight=1)
    main.rowconfigure(1,weight=3)
    main.rowconfigure(4,weight=2)
    title = ttk.Frame(main)
    title.grid(row=0,column=0,sticky='ew',pady=(0,8))
    ttk.Label(title,text='Split editor',style='Section.TLabel').pack(side='left')
    app.zoom_text = tk.StringVar(value='100%')
    ttk.Label(title,textvariable=app.zoom_text,style='Muted.TLabel').pack(side='right')
    app.canvas = tk.Canvas(main,height=260,highlightthickness=0,xscrollincrement=1)
    app.canvas.grid(row=1,column=0,sticky='nsew')
    app.timeline_scroll = ttk.Scrollbar(main,orient='horizontal',command=app.scroll_timeline)
    app.timeline_scroll.grid(row=2,column=0,sticky='ew',pady=(2,12))
    app.canvas.configure(xscrollcommand=app.timeline_scrolled)
    app.canvas.bind('<Configure>',lambda event:app.schedule_draw())
    app.canvas.bind('<Button-1>',app.add_from_canvas)
    app.canvas.bind('<Button-2>',app.add_volume_from_canvas)
    app.canvas.bind('<Button-3>',app.preview_from_canvas)
    app.canvas.bind('<Control-MouseWheel>',app.zoom_wheel)
    app.canvas.bind('<MouseWheel>',app.pan_wheel)
    app.canvas.bind('<Control-Button-4>',lambda event:app.zoom_timeline(1.25,event))
    app.canvas.bind('<Control-Button-5>',lambda event:app.zoom_timeline(.8,event))
    ttk.Label(main,text='Songs',style='Section.TLabel').grid(row=3,column=0,sticky='w',pady=(0,8))
    tableframe = ttk.Frame(main)
    tableframe.grid(row=4,column=0,sticky='nsew')
    app.table = ttk.Treeview(tableframe,columns=('song','start','end','duration'),show='headings',selectmode='browse',height=5)
    for key,label,width in [('song','TRACK',150),('start','SOURCE START',115),('end','SOURCE END',115),('duration','DURATION',105)]:
        app.table.heading(key,text=label)
        app.table.column(key,width=width,minwidth=85,anchor='w')
    app.table.pack(side='left',fill='both',expand=True)
    table_scroll = ttk.Scrollbar(tableframe,orient='vertical',command=app.table.yview)
    table_scroll.pack(side='right',fill='y')
    app.table.configure(yscrollcommand=table_scroll.set)
    app.table.bind('<<TreeviewSelect>>',app.select_song)
    ttk.Label(properties,text='Properties',style='Section.TLabel').pack(anchor='w',pady=(0,8))
    propbody = ttk.Frame(properties)
    propbody.pack(fill='both',expand=True)
    app.property_canvas = tk.Canvas(propbody,highlightthickness=0,width=330)
    app.property_canvas.pack(side='left',fill='both',expand=True)
    prop_scroll = ttk.Scrollbar(propbody,orient='vertical',command=app.property_canvas.yview)
    prop_scroll.pack(side='right',fill='y')
    app.property_canvas.configure(yscrollcommand=prop_scroll.set)
    inner = ttk.Frame(app.property_canvas)
    prop_window = app.property_canvas.create_window(0,0,window=inner,anchor='nw')
    inner.bind('<Configure>',lambda event:app.property_canvas.configure(scrollregion=app.property_canvas.bbox('all')))
    app.property_canvas.bind('<Configure>',lambda event:app.property_canvas.itemconfigure(prop_window,width=event.width))
    def group(label):
        frame = ttk.LabelFrame(inner,text=label,padding=12)
        frame.pack(fill='x',pady=(0,10),padx=(0,6))
        return frame
    def field(parent,label,var):
        row = ttk.Frame(parent)
        row.pack(fill='x',pady=4)
        ttk.Label(row,text=label).pack(side='left')
        entry = ttk.Entry(row,textvariable=var,width=9,justify='right')
        entry.pack(side='right')
        return entry
    files = group('PROJECT')
    ttk.Label(files,text='Source project',style='Muted.TLabel').pack(anchor='w')
    app.source_entry = ttk.Entry(files,textvariable=app.path,state='readonly')
    app.source_entry.pack(fill='x',pady=(4,10))
    ttk.Label(files,text='Saves to',style='Muted.TLabel').pack(anchor='w')
    app.destination_entry = ttk.Entry(files,textvariable=app.destination)
    app.destination_entry.pack(fill='x',pady=(4,0))
    detection = group('SONG DETECTION')
    field(detection,'Silence threshold · dB',app.threshold)
    field(detection,'Minimum gap · sec',app.gap)
    field(detection,'Minimum song · sec',app.minimum)
    mixing = group('TRIM & TRANSITIONS')
    ttk.Checkbutton(mixing,text='Trim near-silence',variable=app.trim_silence).pack(anchor='w',pady=(0,4))
    field(mixing,'Trim threshold · dB',app.trim_threshold)
    field(mixing,'Overlap · sec',app.overlap)
    field(mixing,'Fade clips · sec',app.fade)
    volume = group('VOLUME & PREVIEW')
    field(volume,'Section / preview · sec',app.duck_seconds)
    field(volume,'Volume reduction · %',app.duck_reduction)
    selected = group('SELECTED SPLIT')
    field(selected,'Source time',app.time)
    appearance = group('APPEARANCE')
    app.theme_picker = ttk.Combobox(appearance,textvariable=app.theme,values=list(THEMES),state='readonly')
    app.theme_picker.pack(fill='x')
    notes_frame = ttk.Frame(shell)
    notes_frame.pack(fill='x',pady=(12,0))
    ttk.Label(notes_frame,text='Notes',style='Section.TLabel').pack(anchor='w',pady=(0,6))
    app.notes = tk.Text(notes_frame,height=4,wrap='word',state='disabled',relief='flat',padx=10,pady=8,font=('Segoe UI',10))
    app.notes.pack(fill='x')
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
    style.configure('Treeview',background=palette['panel'],fieldbackground=palette['panel'],foreground=palette['text'],rowheight=font.nametofont('TkDefaultFont').metrics('linespace')+12,borderwidth=0,lightcolor=palette['border'],darkcolor=palette['border'])
    style.map('Treeview',background=[('selected',palette['selection'])],foreground=[('selected',palette['text'])])
    style.configure('Treeview.Heading',background=palette['entry'],foreground=palette['muted'],padding=8,font=('Segoe UI',9,'bold'))
    style.map('Treeview.Heading',background=[('active',palette['selection'])])
    style.configure('Toolbar.TButton',padding=(10,7),background=palette['entry'],foreground=palette['text'],bordercolor=palette['border'],lightcolor=palette['border'],darkcolor=palette['border'])
    style.map('Toolbar.TButton',background=[('active',palette['selection']),('disabled',palette['bg'])],foreground=[('disabled',palette['muted'])])
    style.configure('Primary.Toolbar.TButton',foreground=palette['bg'],background=palette['accent'])
    style.map('Primary.Toolbar.TButton',background=[('disabled',palette['entry']),('active',palette['wave'])],foreground=[('disabled',palette['muted'])])
    style.configure('TScrollbar',background=palette['border'],troughcolor=palette['bg'],arrowcolor=palette['muted'])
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
    label_width = font.nametofont('TkDefaultFont').measure(format_time(app.project.end))
    ticks = max(2,min(9,int(visible/max(180,label_width*1.7))+1))
    for index in range(ticks):
        x = left+(right-left)*index/(ticks-1)
        seconds = app.project.start+min(1,x/width)*duration
        canvas.create_text(x+(6 if index==0 else -6 if index==ticks-1 else 0),10,text=format_time(seconds),anchor='nw' if index==0 else 'ne' if index==ticks-1 else 'n',fill=colors['muted'])


class ToolTip:
    """Delayed shortcut hints, dismissed before invoking any action."""
    def __init__(self,widget,text,app):
        self.widget,self.text,self.app = widget,text,app
        self.timer,self.window = None,None
        widget.bind('<Enter>',self.enter)
        for event in ('<Leave>','<ButtonPress>','<FocusOut>','<Destroy>'):
            widget.bind(event,self.hide,add='+')

    def enter(self,event=None):
        self.hide()
        self.timer = self.widget.after(550,self.show)

    def show(self):
        self.timer = None
        self.window = tk.Toplevel(self.widget)
        self.window.overrideredirect(True)
        self.window.attributes('-topmost',True)
        label = tk.Label(self.window,text=self.text,padx=9,pady=6,bg=self.app.palette['selection'],fg=self.app.palette['text'],font=('Segoe UI',9))
        label.pack()
        self.window.update_idletasks()
        x = min(self.widget.winfo_rootx(),self.widget.winfo_screenwidth()-self.window.winfo_reqwidth()-8)
        y = self.widget.winfo_rooty()+self.widget.winfo_height()+5
        self.window.geometry(f'+{max(0,x)}+{max(0,y)}')

    def hide(self,event=None):
        if self.timer is not None:
            self.widget.after_cancel(self.timer)
            self.timer = None
        if self.window is not None:
            self.window.destroy()
            self.window = None


def build_toolbar(app):
    app.toolbar_buttons = {}
    app.tooltips = []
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

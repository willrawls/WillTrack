"""Offline, indexed user guide and About window."""
import tkinter as tk
from tkinter import ttk

VERSION = '0.5.0'
PAGES = {
    'Contents': ('WillTrack documentation',
        'Turn a long recording into individual song tracks with trimmed edges, fades and overlapping transitions. Your original project and FLAC stay intact; edits go into a separate processed project.\n\n'
        'Start with Quick start, then use the topics on the left for details. This guide is available offline.\n\n'
        'Quick start — import, review, refine and save.\n\n'
        'Song splits — automatic detection and yellow boundaries.\n\n'
        'Secondary splits — green volume sections and fade clips.\n\n'
        'Properties & saving — settings, output files and Audacity.\n\n'
        'Mouse & keyboard — editing, preview and navigation.\n\n'
        'Command line — batch import, processing and property overrides.'),
    'Quick start': ('From recording to finished mix',
        '1. Import a source\nUse Import project (Ctrl+O) for an original .aup4, or Import Flac (Ctrl+I). FLAC import creates an unprocessed -import.aup4 project before loading it. Keep projects closed in Audacity while WillTrack processes them.\n\n'
        '2. Let song detection finish\nOne second after a successful import/load, WillTrack looks for quiet gaps. Watch Notes for progress and errors. The yellow lines mark proposed song boundaries; the Songs list shows the resulting source ranges.\n\n'
        '3. Review and refine\nZoom in, right-click to listen, add yellow splits with left-click, and remove unwanted splits with Shift-left-click. Adjust detection properties and run Detect songs again if needed; this replaces the yellow boundaries.\n\n'
        '4. Reduce unwanted sounds\nMiddle-click to mark a green volume section. Set its duration and reduction in Properties before adding it. Right-click preview plays the original source so you can identify the sound.\n\n'
        '5. Save and listen\nCheck trim, overlap, fades and Saves to. Choose Save processed project (Ctrl+S), then Open in Audacity (Ctrl+Enter). Saving creates the actual song tracks, trims, fades and volume clips. Listen to the transitions in Audacity before considering the mix finished.'),
    'Song splits': ('Automatic detection & yellow song splits',
        'Yellow boundaries divide the recording into songs. Each song becomes its own track when saved. Times in the editor and Songs list refer to the original source, even when output tracks move to overlap.\n\n'
        'Silence threshold (dB) defines what counts as quiet. A more negative threshold requires quieter audio; a less negative value treats more audio as quiet. Minimum gap controls how long quiet audio must last. Minimum song prevents very short detected songs. Detection proposes boundaries; it cannot reliably recognize every musical transition.\n\n'
        'Left-click to add a yellow boundary. Shift-left-click near a yellow line to remove it and join the neighboring songs. For exact timing, enter seconds, MM:SS or HH:MM:SS under Selected Split, then use Add split. Select a song after the first and use Move start or Remove start to change its starting boundary.\n\n'
        'Select a song to edit Duration or Title under Selected Split. Press Enter or leave the field to apply. Duration accepts seconds, MM:SS or HH:MM:SS and moves the song’s ending boundary, changing the following song too. It cannot cross the following song’s end. Shortening the final song creates a new song for the remaining audio. Longer durations cannot extend beyond the source. These are source durations before trimming and overlap.\n\n'
        'Title updates the table, timeline label, saved track names and every fade/body/green clip in that song. Custom titles are remembered per source starting boundary. Moving a boundary keeps the following title with its song; removing a boundary keeps the left song title. Detection regenerates boundaries, so a previously named start that no longer matches uses its default Song name. Split edits themselves are committed to the processed project on Save.\n\n'
        'Detect songs recalculates the yellow boundaries using the current settings. Review them again afterwards. It does not clear green volume sections.'),
    'Secondary splits': ('Green volume sections & automatic fade clips',
        'Secondary splits create smaller clips within a song rather than new songs. There are two kinds: green volume sections you mark, and transition fade clips created during saving.\n\n'
        'Green volume sections\nMiddle-click marks a section beginning at that source time. The default is 5 seconds with a 90% amplitude reduction, leaving 10% of the original amplitude. Change Section / preview and Volume reduction before marking another section. A section must fit within the source. Existing sections retain their own values.\n\n'
        'Saving splits the song clip at the section edges and colors the reduced section green in Audacity. Overlapping sections use the strongest reduction. Shift-left-click inside a green section removes it; a nearby yellow line takes priority. Clear green removes all green sections (Ctrl+Shift+G).\n\n'
        'Fade clips and transitions\nDuring saving, WillTrack first trims near-silence at each song edge if enabled. It then splits off the first fade-duration seconds of every song after the first and applies a fade-in. It splits off the last fade-duration seconds of every song before the last and applies a fade-out. The default duration is 2 seconds. These are separate clips on the song track.\n\n'
        'Adjacent song tracks overlap by the configured amount (default 4 seconds). Overlap and fade duration are independent; preview the saved result in Audacity to judge their combination. A green section crossing a fade keeps the fade ramp and also applies its volume reduction.'),
    'Properties & saving': ('Settings, output protection & Audacity',
        'The compact Properties pane below the full-width split editor groups source/output paths, detection, trim/transitions, volume/preview, selected split time and appearance. Scroll this pane to reach lower groups. Hover over a property for eight seconds to read its explanation or full file path. Valid settings, theme choice, output paths and green sections are remembered between runs. Yellow split edits take effect in the processed project when you save.\n\n'
        'Trim threshold determines which quiet samples are removed from song edges before fades are made. Disable Trim near-silence to retain those edges. Overlap moves adjacent output song tracks together; it does not change the source-time editor.\n\n'
        'The Source project is read-only and must be unprocessed. Generated WillTrack outputs cannot be imported as sources. Saves to is editable and remembered for that source. The default output is Projects\\<username>\\<name>-<username>.aup4. If the selected output already exists, a timestamped version is created rather than overwriting it. The field then points to the newly saved file.\n\n'
        'Open in Audacity opens the file shown under Saves to once it exists. On first use, choose the Audacity executable. Hold Shift while clicking the toolbar button, or use File → Choose Audacity program (Ctrl+Shift+Enter), to choose it again. The executable path is remembered.\n\n'
        'Use Dark Owl or Light Owl in Appearance or View → Theme. Notes at the bottom contains processing feedback and errors. FLAC conversion requires FFmpeg; WAV preview uses Windows playback and plays source samples before WillTrack fades/reductions, without rendering source realtime effects or clip envelopes.'),
    'Command line': ('Batch processing with wtrack.py',
        'Run without opening the workspace:\npy wtrack.py recording.aup4\n\nOr import FLAC and process it:\npy wtrack.py recording.flac --property \"overlap=3\" --property \"fade_seconds=2\" --open\n\nUse --no-split to skip song detection and save one song (trimming and any remembered green sections still apply). Use --output \"C:\\path\\result.aup4\" for a custom output. The default follows the GUI username/subfolder and timestamp conventions, including a remembered output path for that source. --open launches the saved result in Audacity, asking for its executable if needed.\n\nRepeat --property X=Y for per-run overrides. --list-properties shows accepted names. Settings default to the GUI preferences; command-line property overrides do not change those preferences. Green sections already remembered for the source are applied.\n\nThe original keyword syntax also works: NoSplit, Property \"X=Y\", Output \"path.aup4\" and Open. With pip installation, wtrack is available as a console command. Exit codes: 0 success, 1 processing failure, 2 invalid command syntax, 130 interrupted.'),
    'Mouse & keyboard': ('Editing & navigation reference',
        'Left-click: add yellow song split.\nMiddle-click: add green volume section.\nRight-click: preview source audio for Section / preview seconds.\nShift-left-click: remove a nearby yellow split or green section.\n\n'
        'Ctrl+wheel: zoom around the pointer.\nCtrl++ / Ctrl+-: zoom around the view center.\nCtrl+0: fit the entire recording.\nScrollbar or ordinary wheel: pan horizontally.\n\n'
        'Ctrl+O: Import project\nCtrl+I: Import Flac\nCtrl+S: Save processed project\nCtrl+Enter: Open in Audacity\nCtrl+Shift+Enter: Choose Audacity program\nCtrl+D: Detect songs\nCtrl+B: Add yellow split at the entered source time\nCtrl+M: Move selected song start to the entered time\nDelete: Remove selected song start (outside text fields)\nCtrl+Shift+G: Clear green sections\nEsc: Stop preview in the main workspace\nF1: Documentation\n\n'
        'Toolbar buttons use the same actions and enabled states as the menus. Hover over a toolbar button to see its description and shortcut. Tab moves between controls; Enter or Space activates a focused button. In help windows, Esc closes the window.'),
}


def show_documentation(app):
    existing = getattr(app,'documentation_window',None)
    if existing is not None and existing.winfo_exists():
        existing.show_page('Contents')
        existing.lift()
        existing.focus_set()
        return existing
    window = tk.Toplevel(app.root)
    app.documentation_window = window
    window.title('WillTrack — Documentation')
    window.geometry('860x620')
    window.minsize(640,420)
    window.transient(app.root)
    window.bind('<Escape>',lambda event:window.destroy())
    shell = ttk.Frame(window,padding=20)
    shell.pack(fill='both',expand=True)
    ttk.Label(shell,text='Documentation',style='Brand.TLabel').pack(anchor='w',pady=(0,16))
    footer = ttk.Frame(shell)
    footer.pack(side='bottom',fill='x',pady=(16,0))
    ttk.Button(footer,text='Contents',command=lambda:window.show_page('Contents')).pack(side='left')
    ttk.Button(footer,text='Close',command=window.destroy).pack(side='right')
    body = ttk.Frame(shell)
    body.pack(fill='both',expand=True)
    navigation = ttk.Treeview(body,show='tree',selectmode='browse',height=6)
    navigation.column('#0',width=175,stretch=False)
    navigation.pack(side='left',fill='y',padx=(0,16))
    article = ttk.Frame(body)
    article.pack(side='left',fill='both',expand=True)
    title = ttk.Label(article,style='Section.TLabel',wraplength=500)
    title.pack(anchor='w',pady=(0,12))
    article.bind('<Configure>',lambda event:title.configure(wraplength=max(100,event.width)))
    text = tk.Text(article,wrap='word',padx=14,pady=14,relief='flat',font=('Segoe UI',11),spacing3=6)
    scroll = ttk.Scrollbar(article,command=text.yview)
    scroll.pack(side='right',fill='y')
    text.configure(yscrollcommand=scroll.set)
    text.pack(fill='both',expand=True)
    for topic in PAGES:
        navigation.insert('','end',iid=topic,text=topic)
    def render(topic):
        heading,content = PAGES[topic]
        title.configure(text=heading)
        text.configure(state='normal')
        text.delete('1.0','end')
        text.insert('1.0',content)
        text.configure(state='disabled')
        text.yview_moveto(0)
        window.current_page = topic
    def show_page(topic):
        navigation.selection_set(topic)
        navigation.focus(topic)
        render(topic)
    navigation.bind('<<TreeviewSelect>>',lambda event:render(navigation.selection()[0]) if navigation.selection() else None)
    window.show_page = show_page
    window.article = text
    window.refresh_theme = lambda:theme_window(window,text,app.palette)
    window.refresh_theme()
    show_page('Contents')
    return window


def theme_window(window,text,palette):
    window.configure(background=palette['bg'])
    text.configure(background=palette['panel'],foreground=palette['text'],selectbackground=palette['selection'],selectforeground=palette['text'])


def show_about(app):
    existing = getattr(app,'about_window',None)
    if existing is not None and existing.winfo_exists():
        existing.lift()
        existing.focus_set()
        return existing
    window = tk.Toplevel(app.root)
    app.about_window = window
    window.title('About WillTrack')
    window.resizable(False,False)
    window.transient(app.root)
    window.bind('<Escape>',lambda event:window.destroy())
    frame = ttk.Frame(window,padding=28)
    frame.pack(fill='both',expand=True)
    ttk.Label(frame,text='WillTrack',style='Brand.TLabel').pack(anchor='w')
    ttk.Label(frame,text=f'Version {VERSION}  •  By William Rawls',style='Muted.TLabel').pack(anchor='w',pady=(4,18))
    ttk.Label(frame,text='Prepare long recordings as individual song tracks.\nTrim quiet edges, shape fades, overlap transitions\nand reduce unwanted sounds while preserving your source.',justify='left').pack(anchor='w')
    ttk.Label(frame,text='github.com/willrawls/WillTrack',style='Muted.TLabel').pack(anchor='w',pady=(18,20))
    actions = ttk.Frame(frame)
    actions.pack(fill='x')
    ttk.Button(actions,text='Documentation',command=lambda:show_documentation(app)).pack(side='left')
    close = ttk.Button(actions,text='Close',command=window.destroy)
    close.pack(side='right')
    close.focus_set()
    window.refresh_theme = lambda:window.configure(background=app.palette['bg'])
    window.refresh_theme()
    return window

"""サイドバーUI構築"""
import tkinter as tk


def build_sidebar(app, inner):
    """サイドバーの全ウィジェットを構築し、必要な参照を app に設定する。"""
    sbg, sfg = '#2b2b2b', '#dddddd'

    # Mode
    mf = tk.LabelFrame(inner, text="Edit Mode", bg=sbg, fg=sfg)
    mf.pack(fill=tk.X, padx=8, pady=(8, 4))
    app._mode_var = tk.StringVar(value='room')
    for label, val in [("1: Room Boundary", 'room'),
                       ("2: Obstacles", 'obstacle'),
                       ("3: Projection Quads", 'projection')]:
        tk.Radiobutton(mf, text=label, variable=app._mode_var, value=val,
                       bg=sbg, fg=sfg, selectcolor='#444', activebackground=sbg,
                       command=app._mode_changed).pack(anchor='w', padx=4)

    # Obstacles
    of = tk.LabelFrame(inner, text="Obstacles", bg=sbg, fg=sfg)
    of.pack(fill=tk.X, padx=8, pady=4)
    tk.Button(of, text="+ Add Obstacle", command=app._add_obstacle).pack(fill=tk.X, padx=4, pady=2)
    tk.Button(of, text="- Remove Last", command=app._rm_obstacle).pack(fill=tk.X, padx=4, pady=2)

    # Tile + Calibration
    tf = tk.LabelFrame(inner, text="Floor Tiles & Calibration", bg=sbg, fg=sfg)
    tf.pack(fill=tk.X, padx=8, pady=4)

    tr = tk.Frame(tf, bg=sbg)
    tr.pack(fill=tk.X, padx=4, pady=2)
    tk.Label(tr, text="Tile size:", bg=sbg, fg=sfg).pack(side=tk.LEFT)
    app._tile_var = tk.StringVar(value='30')
    tk.Entry(tr, textvariable=app._tile_var, width=4).pack(side=tk.LEFT, padx=2)
    tk.Label(tr, text="cm", bg=sbg, fg='#888').pack(side=tk.LEFT)
    tk.Button(tr, text="Set", command=app._set_tile_size).pack(side=tk.LEFT, padx=4)

    cr = tk.Frame(tf, bg=sbg)
    cr.pack(fill=tk.X, padx=4, pady=2)
    tk.Label(cr, text="Calib rect:", bg=sbg, fg=sfg).pack(side=tk.LEFT)
    app._calib_tw = tk.StringVar(value='2')
    tk.Entry(cr, textvariable=app._calib_tw, width=3).pack(side=tk.LEFT, padx=1)
    tk.Label(cr, text="x", bg=sbg, fg=sfg).pack(side=tk.LEFT)
    app._calib_th = tk.StringVar(value='2')
    tk.Entry(cr, textvariable=app._calib_th, width=3).pack(side=tk.LEFT, padx=1)
    tk.Label(cr, text="tiles", bg=sbg, fg='#888').pack(side=tk.LEFT, padx=2)

    tk.Label(tf, text="1: Calibrate = shape only (tile corners)",
             bg=sbg, fg='#888', font=('Helvetica', 9)).pack(padx=4, pady=(4, 0))
    tk.Button(tf, text="Calibrate Selected Projector",
              command=app._start_calibration).pack(fill=tk.X, padx=4, pady=2)
    tk.Label(tf, text="2: Adjust position / rotation / scale",
             bg=sbg, fg='#888', font=('Helvetica', 9)).pack(padx=4, pady=(4, 0))
    adj_row = tk.Frame(tf, bg=sbg)
    adj_row.pack(fill=tk.X, padx=4, pady=(2, 4))
    tk.Button(adj_row, text="Move", command=app._start_positioning).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=1)
    tk.Button(adj_row, text="Rotate", command=app._start_rotate).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=1)
    tk.Button(adj_row, text="Scale", command=app._start_scale).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=1)

    # Projectors
    pjf = tk.LabelFrame(inner, text="Projectors", bg=sbg, fg=sfg)
    pjf.pack(fill=tk.X, padx=8, pady=4)

    app._proj_lb = tk.Listbox(pjf, height=4, bg='#333', fg='#ddd',
                                selectbackground='#555', exportselection=False)
    app._proj_lb.pack(fill=tk.X, padx=4, pady=2)
    app._proj_lb.bind('<<ListboxSelect>>', app._on_proj_select)

    pj_btn = tk.Frame(pjf, bg=sbg)
    pj_btn.pack(fill=tk.X, padx=4, pady=2)
    tk.Button(pj_btn, text="+ Add", command=app._add_projector).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=1)
    tk.Button(pj_btn, text="- Remove", command=app._rm_projector).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=1)

    res_f = tk.Frame(pjf, bg=sbg)
    res_f.pack(fill=tk.X, padx=4, pady=2)
    tk.Label(res_f, text="Res W:", bg=sbg, fg=sfg).pack(side=tk.LEFT)
    app._res_w = tk.StringVar(value='1920')
    tk.Entry(res_f, textvariable=app._res_w, width=5).pack(side=tk.LEFT, padx=2)
    tk.Label(res_f, text="H:", bg=sbg, fg=sfg).pack(side=tk.LEFT)
    app._res_h = tk.StringVar(value='1080')
    tk.Entry(res_f, textvariable=app._res_h, width=5).pack(side=tk.LEFT, padx=2)

    tk.Button(pjf, text="Open Selected Projection (P)",
              command=app._open_proj).pack(fill=tk.X, padx=4, pady=2)
    tk.Button(pjf, text="Open All Projections",
              command=app._open_all_proj).pack(fill=tk.X, padx=4, pady=2)

    # Floor Markers & Positioning
    fmf = tk.LabelFrame(inner, text="Floor Markers", bg=sbg, fg=sfg)
    fmf.pack(fill=tk.X, padx=8, pady=4)

    fm_btn = tk.Frame(fmf, bg=sbg)
    fm_btn.pack(fill=tk.X, padx=4, pady=2)
    tk.Button(fm_btn, text="+ Add", command=app._add_floor_marker).pack(
        side=tk.LEFT, expand=True, fill=tk.X, padx=1)
    tk.Button(fm_btn, text="- Remove", command=app._rm_floor_marker).pack(
        side=tk.LEFT, expand=True, fill=tk.X, padx=1)

    app._fm_lb = tk.Listbox(fmf, height=3, bg='#333', fg='#ddd',
                              selectbackground='#555', exportselection=False)
    app._fm_lb.pack(fill=tk.X, padx=4, pady=2)
    app._fm_lb.bind('<<ListboxSelect>>', app._on_fm_select)

    tk.Label(fmf, text="Distance:", bg=sbg, fg=sfg).pack(anchor='w', padx=4)
    dist_row = tk.Frame(fmf, bg=sbg)
    dist_row.pack(fill=tk.X, padx=4, pady=2)
    tk.Label(dist_row, text="M", bg=sbg, fg=sfg).pack(side=tk.LEFT)
    app._dm_from = tk.StringVar(value='1')
    tk.Entry(dist_row, textvariable=app._dm_from, width=2).pack(side=tk.LEFT)
    tk.Label(dist_row, text="\u2194M", bg=sbg, fg=sfg).pack(side=tk.LEFT)
    app._dm_to = tk.StringVar(value='2')
    tk.Entry(dist_row, textvariable=app._dm_to, width=2).pack(side=tk.LEFT)
    tk.Label(dist_row, text="=", bg=sbg, fg=sfg).pack(side=tk.LEFT)
    app._dm_dist = tk.StringVar(value='')
    tk.Entry(dist_row, textvariable=app._dm_dist, width=5).pack(side=tk.LEFT)
    tk.Label(dist_row, text="cm", bg=sbg, fg='#888').pack(side=tk.LEFT)
    tk.Button(dist_row, text="+", command=app._add_marker_dist, width=2).pack(
        side=tk.LEFT, padx=2)

    app._dist_lb = tk.Listbox(fmf, height=3, bg='#333', fg='#ddd',
                                selectbackground='#555')
    app._dist_lb.pack(fill=tk.X, padx=4, pady=2)

    dist_btn = tk.Frame(fmf, bg=sbg)
    dist_btn.pack(fill=tk.X, padx=4, pady=2)
    tk.Button(dist_btn, text="Del Dist", command=app._rm_marker_dist).pack(
        side=tk.LEFT, expand=True, fill=tk.X, padx=1)

    tk.Button(fmf, text="Observe Markers (Current Proj)",
              command=app._start_marker_calibration).pack(fill=tk.X, padx=4, pady=2)
    align_row = tk.Frame(fmf, bg=sbg)
    align_row.pack(fill=tk.X, padx=4, pady=2)
    tk.Button(align_row, text="Align Projectors",
              command=app._align_projectors).pack(side=tk.LEFT, fill=tk.X, expand=True)
    tk.Button(align_row, text="Flip",
              command=app._flip_alignment, width=4).pack(side=tk.LEFT, padx=(4, 0))
    tk.Button(fmf, text="Rotate All Projectors",
              command=app._start_global_rotate).pack(fill=tk.X, padx=4, pady=2)

    # Live Mode (Capture)
    lmf = tk.LabelFrame(inner, text="Live Mode", bg=sbg, fg=sfg)
    lmf.pack(fill=tk.X, padx=8, pady=4)
    tk.Button(lmf, text="Select Window...",
              command=app._select_capture_window).pack(fill=tk.X, padx=4, pady=2)
    app._capture_label = tk.Label(lmf, text="No window selected",
                                    bg=sbg, fg='#888', wraplength=200)
    app._capture_label.pack(fill=tk.X, padx=4, pady=2)
    app._start_btn = tk.Button(lmf, text="\u25b6 Start", command=app._toggle_capture)
    app._start_btn.pack(fill=tk.X, padx=4, pady=2)

    csr = tk.Frame(lmf, bg=sbg)
    csr.pack(fill=tk.X, padx=4, pady=2)
    tk.Label(csr, text="Scale vs boundary:", bg=sbg, fg=sfg).pack(side=tk.LEFT)
    app._capture_scale_var = tk.StringVar(
        value=str(app.room_data.get('capture_scale', 1.0)))
    tk.Entry(csr, textvariable=app._capture_scale_var, width=5).pack(side=tk.LEFT, padx=2)
    tk.Label(csr, text="x", bg=sbg, fg='#888').pack(side=tk.LEFT)
    tk.Button(csr, text="Set", command=app._set_capture_scale).pack(side=tk.LEFT, padx=4)
    tk.Label(lmf, text="1.0 = cover boundary bbox\n<1: shrink, >1: zoom in",
             bg=sbg, fg='#888', font=('Helvetica', 9), justify='left').pack(padx=4, pady=(0, 4))

    # Edge Blur
    ebf = tk.LabelFrame(inner, text="Edge Blur", bg=sbg, fg=sfg)
    ebf.pack(fill=tk.X, padx=8, pady=4)
    app._edge_blur_var = tk.BooleanVar(value=bool(app.room_data.get('edge_blur_enabled', False)))
    tk.Checkbutton(ebf, text="Blur outer boundary",
                   variable=app._edge_blur_var, bg=sbg, fg=sfg,
                   selectcolor='#444', activebackground=sbg,
                   command=app._on_edge_blur_toggle).pack(anchor='w', padx=4, pady=2)
    ebr = tk.Frame(ebf, bg=sbg)
    ebr.pack(fill=tk.X, padx=4, pady=2)
    tk.Label(ebr, text="Blur size:", bg=sbg, fg=sfg).pack(side=tk.LEFT)
    app._edge_blur_size_var = tk.StringVar(
        value=str(app.room_data.get('edge_blur_size', 30)))
    tk.Entry(ebr, textvariable=app._edge_blur_size_var, width=5).pack(side=tk.LEFT, padx=2)
    tk.Label(ebr, text="cm", bg=sbg, fg='#888').pack(side=tk.LEFT)
    tk.Button(ebr, text="Set", command=app._set_edge_blur_size).pack(side=tk.LEFT, padx=4)
    tk.Label(ebf, text="Only outer perimeter is faded.\nSeams between projectors stay sharp.",
             bg=sbg, fg='#888', font=('Helvetica', 9), justify='left').pack(padx=4, pady=(0, 4))

    # Alignment
    alf = tk.LabelFrame(inner, text="Alignment Markers", bg=sbg, fg=sfg)
    alf.pack(fill=tk.X, padx=8, pady=4)
    tk.Label(alf, text="Shown in all projectors\nDrag in editor, RightClick=del",
             bg=sbg, fg='#888', font=('Helvetica', 9), justify='left').pack(padx=4)
    tk.Button(alf, text="+ Add Alignment Point",
              command=app._add_align_point).pack(fill=tk.X, padx=4, pady=2)

    # Presets
    pf = tk.LabelFrame(inner, text="Presets", bg=sbg, fg=sfg)
    pf.pack(fill=tk.X, padx=8, pady=4)
    app._preset_name = tk.StringVar(value='default')
    tk.Entry(pf, textvariable=app._preset_name).pack(fill=tk.X, padx=4, pady=2)
    br = tk.Frame(pf, bg=sbg)
    br.pack(fill=tk.X, padx=4, pady=2)
    tk.Button(br, text="Save", command=app._save_preset).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=1)
    tk.Button(br, text="Load", command=app._load_preset).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=1)
    tk.Button(br, text="Del", command=app._del_preset).pack(side=tk.LEFT, fill=tk.X, padx=1)
    app._preset_lb = tk.Listbox(pf, height=3, bg='#333', fg='#ddd', selectbackground='#555')
    app._preset_lb.pack(fill=tk.X, padx=4, pady=2)
    app._preset_lb.bind('<Double-1>', lambda e: app._load_selected())
    app._refresh_presets()

    # Export
    exf = tk.LabelFrame(inner, text="Export", bg=sbg, fg=sfg)
    exf.pack(fill=tk.X, padx=8, pady=4)
    tk.Button(exf, text="Export for p5.js",
              command=app._export_json).pack(fill=tk.X, padx=4, pady=2)

    # Actions
    acf = tk.LabelFrame(inner, text="Actions", bg=sbg, fg=sfg)
    acf.pack(fill=tk.X, padx=8, pady=4)
    tk.Button(acf, text="Fit View (F)", command=app._fit).pack(fill=tk.X, padx=4, pady=2)
    tk.Button(acf, text="Reset to Default", command=app._reset).pack(fill=tk.X, padx=4, pady=2)

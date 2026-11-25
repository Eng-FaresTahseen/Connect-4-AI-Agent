"""
view.py  --  The VIEW of the Connect 4 MVC project (tkinter).

The view is "dumb": it only draws what the controller tells it to draw and
forwards user events (column clicks, new game) to the controller via callbacks.
It never touches the model or the minimax logic.

Data contract (what the controller must pass in)
------------------------------------------------
board : list[list[int]]   board[0] is the TOP row.
        0 = empty, 1 = human, 2 = computer
        (use the constants EMPTY / HUMAN / COMPUTER below)

tree node : dict
    {
      'move':    int | None,        # column that led to this node (None for root)
      'type':    'MAX' | 'MIN',     # whose turn is it at this node
      'value':   float | int | None,# minimax value (or heuristic value at a leaf)
      'alpha':   number | None,
      'beta':    number | None,
      'pruned':  bool,              # True if this node was cut off by alpha-beta
      'is_leaf': bool,              # True if evaluated with the heuristic
      'board':   list[list[int]] | None,   # board at this node (optional)
      'chosen':  bool (optional),   # mark the move the AI finally played (green border)
      'children': [node, ...]
    }
"""

import math
import os
import sys
from collections import deque
import random
import tkinter as tk
from tkinter import ttk, messagebox

try:                      # Pillow gives smooth resizing (optional)
    from PIL import Image, ImageTk
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

try:                      # pygame is used only for sound (optional)
    import pygame
    HAS_PYGAME = True
except ImportError:
    HAS_PYGAME = False

EMPTY, HUMAN, COMPUTER = 0, 1, 2

# ---------- look & feel ----------
CELL = 80
PAD = 8
BOARD_BG = "#1f4fd8"
EMPTY_COLOR = "#e8e8e8"
HUMAN_COLOR = "#e53935"      # red
COMPUTER_COLOR = "#fdd835"   # yellow
HOVER_ALPHA_COLOR = "#ffcdd2"
DISC_SIZE = CELL - 12        # PNGs are 1024x1024 -> resized to this
HOLE_R = CELL / 2 - 8        # radius of the holes cut in the front plate
BOARD_RADIUS = 26           # rounded outer corners of the board
BACKDROP_COLOR = EMPTY_COLOR # what you see through an empty hole
if getattr(sys, "frozen", False):            # inside a PyInstaller exe: files are unpacked to _MEIPASS
    RES_DIR = os.path.join(sys._MEIPASS, "view", "resources")
else:
    RES_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "resources")
GRAVITY = 1.3                # px / frame^2   (bigger = falls faster)
BOUNCE = 0.32                # fraction of speed kept after hitting the bottom (0 = no bounce)
MIN_BOUNCE_SPEED = 2.5       # stop bouncing when speed drops below this
SOUND_ENABLED = True
RESET_VOLUME = 0.5           # volume of the New Game / reset sound
DROP_VOLUME = 0.5            # master volume of the drop sounds (0.0 - 1.0)
MUSIC_VOLUME = 0.5           # volume of the looping background music (resources/music.wav)
FRAME_MS = 16                # ~60 fps
DEFAULT_K = 4                # default search depth shown on the home page
MAX_K = None                 # no upper limit on K (a very deep search can take a very long time)
MAX_TREE_NODES = 4000        # cap so the Treeview stays responsive


class NewGameRequested(Exception):
    """Raised inside a blocking view call when the user presses New Game."""


class WindowClosed(Exception):
    """Raised inside a blocking view call when the window was closed."""


MAX_TREE_DICT_NODES = 6000      # the panels never show more than a few thousand nodes anyway


def tree_to_dict(root, board, ai_piece, human_piece, best_col, limit=MAX_TREE_DICT_NODES):
    """Convert the search tree (ai.tree_printer.TreeNode) to the dict format described at
    the top of this file.  `board` is the position the search started from (it is not
    modified).  Nodes are converted breadth-first, so if `limit` is reached only the
    deepest levels are dropped."""
    def make(n, ntype, brd, leaf):
        return {"move": n.col, "type": ntype, "value": n.value, "alpha": n.alpha,
                "beta": n.beta, "pruned": False, "is_leaf": leaf,
                "board": brd.grid, "children": []}

    top = make(root, "MAX", board, False)
    count = 1
    queue = deque([(root, top, board, "MAX")])
    while queue:
        n, d, brd, ntype = queue.popleft()
        mover = ai_piece if ntype == "MAX" else human_piece
        child_type = "MIN" if ntype == "MAX" else "MAX"
        for ch in n.children:
            if count >= limit:
                return top
            cb = brd.copy()
            cb.drop_piece(ch.col, mover)
            leaf = ch.kind in ("LEAF", "FULL")
            cd = make(ch, child_type, cb, leaf)
            if n is root and ch.col == best_col:
                cd["chosen"] = True
            d["children"].append(cd)
            count += 1
            if not leaf:
                queue.append((ch, cd, cb, child_type))
        for col in n.pruned_cols:                 # siblings skipped by the cut-off
            d["children"].append({"move": col, "type": child_type, "value": None, "alpha": None,
                                  "beta": None, "pruned": True, "is_leaf": False,
                                  "board": None, "children": []})
    return top


class TreeGraphPanel(ttk.Frame):
    """Real node-link drawing of the minimax tree.
    Click a node: show its board/values.  Double-click: expand / collapse its children.
    Drag the background to pan, mouse wheel to scroll (Shift+wheel = horizontal)."""

    NODE_W, NODE_H = 64, 40
    DX, DY = 74, 92
    INIT_DEPTH = 2            # levels shown when a new tree arrives
    MAX_NODES = 1500          # never draw more nodes than this
    FILL = {"MAX": "#bbdefb", "MIN": "#ffe0b2"}

    def __init__(self, parent, on_select=None):
        super().__init__(parent)
        self.on_select = on_select
        self.root_node = None
        self.total_nodes = 0
        self.expanded = set()      # id(node) of nodes whose children are shown
        self._visible = []         # [(node, parent)] in drawing order
        self._pos = {}             # id(node) -> (x, y)
        self._shapes = {}          # id(node) -> (canvas item, base outline, base width)
        self._selected = None
        self._leaf_slot = 0
        self._drag = False
        self._centered = True       # True until the user pans the view

        self.canvas = tk.Canvas(self, bg="white", width=520, height=360,
                                highlightthickness=1, highlightbackground="#bdbdbd")
        vs = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        hs = ttk.Scrollbar(self, orient="horizontal", command=self.canvas.xview)
        self.canvas.configure(xscrollcommand=hs.set, yscrollcommand=vs.set)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        vs.grid(row=0, column=1, sticky="ns")
        hs.grid(row=1, column=0, sticky="ew")
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)

        bar = ttk.Frame(self)
        bar.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(4, 0))
        ttk.Button(bar, text="Expand all", command=self._expand_all).pack(side="left")
        ttk.Button(bar, text="Collapse", command=self._collapse).pack(side="left", padx=4)
        self.count_var = tk.StringVar()
        ttk.Label(bar, textvariable=self.count_var).pack(side="left", padx=6)
        ttk.Label(self, foreground="#666", font=("Arial", 8),
                  text="Blue \u25b3 = MAX, orange \u25bd = MIN, square = heuristic leaf, grey dashed = pruned, "
                       "green border = chosen move.  Double-click a node to expand/collapse."
                  ).grid(row=3, column=0, columnspan=2, sticky="w")

        # panning (drag on empty space) + wheel scrolling
        self.canvas.bind("<Configure>", self._on_resize)
        self.canvas.bind("<ButtonPress-1>", self._press)
        self.canvas.bind("<B1-Motion>", self._motion)
        self.canvas.bind("<MouseWheel>", lambda e: self.canvas.yview_scroll(-1 if e.delta > 0 else 1, "units"))
        self.canvas.bind("<Shift-MouseWheel>", lambda e: self.canvas.xview_scroll(-1 if e.delta > 0 else 1, "units"))
        self.canvas.bind("<Button-4>", lambda e: self.canvas.yview_scroll(-1, "units"))   # Linux
        self.canvas.bind("<Button-5>", lambda e: self.canvas.yview_scroll(1, "units"))

    # ---------------- public ----------------
    def set_tree(self, root_node):
        self.root_node = root_node
        self._selected = None
        self.total_nodes = self._count(root_node) if root_node else 0
        self._collapse(redraw=False)
        self.redraw(recenter=True)

    # ---------------- expand / collapse ----------------
    def _collapse(self, redraw=True):
        """Show only the first INIT_DEPTH levels."""
        self.expanded = set()

        def mark(node, depth):
            if depth < self.INIT_DEPTH and node.get("children"):
                self.expanded.add(id(node))
                for c in node["children"]:
                    mark(c, depth + 1)
        if self.root_node:
            mark(self.root_node, 0)
        if redraw:
            self.redraw(recenter=True)

    def _expand_all(self):
        """Breadth-first expansion, stopping before MAX_NODES nodes are shown."""
        if not self.root_node:
            return
        self.expanded = set()
        shown, queue = 1, [self.root_node]
        while queue:
            node = queue.pop(0)
            kids = node.get("children", [])
            if not kids:
                continue
            if shown + len(kids) > self.MAX_NODES:
                break
            self.expanded.add(id(node))
            shown += len(kids)
            queue.extend(kids)
        self.redraw(recenter=True)

    def _toggle(self, node):
        if not node.get("children"):
            return
        key = id(node)
        if key in self.expanded:
            self.expanded.discard(key)
        else:
            self.expanded.add(key)
            self._layout()
            if len(self._visible) > self.MAX_NODES:       # too big: undo
                self.expanded.discard(key)
                self.bell()
        self.redraw()

    # ---------------- layout ----------------
    @staticmethod
    def _count(node):
        stack, n = [node], 0
        while stack:
            cur = stack.pop()
            n += 1
            stack.extend(cur.get("children", []))
        return n

    def _layout(self):
        """Tidy layout: leaves get consecutive x slots, parents are centred over children."""
        self._visible, self._pos, self._leaf_slot = [], {}, 0
        if self.root_node:
            self._place(self.root_node, None, 0)

    def _place(self, node, parent, depth):
        self._visible.append((node, parent))
        kids = node.get("children", []) if id(node) in self.expanded else []
        if kids:
            xs = [self._place(k, node, depth + 1) for k in kids]
            x = (xs[0] + xs[-1]) / 2
        else:
            x = self._leaf_slot * self.DX
            self._leaf_slot += 1
        self._pos[id(node)] = (x + 40, depth * self.DY + 40)
        return x

    # ---------------- drawing ----------------
    @staticmethod
    def _fmt(v):
        if v is None:
            return ""
        return f"{v:g}" if isinstance(v, (int, float)) else str(v)

    def redraw(self, recenter=False):
        c = self.canvas
        ox, oy = c.canvasx(0), c.canvasy(0)      # remember the current view (for non-recentring redraws)
        c.delete("all")
        self._shapes = {}
        self._layout()
        if not self._visible:
            self.count_var.set("")
            return
        w, h = self.NODE_W / 2, self.NODE_H / 2

        # which child of the root is the chosen move?
        chosen = None
        kids = self.root_node.get("children", [])
        if id(self.root_node) in self.expanded and kids:
            flagged = [k for k in kids if k.get("chosen")]
            if flagged:
                chosen = flagged[0]
            else:
                rv = self.root_node.get("value")
                same = [k for k in kids if rv is not None and k.get("value") == rv and not k.get("pruned")]
                chosen = same[0] if same else None

        # edges first (so nodes are drawn on top)
        for node, parent in self._visible:
            if parent is None:
                continue
            px, py = self._pos[id(parent)]
            x, y = self._pos[id(node)]
            pruned = bool(node.get("pruned"))
            c.create_line(px, py + h, x, y - h, fill="#9e9e9e" if pruned else "#607d8b",
                          dash=(3, 2) if pruned else None)
            mv = node.get("move")
            if mv is not None:                       # column number on the edge
                lx, ly = px + (x - px) * 0.65, py + h + (y - h - py - h) * 0.65
                c.create_text(lx + 7, ly, text=str(mv + 1), fill="#37474f", font=("Arial", 8))

        for i, (node, _parent) in enumerate(self._visible):
            x, y = self._pos[id(node)]
            tag = f"n{i}"
            pruned, leaf = bool(node.get("pruned")), bool(node.get("is_leaf"))
            fill = "#eeeeee" if pruned else self.FILL.get(node.get("type"), "#ffffff")
            outline = "#9e9e9e" if pruned else "#455a64"
            width = 1
            if node is chosen:
                outline, width = "#2e7d32", 3
            ntype = node.get("type")
            if leaf:                    # heuristic leaf: square (colour still shows MAX / MIN)
                pts, ty = [x - h, y - h, x + h, y - h, x + h, y + h, x - h, y + h], y
            elif ntype == "MAX":        # triangle pointing up
                pts, ty = [x, y - h, x + w, y + h, x - w, y + h], y + h * 0.3
            elif ntype == "MIN":        # triangle pointing down
                pts, ty = [x - w, y - h, x + w, y - h, x, y + h], y - h * 0.3
            else:                       # unknown type: plain box
                pts, ty = [x - w, y - h, x + w, y - h, x + w, y + h, x - w, y + h], y
            shape = c.create_polygon(pts, fill=fill, outline=outline, width=width,
                                     dash=(3, 2) if pruned else None, tags=("node", tag))
            c.create_text(x, ty, text=self._fmt(node.get("value")),
                          font=("Arial", 8 if leaf else 9, "bold" if leaf else "normal"),
                          fill="#9e9e9e" if pruned else "black", tags=("node", tag))
            hidden = node.get("children") and id(node) not in self.expanded
            if hidden:                               # badge: how many children are folded away
                c.create_text(x, y + h + 9, text=f"+{len(node['children'])}", fill="#1565c0",
                              font=("Arial", 8, "bold"), tags=("node", tag))
            self._shapes[id(node)] = (shape, outline, width)
            c.tag_bind(tag, "<Button-1>", lambda _e, n=node: self._select(n))
            c.tag_bind(tag, "<Double-Button-1>", lambda _e, n=node: self._toggle(n))

        if self._selected in self._shapes:
            self._highlight(self._selected, True)
        self.count_var.set(f"showing {len(self._visible)} of {self.total_nodes} nodes")
        if recenter:
            self._centered = True
        self._fit_region(self._centered if recenter else False, ox, oy)

    def _fit_region(self, recenter, ox=0, oy=0):
        """Scroll region is symmetric around the root and at least as wide as the canvas,
        so the root sits in the horizontal middle of the panel."""
        c = self.canvas
        if not self._visible:
            return
        x0, y0, x1, y1 = c.bbox("all")
        rx = self._pos[id(self.root_node)][0]
        cw = c.winfo_width() if c.winfo_width() > 1 else int(c["width"])
        half = max(rx - x0, x1 - rx) + 30
        half = max(half, cw / 2)
        left, right = rx - half, rx + half
        c.configure(scrollregion=(left, y0 - 20, right, y1 + 20))
        span = right - left
        if recenter:
            c.xview_moveto((rx - cw / 2 - left) / span)
            c.yview_moveto(0)
        else:                                    # keep what the user is looking at in place
            c.xview_moveto((ox - left) / span)
            c.yview_moveto(max(0.0, (oy - (y0 - 20)) / ((y1 + 20) - (y0 - 20))))

    def _on_resize(self, _event):
        """Window / fullscreen size changed: keep the root centred (unless the user panned)."""
        if self._visible and self._centered:
            self._fit_region(True)

    def _highlight(self, key, on):
        shape, outline, width = self._shapes[key]
        if on:
            self.canvas.itemconfigure(shape, outline="#d81b60", width=3)
        else:
            self.canvas.itemconfigure(shape, outline=outline, width=width)

    def _select(self, node):
        if self._selected in self._shapes:
            self._highlight(self._selected, False)
        self._selected = id(node)
        self._highlight(self._selected, True)
        if self.on_select:
            self.on_select(node)

    # ---------------- panning ----------------
    def _press(self, e):
        self._drag = "node" not in self.canvas.gettags("current")
        if self._drag:
            self._centered = False
            self.canvas.scan_mark(e.x, e.y)

    def _motion(self, e):
        if self._drag:
            self.canvas.scan_dragto(e.x, e.y, gain=1)


class ConnectFourView:
    prints_tree_text = False        # this view draws the tree itself (see show_search_tree)

    def __init__(self, rows=6, cols=7, fullscreen=True):
        self.rows = rows
        self.cols = cols

        self.root = tk.Tk()
        self.root.title("Connect 4 - Minimax AI")
        # Fixed window size that does NOT follow the size of the visible page. Without this,
        # switching pages (e.g. game -> home) makes Tk resize the window to the new page's
        # requested size, which breaks fullscreen and leaves a blank / tiny window.
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        self.root.geometry(f"{min(1300, sw - 40)}x{min(820, sh - 80)}")
        self.root.grid_propagate(False)
        self._load_images()
        self._load_sounds()
        self.music_var = tk.StringVar()
        self.sfx_var = tk.StringVar()
        self._refresh_sound_labels()

        # callbacks set by the controller
        self._on_column_click = None
        self._on_start = None
        self._home_visible = False

        self._input_enabled = False
        self._hover_col = None
        self._animating = False
        self._anim_job = None
        self._node_by_iid = {}

        # blocking-call machinery: the (console-style) controller calls get_human_move() /
        # show_board() and expects them to return only when the click / animation is done.
        self._click_var = tk.IntVar(value=0)
        self._anim_var = tk.IntVar(value=0)
        self._start_var = tk.IntVar(value=0)
        self._newgame_var = tk.IntVar(value=0)
        self._waiting_move = False
        self._col_choice = None
        self._settings = None
        self._abort = False          # New Game pressed
        self._closed = False         # window closed
        self._shown = None           # grid currently drawn (to find the disc to animate)
        self.root.protocol("WM_DELETE_WINDOW", self._close)

        self._build_home()
        self._build_layout()
        self._draw_empty_board()
        self.root.bind("<Return>", self._on_enter)
        for key, fn in (("<m>", self.toggle_music), ("<n>", self.toggle_sfx)):
            self.root.bind(key, lambda e, fn=fn: None if isinstance(e.widget, (tk.Spinbox, tk.Entry))
                           else fn())
        self.root.bind("<F11>", lambda _e: self.set_fullscreen(not self._fullscreen))
        self.root.bind("<Escape>", lambda _e: self.set_fullscreen(False))
        self._fullscreen = False
        self.set_fullscreen(fullscreen)
        self.show_home()

    # ------------------------------------------------------------------
    # Layout
    # ------------------------------------------------------------------
    # ------------------------------------------------------------------
    # Home page
    # ------------------------------------------------------------------
    def _build_home(self):
        bg = BOARD_BG
        self.home = tk.Frame(self.root, bg=bg)                       # fills the whole window
        inner = tk.Frame(self.home, bg=bg, padx=50, pady=30)       # content, centred on screen
        inner.place(relx=0.5, rely=0.5, anchor="center")

        tk.Label(inner, text="Connect 4", font=("Arial", 36, "bold"),
                 fg="white", bg=bg).pack()
        tk.Label(inner, text="Human vs Minimax AI  (alpha-beta pruning)",
                 font=("Arial", 11), fg="#c5d3ff", bg=bg).pack(pady=(0, 12))

        # decoration: a row of discs (only if the PNGs were found)
        if self.img.get(HUMAN) and self.img.get(COMPUTER):
            deco = tk.Frame(inner, bg=bg)
            deco.pack(pady=(0, 14))
            for p in (HUMAN, COMPUTER, HUMAN, COMPUTER):
                tk.Label(deco, image=self.img[p], bg=bg, bd=0).pack(side="left", padx=2)

        # settings card
        card = tk.Frame(inner, bg="white", padx=28, pady=20)
        card.pack()

        tk.Label(card, text="Search depth (K)", font=("Arial", 12, "bold"), bg="white"
                 ).grid(row=0, column=0, sticky="w")
        self.k_var = tk.StringVar(value=str(DEFAULT_K))
        tk.Entry(card, textvariable=self.k_var, width=6,
                   font=("Arial", 12), justify="center").grid(row=0, column=1, padx=(16, 0))
        tk.Label(card, text="Higher K = stronger AI, but slower to think.",
                 font=("Arial", 9), fg="#757575", bg="white"
                 ).grid(row=1, column=0, columnspan=2, sticky="w", pady=(2, 14))

        tk.Label(card, text="Who plays first?", font=("Arial", 12, "bold"), bg="white"
                 ).grid(row=2, column=0, sticky="w")
        self.first_var = tk.StringVar(value="human")
        radios = tk.Frame(card, bg="white")
        radios.grid(row=2, column=1, padx=(16, 0), sticky="w")
        for text, val in (("Human", "human"), ("Computer", "computer")):
            tk.Radiobutton(radios, text=text, variable=self.first_var, value=val,
                           font=("Arial", 11), bg="white", activebackground="white",
                           anchor="w").pack(anchor="w")

        # inline error (instead of a popup)
        self.home_error_var = tk.StringVar()
        tk.Label(card, textvariable=self.home_error_var, fg="#c62828", bg="white",
                 font=("Arial", 9)).grid(row=3, column=0, columnspan=2, pady=(10, 0))

        style = ttk.Style()
        style.configure("Start.TButton", font=("Arial", 14, "bold"), padding=8)
        ttk.Button(inner, text="Start Game", style="Start.TButton",
                   command=self._start_clicked).pack(pady=(18, 0))
        snd = ttk.Frame(inner)
        snd.pack(pady=(8, 0))
        ttk.Button(snd, textvariable=self.music_var, width=12,
                   command=self.toggle_music).pack(side="left", padx=4)
        ttk.Button(snd, textvariable=self.sfx_var, width=12,
                   command=self.toggle_sfx).pack(side="left", padx=4)
        ttk.Button(inner, text="Quit", command=self._close).pack(pady=(8, 0))
        tk.Label(inner, text="F11: fullscreen   |   Esc: leave fullscreen",
                 font=("Arial", 9), fg="#c5d3ff", bg=bg).pack(pady=(14, 0))

    def _start_clicked(self):
        try:
            k = int(self.k_var.get())
            if k < 1:                      # K is free input: only require a positive integer
                raise ValueError
        except ValueError:
            self.home_error_var.set("K must be a whole number >= 1.")
            return
        self.home_error_var.set("")
        settings = {"k": k, "first": self.first_var.get()}
        self.show_game()
        self._settings = settings
        if self._on_start:
            self._on_start(settings)
        self._start_var.set(self._start_var.get() + 1)

    def _on_enter(self, _event):
        if self._home_visible:
            self._start_clicked()

    def _build_layout(self):
        main = ttk.Frame(self.root, padding=8)
        self.game_frame = main
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)

        # ---- left: scores + board + status ----
        left = ttk.Frame(main)
        left.grid(row=0, column=0, sticky="")      # centred vertically

        score_bar = ttk.Frame(left)
        score_bar.pack(fill="x", pady=(0, 6))
        self.human_score_var = tk.StringVar(value="Human: 0")
        self.comp_score_var = tk.StringVar(value="Computer: 0")
        tk.Label(score_bar, textvariable=self.human_score_var, fg="white", bg=HUMAN_COLOR,
                 font=("Arial", 12, "bold"), padx=10, pady=3).pack(side="left")
        tk.Label(score_bar, textvariable=self.comp_score_var, fg="black", bg=COMPUTER_COLOR,
                 font=("Arial", 12, "bold"), padx=10, pady=3).pack(side="right")

        w = self.cols * CELL + 2 * PAD
        h = (self.rows + 1) * CELL + 2 * PAD
        self.canvas = tk.Canvas(left, width=w, height=h, bg="white", highlightthickness=0)
        self.canvas.pack()
        self.canvas.bind("<Motion>", self._on_motion)
        self.canvas.bind("<Leave>", self._on_leave)
        self.canvas.bind("<Button-1>", self._on_click)

        self.status_var = tk.StringVar(value="")
        ttk.Label(left, textvariable=self.status_var, font=("Arial", 11)).pack(pady=6)

        btns = ttk.Frame(left)
        btns.pack()
        ttk.Button(btns, text="New Game", command=self._new_game_clicked).pack(side="left", padx=4)
        ttk.Button(btns, textvariable=self.music_var, width=12,
                   command=self.toggle_music).pack(side="left", padx=4)
        ttk.Button(btns, textvariable=self.sfx_var, width=12,
                   command=self.toggle_sfx).pack(side="left", padx=4)

        # ---- right: minimax tree viewer ----
        right = ttk.LabelFrame(main, text="Minimax tree (current turn)", padding=6)
        right.grid(row=0, column=1, padx=(10, 0), sticky="nsew")
        main.columnconfigure(1, weight=1)
        main.rowconfigure(0, weight=1)

        self.tree_info_var = tk.StringVar(value="")
        ttk.Label(right, textvariable=self.tree_info_var).pack(anchor="w")

        # details box is packed first with side="bottom" so it is never squeezed out
        self.node_text = tk.Text(right, height=10, width=40, font=("Courier", 11), state="disabled")
        self.node_text.pack(side="bottom", fill="x")
        ttk.Label(right, text="Selected node board + heuristic value:").pack(side="bottom", anchor="w", pady=(6, 0))

        nb = ttk.Notebook(right)
        nb.pack(fill="both", expand=True)
        graph_tab = ttk.Frame(nb, padding=2)
        list_tab = ttk.Frame(nb, padding=2)
        nb.add(graph_tab, text="Graph")
        nb.add(list_tab, text="List")

        # --- Graph tab: real tree drawing ---
        self.graph = TreeGraphPanel(graph_tab, on_select=self._show_node)
        self.graph.pack(fill="both", expand=True)

        # --- List tab: collapsible Treeview (full tree, capped at MAX_TREE_NODES) ---
        tree_frame = ttk.Frame(list_tab)
        tree_frame.pack(fill="both", expand=True)
        cols = ("value", "alpha", "beta")
        self.tree = ttk.Treeview(tree_frame, columns=cols, height=14)
        self.tree.heading("#0", text="Node")
        self.tree.heading("value", text="Value")
        self.tree.heading("alpha", text="Alpha")
        self.tree.heading("beta", text="Beta")
        self.tree.column("#0", width=230)
        for c in cols:
            self.tree.column(c, width=70, anchor="center")
        self.tree.tag_configure("max", background="#e3f2fd")
        self.tree.tag_configure("min", background="#fff3e0")
        self.tree.tag_configure("pruned", foreground="#9e9e9e")
        self.tree.tag_configure("leaf", font=("Arial", 9, "bold"))
        sb = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tree.bind("<<TreeviewSelect>>", self._on_tree_select)

        btn_row = ttk.Frame(list_tab)
        btn_row.pack(fill="x")
        ttk.Button(btn_row, text="Expand all", command=lambda: self._set_open(True)).pack(side="left", pady=4)
        ttk.Button(btn_row, text="Collapse all", command=lambda: self._set_open(False)).pack(side="left", padx=4)

    # ------------------------------------------------------------------
    # Images
    # ------------------------------------------------------------------
    def _load_png(self, name, size):
        """Load resources/<name> resized to size x size. Returns None if missing."""
        path = os.path.join(RES_DIR, name)
        if not os.path.exists(path):
            print(f"[view] missing image: {path}")
            return None
        if HAS_PIL:
            resample = getattr(Image, "Resampling", Image).LANCZOS
            return ImageTk.PhotoImage(Image.open(path).convert("RGBA").resize((size, size), resample))
        # No Pillow: 1024 is divisible by 16/32 so integer subsampling works.
        img = tk.PhotoImage(file=path)
        factor = max(1, img.width() // size)
        return img.subsample(factor, factor)

    def _load_images(self):
        # keep references on self, otherwise Tk garbage-collects the images
        self.img = {
            HUMAN: self._load_png("Red.png", DISC_SIZE),
            COMPUTER: self._load_png("Yellow.png", DISC_SIZE),
        }
        icon = self._load_png("icon.png", 64)
        if icon:
            self._icon = icon
            self.root.iconphoto(True, icon)

    # ------------------------------------------------------------------
    # Sound
    # ------------------------------------------------------------------
    def _load_sounds(self):
        """Load resources/drop_1.wav and drop_2.wav (variations of the drop sound)."""
        self.drop_sounds = []
        self.reset_sound = None
        self._last_sound = None
        self._sfx_muted = False
        self._music_muted = False
        self._has_music = False
        if not SOUND_ENABLED:
            return
        if not HAS_PYGAME:
            print("[view] pygame not installed -> sound disabled (pip install pygame)")
            return
        try:
            pygame.mixer.init()
            for name in ("drop_1.wav", "drop_2.wav"):
                path = os.path.join(RES_DIR, name)
                if os.path.exists(path):
                    self.drop_sounds.append(pygame.mixer.Sound(path))
                else:
                    print(f"[view] missing sound: {path}")
            reset_path = os.path.join(RES_DIR, "Reset.wav")
            if os.path.exists(reset_path):
                self.reset_sound = pygame.mixer.Sound(reset_path)
            else:
                print(f"[view] missing sound: {reset_path}")
            music_path = os.path.join(RES_DIR, "music.wav")      # background music (streamed, looped)
            if os.path.exists(music_path):
                pygame.mixer.music.load(music_path)
                pygame.mixer.music.set_volume(MUSIC_VOLUME)
                pygame.mixer.music.play(loops=-1)
                self._has_music = True
            else:
                print(f"[view] missing music: {music_path}")
        except pygame.error as e:          # e.g. no audio device
            print(f"[view] sound disabled: {e}")
            self.drop_sounds = []
            self.reset_sound = None
            self._has_music = False

    def _pick_drop_sound(self):
        """Pick a different variation than the previous drop (random if more than one)."""
        if not self.drop_sounds:
            return None
        choices = [x for x in self.drop_sounds if x is not self._last_sound] or self.drop_sounds
        self._last_sound = random.choice(choices)
        return self._last_sound

    def _play(self, snd, volume=1.0):
        if snd and not self._sfx_muted:
            snd.set_volume(max(0.0, min(1.0, volume)) * DROP_VOLUME)
            snd.play()

    def play_reset_sound(self):
        """Play Reset.wav (the New Game button calls this; the controller may too)."""
        if self.reset_sound and not self._sfx_muted:
            self.reset_sound.set_volume(RESET_VOLUME)
            self.reset_sound.play()

    def _new_game_clicked(self):
        self.play_reset_sound()
        self._abort = True              # makes the blocked controller call raise NewGameRequested
        self.show_home()                # (also cancels a running drop animation)
        self._release_all()

    # ---- blocking helpers ----
    def _release_all(self):
        for v in (self._click_var, self._anim_var, self._start_var, self._newgame_var):
            v.set(v.get() + 1)

    def _close(self):
        self._closed = True
        try:
            self._release_all()
        except tk.TclError:
            pass
        if HAS_PYGAME:
            try:
                pygame.mixer.quit()
            except Exception:
                pass
        self.root.destroy()

    def _wait(self, var, raise_on_new=True):
        """Run the Tk event loop until `var` changes."""
        def check():
            if self._closed:
                raise WindowClosed()
            if raise_on_new and self._abort:
                raise NewGameRequested()
        check()
        try:
            self.root.wait_variable(var)
        except tk.TclError:
            raise WindowClosed()
        check()

    def toggle_music(self):
        """Mute / unmute the background music (button, or the M key)."""
        if not self._has_music:
            return
        self._music_muted = not self._music_muted
        if self._music_muted:
            pygame.mixer.music.pause()
        else:
            pygame.mixer.music.unpause()
        self._refresh_sound_labels()

    def toggle_sfx(self):
        """Mute / unmute the sound effects: drops + reset (button, or the N key)."""
        if not (self.drop_sounds or self.reset_sound):
            return
        self._sfx_muted = not self._sfx_muted
        if self._sfx_muted:
            pygame.mixer.stop()                 # cut effects still playing (music is separate)
        self._refresh_sound_labels()

    def _refresh_sound_labels(self):
        has_sfx = bool(self.drop_sounds or self.reset_sound)
        self.music_var.set("Music: N/A" if not self._has_music
                           else "Music: OFF" if self._music_muted else "Music: ON")
        self.sfx_var.set("SFX: N/A" if not has_sfx
                         else "SFX: OFF" if self._sfx_muted else "SFX: ON")

    # ------------------------------------------------------------------
    # Public API (called by the controller)
    # ------------------------------------------------------------------
    def set_column_click_handler(self, fn):
        """fn(col:int) is called when the human clicks a column."""
        self._on_column_click = fn

    def set_fullscreen(self, on):
        """Turn fullscreen on/off (F11 toggles, Esc leaves fullscreen)."""
        self._fullscreen = on
        try:
            self.root.attributes("-fullscreen", on)
        except tk.TclError:                    # platform without -fullscreen: maximise instead
            try:
                self.root.state("zoomed" if on else "normal")
            except tk.TclError:
                pass

    def _reassert_fullscreen(self):
        if self._fullscreen:
            self.root.after_idle(lambda: self.set_fullscreen(True))

    # ---- interface used by controller/game_controller.py (same as ConsoleView) ----
    def ask_settings(self):
        """Show the home page and block until Start is pressed -> {'k': int, 'first': str}."""
        self._abort = False
        self._shown = None
        self._settings = None
        self.show_home()
        while self._settings is None:
            self._wait(self._start_var, raise_on_new=False)
        settings, self._settings = self._settings, None
        return settings

    def wait_for_new_game(self):
        """After game over: block until the user presses New Game."""
        self._wait(self._newgame_var, raise_on_new=False)

    def show_board(self, board):
        """Draw the board.  If exactly one new disc appeared since the last call, it is
        animated falling in (and the call returns when the animation is finished)."""
        grid = [row[:] for row in board.grid]
        prev, self._shown = self._shown, grid
        new = []
        if prev and len(prev) == len(grid) and len(prev[0]) == len(grid[0]):
            new = [(r, c) for r in range(len(grid)) for c in range(len(grid[0]))
                   if prev[r][c] != grid[r][c]]
        if len(new) == 1 and prev[new[0][0]][new[0][1]] == EMPTY:
            r, c = new[0]
            self.animate_drop(c, r, grid[r][c],
                              lambda: self._anim_var.set(self._anim_var.get() + 1))
            self._wait(self._anim_var)
        else:
            self.draw_board(grid)

    def get_human_move(self, board):
        """Wait for the human to click a column; returns it (0-based)."""
        self.set_status("Your turn")
        self.set_input_enabled(True)
        self._waiting_move, self._col_choice = True, None
        try:
            while self._col_choice is None:
                self._wait(self._click_var)
        finally:
            self._waiting_move = False
            if not self._closed:
                self.set_input_enabled(False)
        return self._col_choice

    def show_message(self, text):
        # "Computer plays column ..." only flashes during the drop animation, and the same
        # numbers are already in the tree panel's info line -> not shown in the status bar.
        if text.startswith("Computer plays column"):
            return
        self.set_status(text)

    def show_scores(self, human, computer):
        self.update_scores(human, computer)

    def show_search_tree(self, root, board, ai_piece, human_piece, best_col, stats):
        tree = tree_to_dict(root, board, ai_piece, human_piece, best_col)
        self.show_tree(tree, info="col %d | value=%s | nodes=%d | leaves=%d | cut-offs=%d | %.3fs"
                       % (best_col + 1, stats["value"], stats["nodes"], stats["leaves"],
                          stats["cutoffs"], stats["time"]))

    def show_result(self, human, computer):
        self.show_game_over(human, computer)

    def set_start_handler(self, fn):
        """fn(settings) is called when the user presses Start on the home page.
        settings = {'k': int, 'first': 'human' | 'computer'}"""
        self._on_start = fn

    def cancel_animation(self):
        """Stop a running drop animation without calling its on_done callback."""
        if self._anim_job is not None:
            self.root.after_cancel(self._anim_job)
            self._anim_job = None
        self._animating = False
        self.canvas.delete("anim")

    def show_home(self):
        """Show the home page (also used by the New Game button)."""
        self.cancel_animation()
        self.set_input_enabled(False)
        self.game_frame.grid_remove()
        self.home.grid(row=0, column=0, sticky="nsew")
        self._home_visible = True
        self.root.title("Connect 4 - Home")
        self._reassert_fullscreen()

    def show_game(self):
        """Switch from the home page to the game screen."""
        self.home.grid_remove()
        self.game_frame.grid(row=0, column=0, sticky="nsew")
        self._home_visible = False
        self.root.title("Connect 4 - Minimax AI")
        self._reassert_fullscreen()

    def set_input_enabled(self, enabled):
        """Enable/disable human clicks (disable while the computer is thinking)."""
        self._input_enabled = enabled
        if not enabled:
            self._hover_col = None
            self.canvas.delete("hover")

    def draw_board(self, board):
        """Redraw the whole board from a 2D list (row 0 = top).
        Layer order (bottom -> top): backdrop, discs, front plate with holes."""
        self.rows, self.cols = len(board), len(board[0])
        self._hover_col = None              # canvas.delete("all") also removes the hover disc
        self.canvas.configure(width=self.cols * CELL + 2 * PAD,
                              height=(self.rows + 1) * CELL + 2 * PAD)
        self.canvas.delete("all")
        self._draw_backdrop()
        self._draw_front_plate()
        for r in range(self.rows):
            for c in range(self.cols):
                self._draw_cell(r, c, board[r][c])

    def animate_drop(self, col, row, player, on_done=None):
        """Drop a disc into (row, col) with gravity + bounce. Calls on_done() when it settles."""
        x, _ = self._cell_center(0, col)
        _, y_target = self._cell_center(row, col)
        y = CELL / 2 + PAD
        vy = 0.0
        disc = self._make_disc(x, y, player, "anim")
        self._animating = True
        R = HOLE_R + 2
        use_img = bool(self.img.get(player))
        snd = self._pick_drop_sound()               # varies from drop to drop

        def move():
            if use_img:
                self.canvas.coords(disc, x, y)
            else:
                self.canvas.coords(disc, x - R, y - R, x + R, y + R)

        def step():
            nonlocal y, vy
            vy += GRAVITY
            y += vy
            if y >= y_target:                       # hit the bottom of the column
                y = y_target
                impact = vy                         # speed at the moment of impact
                vy = -vy * BOUNCE
                # same variation for the hit and its bounces; quieter the slower the impact
                self._play(snd, impact / 30)
                if abs(vy) < MIN_BOUNCE_SPEED:      # too slow -> settle
                    move()
                    self._animating = False
                    self._anim_job = None
                    self.canvas.delete("anim")
                    self._draw_cell(row, col, player)
                    if on_done:
                        on_done()
                    return
            move()
            self._anim_job = self.root.after(FRAME_MS, step)

        step()

    def update_scores(self, human, computer):
        self.human_score_var.set(f"Human: {human}")
        self.comp_score_var.set(f"Computer: {computer}")

    def set_status(self, text):
        self.status_var.set(text)
        self.root.update_idletasks()

    def show_tree(self, root_node, info=""):
        """Display the minimax tree (see data contract at the top of the file)."""
        self.tree.delete(*self.tree.get_children())
        self._node_by_iid.clear()
        self._set_node_text("")
        counter = {"n": 0, "truncated": False}

        def fmt(v):
            if v is None:
                return ""
            return f"{v:g}" if isinstance(v, (int, float)) else str(v)

        def insert(parent, node):
            if counter["n"] >= MAX_TREE_NODES:
                counter["truncated"] = True
                return
            counter["n"] += 1
            move = node.get("move")
            label = "ROOT" if move is None else f"col {move + 1}"
            label += f"  [{node.get('type', '')}]"
            if node.get("pruned"):
                label += "  (pruned)"
            tags = ["max" if node.get("type") == "MAX" else "min"]
            if node.get("pruned"):
                tags.append("pruned")
            if node.get("is_leaf"):
                tags.append("leaf")
            iid = self.tree.insert(parent, "end", text=label, open=(parent == ""),
                                   values=(fmt(node.get("value")), fmt(node.get("alpha")),
                                           fmt(node.get("beta"))),
                                   tags=tags)
            self._node_by_iid[iid] = node
            for child in node.get("children", []):
                insert(iid, child)

        insert("", root_node)
        msg = info or f"{counter['n']} nodes shown"
        if counter["truncated"]:
            msg += f"  (display capped at {MAX_TREE_NODES} nodes)"
        self.tree_info_var.set(msg)
        self.graph.set_tree(root_node)

    def show_game_over(self, human, computer):
        if human > computer:
            msg = f"You win!  {human} - {computer}"
        elif computer > human:
            msg = f"Computer wins.  {computer} - {human}"
        else:
            msg = f"Draw.  {human} - {computer}"
        self.set_status("Game over: " + msg)
        self.set_input_enabled(False)
        messagebox.showinfo("Game over", msg, parent=self.root)

    def show_error(self, text):
        messagebox.showwarning("Connect 4", text, parent=self.root)

    def schedule(self, ms, fn):
        """Run fn after ms milliseconds (lets the controller keep the UI responsive)."""
        self.root.after(ms, fn)

    def run(self):
        self.root.mainloop()

    # ------------------------------------------------------------------
    # Drawing helpers
    # ------------------------------------------------------------------
    def _cell_center(self, row, col):
        x = PAD + col * CELL + CELL / 2
        y = PAD + (row + 1) * CELL + CELL / 2   # +1: first CELL row is the drop/hover area
        return x, y

    def _board_rect(self):
        return PAD, PAD + CELL, PAD + self.cols * CELL, PAD + (self.rows + 1) * CELL

    @staticmethod
    def _round_rect_pts(x0, y0, x1, y1, r, steps=10):
        """Polygon points of a rectangle with rounded corners."""
        pts = []
        # (corner x, corner y, start angle) going clockwise from the top-left
        for cx, cy, a0 in ((x0 + r, y0 + r, 180), (x1 - r, y0 + r, 270),
                           (x1 - r, y1 - r, 0), (x0 + r, y1 - r, 90)):
            for i in range(steps + 1):
                a = math.radians(a0 + 90 * i / steps)
                pts += [cx + r * math.cos(a), cy + r * math.sin(a)]
        return pts

    def _draw_backdrop(self):
        """Panel behind the discs (shows through empty holes); same rounded shape as the board."""
        x0, y0, x1, y1 = self._board_rect()
        self.canvas.create_polygon(self._round_rect_pts(x0, y0, x1, y1, BOARD_RADIUS),
                                   fill=BACKDROP_COLOR, outline="", tags="backdrop")

    def _draw_front_plate(self):
        """Blue front plate with real holes. Canvas polygons can't have holes, so each
        cell is built from 4 corner pieces (square corner minus quarter circle).
        The 4 pieces on the board's outer corners get a rounded outer corner."""
        h, r, R = CELL / 2, HOLE_R, BOARD_RADIUS
        steps = 14
        for row in range(self.rows):
            for col in range(self.cols):
                cx, cy = self._cell_center(row, col)
                for sx in (-1, 1):
                    for sy in (-1, 1):
                        outer_x = (col == 0 and sx == -1) or (col == self.cols - 1 and sx == 1)
                        outer_y = (row == 0 and sy == -1) or (row == self.rows - 1 and sy == 1)
                        corner_x, corner_y = cx + sx * h, cy + sy * h
                        # hole-side of the piece: edge point -> quarter arc -> edge point
                        pts = [corner_x, cy,                  # on the vertical cell edge
                               cx + sx * r, cy]               # start of the hole arc
                        for i in range(1, steps):
                            t = (math.pi / 2) * i / steps
                            pts += [cx + sx * r * math.cos(t), cy + sy * r * math.sin(t)]
                        pts += [cx, cy + sy * r,              # end of the hole arc
                                cx, corner_y]                 # on the horizontal cell edge
                        if outer_x and outer_y:               # rounded outer corner of the board
                            ccx, ccy = corner_x - sx * R, corner_y - sy * R
                            for i in range(0, 11):
                                t = (math.pi / 2) * i / 10
                                pts += [ccx + sx * R * math.sin(t), ccy + sy * R * math.cos(t)]
                        else:                                 # ordinary square corner
                            pts += [corner_x, corner_y]
                        # same-colour outline closes the 1px seams between pieces
                        self.canvas.create_polygon(pts, fill=BOARD_BG, outline=BOARD_BG,
                                                   tags="board")
                # darker ring around the hole for depth
                self.canvas.create_oval(cx - r, cy - r, cx + r, cy + r, fill="",
                                        outline="#1637a0", width=2, tags="board")
        # crisp border following the rounded outline of the whole board
        x0, y0, x1, y1 = self._board_rect()
        self.canvas.create_polygon(self._round_rect_pts(x0, y0, x1, y1, R), fill="",
                                   outline="#1637a0", width=3, tags="board")

    def _draw_empty_board(self):
        self.draw_board([[EMPTY] * self.cols for _ in range(self.rows)])

    def _make_disc(self, x, y, player, tag):
        """Draw a disc centered at (x, y) BEHIND the front plate."""
        if self.img.get(player):
            item = self.canvas.create_image(x, y, image=self.img[player], tags=tag)
        else:
            r = HOLE_R + 2
            color = HUMAN_COLOR if player == HUMAN else COMPUTER_COLOR
            item = self.canvas.create_oval(x - r, y - r, x + r, y + r, fill=color,
                                           outline="", tags=tag)
        self.canvas.tag_lower(item, "board")
        return item

    def _draw_cell(self, row, col, value):
        if value == EMPTY:          # nothing to draw: the backdrop shows through the hole
            return
        x, y = self._cell_center(row, col)
        self._make_disc(x, y, value, "disc")

    # ------------------------------------------------------------------
    # Event handlers
    # ------------------------------------------------------------------
    def _col_from_x(self, x):
        c = int((x - PAD) // CELL)
        return c if 0 <= c < self.cols else None

    def _on_motion(self, event):
        if not self._input_enabled or self._animating:
            return
        c = self._col_from_x(event.x)
        if c == self._hover_col:
            return
        self._hover_col = c
        self.canvas.delete("hover")
        if c is not None:
            x = PAD + c * CELL + CELL / 2
            y = PAD + CELL / 2
            self._make_disc(x, y, HUMAN, "hover")

    def _on_leave(self, _event):
        self._hover_col = None
        self.canvas.delete("hover")

    def _on_click(self, event):
        if not self._input_enabled or self._animating:
            return
        c = self._col_from_x(event.x)
        if c is None:
            return
        if self._waiting_move:                  # a blocked get_human_move() is waiting
            self._col_choice = c
            self._click_var.set(self._click_var.get() + 1)
        elif self._on_column_click:
            self._on_column_click(c)

    def _on_tree_select(self, _event):
        sel = self.tree.selection()
        if not sel:
            return
        node = self._node_by_iid.get(sel[0])
        if node:
            self._show_node(node)

    def _show_node(self, node):
        """Show board + values of one tree node in the details box (used by graph and list)."""
        lines = []
        b = node.get("board")
        if b:
            sym = {EMPTY: ".", HUMAN: "H", COMPUTER: "C"}
            lines.append(" ".join(str(i + 1) for i in range(len(b[0]))))
            for row in b:
                lines.append(" ".join(sym[v] for v in row))
            lines.append("")
        v = node.get("value")
        lines.append(f"Type : {node.get('type', '')}")
        lines.append(f"Value: {v if v is not None else '-'}"
                     + ("  (heuristic)" if node.get("is_leaf") else ""))
        lines.append(f"Alpha: {node.get('alpha')}   Beta: {node.get('beta')}")
        if node.get("pruned"):
            lines.append("Pruned by alpha-beta")
        self._set_node_text("\n".join(lines))

    def _set_node_text(self, text):
        self.node_text.configure(state="normal")
        self.node_text.delete("1.0", "end")
        self.node_text.insert("1.0", text)
        self.node_text.configure(state="disabled")

    def _set_open(self, flag):
        def rec(iid):
            self.tree.item(iid, open=flag)
            for ch in self.tree.get_children(iid):
                rec(ch)
        for top in self.tree.get_children():
            rec(top)
            self.tree.item(top, open=True)


GameView = ConnectFourView      # name used by main.py


# ----------------------------------------------------------------------
# Quick demo so you can test the view alone:  python view.py
# ----------------------------------------------------------------------
if __name__ == "__main__":
    view = ConnectFourView()
    state = [[EMPTY] * 7 for _ in range(6)]

    def demo_click(col):
        for r in range(5, -1, -1):
            if state[r][col] == EMPTY:
                state[r][col] = HUMAN
                view.set_input_enabled(False)
                view.animate_drop(col, r, HUMAN, lambda: view.set_input_enabled(True))
                break

    def demo_start(settings):
        print("settings:", settings)
        for r in range(6):
            for c in range(7):
                state[r][c] = EMPTY
        view.draw_board(state)
        view.update_scores(0, 0)
        view.set_input_enabled(True)
        view.set_status(f"Your turn  (K = {settings['k']})")
        view.show_tree({
            "move": None, "type": "MAX", "value": 5, "alpha": "-inf", "beta": "inf", "board": state,
            "children": [
                {"move": 3, "type": "MIN", "value": 5, "alpha": "-inf", "beta": "inf", "board": state,
                 "children": [{"move": 2, "type": "MAX", "value": 5, "is_leaf": True, "board": state}]},
                {"move": 4, "type": "MIN", "value": 2, "pruned": True, "board": state},
            ]}, info="demo tree")

    view.set_column_click_handler(demo_click)
    view.set_start_handler(demo_start)
    view.run()      # the home page is shown automatically

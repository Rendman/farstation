"""About boxes for FarStation and Farpoint: a banner, tabbed pages (General, Credits, Components) and OK,
in the system theme (FarStation's lilac).

    import aboutbox
    aboutbox.show(parent, product='FarStation', subtitle='Thin-client firmware',
                  details=[('Firmware slot', 'A'), ...], components=[('Debian', '13'), ...],
                  icon='/path/to/icon.svg')

components: (name, what) pairs, or rows of three or more columns whose first row is the headings.

The small smiley in the lower right corner opens a maze that walks itself; the arrow keys take over,
Space hands back.
"""
import math
import random

import gi
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk  # noqa: E402

CREDITS = [
    ('JD Steffen', 'Idea, design, hardware and testing', None),
    ('Claude', 'Software engineering (Anthropic)', 'claude'),
]

LILAC = (0xA4 / 255, 0x7D / 255, 0xAB / 255)        # the theme's accent (title bars, selection)
LILAC_DARK = (0x75 / 255, 0x55 / 255, 0x7D / 255)   # its focus colour
LILAC_LIGHT = (0xD6 / 255, 0xB9 / 255, 0xDC / 255)

# Only what the theme has no say in: the smiley button stays flat, the pages sit on the base colour.
CSS = b"""
button.about-smiley { background: none; border: none; box-shadow: none; padding: 0; min-height: 0; min-width: 0; }
.about-page { background-color: @theme_base_color; }
.about-box notebook > header.top > tabs > tab:checked { box-shadow: inset 0 -3px @theme_selected_bg_color; }
"""

_css_loaded = False


def _load_css():
    global _css_loaded
    if _css_loaded:
        return
    provider = Gtk.CssProvider()
    provider.load_from_data(CSS)
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), provider,
                                             Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    _css_loaded = True


# ---------------------------------------------------------------------------------------------- drawing

def _rounded(cr, x, y, w, h, r):
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()


def draw_claude_mark(cr, cx, cy, radius):
    """A small orange starburst: rounded rays around a centre (drawn here, not a copy of any logo file)."""
    cr.save()
    cr.set_source_rgb(0.85, 0.47, 0.34)
    cr.set_line_cap(1)   # round
    rays = 11
    for i in range(rays):
        a = i * 2 * math.pi / rays + 0.15
        inner = radius * 0.18
        outer = radius * (1.0 if i % 2 == 0 else 0.78)
        cr.set_line_width(radius * 0.26)
        cr.move_to(cx + inner * math.cos(a), cy + inner * math.sin(a))
        cr.line_to(cx + outer * math.cos(a), cy + outer * math.sin(a))
        cr.stroke()
    cr.restore()


def _smiley(cr, size, hover):
    r = size / 2 - 1
    cx = cy = size / 2
    cr.arc(cx, cy, r, 0, 2 * math.pi)
    cr.set_source_rgb(1.0, 0.87 if hover else 0.82, 0.2 if hover else 0.15)
    cr.fill_preserve()
    cr.set_source_rgb(0.45, 0.33, 0.0)
    cr.set_line_width(1)
    cr.stroke()
    cr.set_source_rgb(0.1, 0.1, 0.1)
    for ex in (cx - r * 0.35, cx + r * 0.35):
        cr.arc(ex, cy - r * 0.25, r * 0.12, 0, 2 * math.pi)
        cr.fill()
    cr.set_line_width(max(1.0, r * 0.14))
    cr.arc(cx, cy + r * 0.02, r * 0.55, math.pi * 0.2, math.pi * 0.8)
    cr.stroke()


class _Banner(Gtk.DrawingArea):
    def __init__(self, product, subtitle, icon):
        super().__init__()
        self.product, self.subtitle = product, subtitle
        self.pix = None
        if icon:
            try:
                self.pix = GdkPixbuf.Pixbuf.new_from_file_at_size(icon, 84, 58)   # (fits a wide logo too)
            except GLib.Error:
                self.pix = None
        self.set_size_request(-1, 78)
        self.connect('draw', self.on_draw)

    def on_draw(self, _w, cr):
        import cairo
        w, h = self.get_allocated_width(), self.get_allocated_height()
        g = cairo.LinearGradient(0, 0, w, 0)
        g.add_color_stop_rgb(0, *LILAC_DARK)
        g.add_color_stop_rgb(0.6, *LILAC)
        g.add_color_stop_rgb(1, *LILAC_LIGHT)
        cr.rectangle(0, 0, w, h)
        cr.set_source(g)
        cr.fill()
        x = 18
        if self.pix:
            Gdk.cairo_set_source_pixbuf(cr, self.pix, 16, (h - self.pix.get_height()) / 2)
            cr.paint()
            x = 16 + self.pix.get_width() + 14
        cr.select_font_face('Sans', 0, 1)
        cr.set_font_size(26)
        cr.set_source_rgba(0, 0, 0.15, 0.45)
        cr.move_to(x + 1, 43)
        cr.show_text(self.product)
        cr.set_source_rgb(1, 1, 1)
        cr.move_to(x, 42)
        cr.show_text(self.product)
        cr.select_font_face('Sans', 0, 0)
        cr.set_font_size(11)
        cr.set_source_rgba(1, 1, 1, 0.92)
        cr.move_to(x + 1, 61)
        cr.show_text(self.subtitle)
        cr.rectangle(0, h - 2, w, 2)   # a darker edge under the banner
        cr.set_source_rgb(*LILAC_DARK)
        cr.fill()
        return False


def _grid(rows, name_width=130):
    grid = Gtk.Grid(column_spacing=12, row_spacing=4)
    for i, (k, v) in enumerate(rows):
        a = Gtk.Label(label=k + ':', xalign=0)
        a.set_opacity(0.75)
        a.set_size_request(name_width, -1)
        b = Gtk.Label(label=v, xalign=0, selectable=True, wrap=True, max_width_chars=44)
        grid.attach(a, 0, i, 1, 1)
        grid.attach(b, 1, i, 1, 1)
    return grid


def _table(headers, rows):
    """Components in columns (e.g. part / Farstation and Linux host / Windows host), headings in bold."""
    grid = Gtk.Grid(column_spacing=14, row_spacing=4)
    for c, h in enumerate(headers):
        lab = Gtk.Label(xalign=0)
        lab.set_markup('<b>%s</b>' % GLib.markup_escape_text(h))
        grid.attach(lab, c, 0, 1, 1)
    for r, row in enumerate(rows, start=1):
        for c, text in enumerate(row):
            lab = Gtk.Label(label=text, xalign=0, yalign=0, selectable=c > 0, wrap=True, max_width_chars=26)
            if c == 0:
                lab.set_opacity(0.75)
            grid.attach(lab, c, r, 1, 1)
    return grid


def _credits_page():
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, margin=14)
    head = Gtk.Label(xalign=0)
    head.set_markup('<b>Made by</b>')
    box.pack_start(head, False, False, 0)
    for name, role, mark in CREDITS:
        row = Gtk.Box(spacing=10)
        icon = Gtk.DrawingArea()
        icon.set_size_request(22, 22)
        if mark == 'claude':
            icon.connect('draw', lambda _w, cr: (draw_claude_mark(cr, 11, 11, 10), False)[1])
        else:
            icon.connect('draw', _person_icon)
        row.pack_start(icon, False, False, 0)
        texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        n = Gtk.Label(xalign=0)
        n.set_markup('<b>%s</b>' % GLib.markup_escape_text(name))
        r = Gtk.Label(label=role, xalign=0)
        r.set_opacity(0.75)
        texts.pack_start(n, False, False, 0)
        texts.pack_start(r, False, False, 0)
        row.pack_start(texts, False, False, 0)
        box.pack_start(row, False, False, 0)
    return box


def _person_icon(_w, cr):
    cr.set_source_rgb(*LILAC_DARK)
    cr.arc(11, 7, 4.5, 0, 2 * math.pi)
    cr.fill()
    cr.arc(11, 22, 8.5, math.pi, 2 * math.pi)
    cr.fill()
    return False


# ---------------------------------------------------------------------------------------------- the box

def show(parent, product, subtitle='', details=(), components=(), icon=None, note=''):
    """Shows the about box (non-modal, the system's own window frame); returns the window."""
    _load_css()
    win = Gtk.Window(title='About ' + product)
    win.get_style_context().add_class('about-box')
    win.set_resizable(False)
    win.set_type_hint(Gdk.WindowTypeHint.DIALOG)
    win.set_default_size(470, -1)
    if parent is not None:
        win.set_transient_for(parent)
        win.set_position(Gtk.WindowPosition.CENTER_ON_PARENT)
    else:
        win.set_position(Gtk.WindowPosition.CENTER)
    if icon:
        try:
            win.set_icon_from_file(icon)
        except GLib.Error:
            pass
    body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    win.add(body)
    body.pack_start(_Banner(product, subtitle, icon), False, False, 0)

    pages = Gtk.Notebook(margin=10)
    general = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, margin=14)
    title = Gtk.Label(xalign=0)
    title.set_markup('<b>%s</b>' % GLib.markup_escape_text(product))
    general.pack_start(title, False, False, 0)
    if details:
        general.pack_start(_grid(details), False, False, 0)
    if note:
        n = Gtk.Label(label=note, xalign=0, wrap=True, max_width_chars=60)
        n.set_opacity(0.75)
        general.pack_start(n, False, False, 0)
    pages.append_page(_page(general), Gtk.Label(label='General'))
    pages.append_page(_page(_credits_page()), Gtk.Label(label='Credits'))
    if components:
        comp = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin=14)
        lead = Gtk.Label(xalign=0)
        lead.set_markup('<b>Built on</b>')
        comp.pack_start(lead, False, False, 0)
        if components and len(components[0]) > 2:   # the first row names the columns
            comp.pack_start(_table(components[0], components[1:]), False, False, 0)
        else:
            comp.pack_start(_grid(components), False, False, 0)
        pages.append_page(_page(comp), Gtk.Label(label='Components'))
    body.pack_start(pages, True, True, 0)

    sep = Gtk.Separator()
    sep.set_margin_start(10)
    sep.set_margin_end(10)
    body.pack_start(sep, False, False, 0)
    bottom = Gtk.Box(spacing=8, margin=10)
    ok = Gtk.Button(label='OK')
    ok.set_size_request(80, -1)
    ok.connect('clicked', lambda *_: win.close())
    smiley = Gtk.Button()
    smiley.get_style_context().add_class('about-smiley')
    smiley.set_relief(Gtk.ReliefStyle.NONE)
    smiley.set_valign(Gtk.Align.END)
    face = Gtk.DrawingArea()
    face.set_size_request(14, 14)
    face.hover = False
    face.connect('draw', lambda w, cr: (_smiley(cr, 14, w.hover), False)[1])
    smiley.add(face)
    smiley.set_tooltip_text(':)')
    smiley.connect('enter-notify-event', lambda *_: (setattr(face, 'hover', True), face.queue_draw()))
    smiley.connect('leave-notify-event', lambda *_: (setattr(face, 'hover', False), face.queue_draw()))
    smiley.connect('clicked', lambda *_: Maze(win))
    bottom.pack_end(smiley, False, False, 0)
    bottom.pack_end(ok, False, False, 0)
    body.pack_start(bottom, False, False, 0)

    win.connect('key-press-event', lambda _w, ev: win.close() if ev.keyval in (Gdk.KEY_Escape, Gdk.KEY_Return) else None)
    win.show_all()
    ok.grab_focus()
    return win


def _page(child):
    """A notebook page on the theme's base colour."""
    box = Gtk.EventBox()
    box.get_style_context().add_class('about-page')
    box.add(child)
    return box


# ---------------------------------------------------------------------------------------------- maze

class Maze(Gtk.Window):
    """A first-person maze that walks itself (keeping a hand on the right wall) towards a glowing exit.
    Arrow keys take over; Space lets it walk again; Escape closes. A new maze follows each exit."""
    W, H, CELLS = 480, 320, 9
    FOV = math.pi / 3

    def __init__(self, parent):
        super().__init__(title='Maze')
        self.set_transient_for(parent)
        self.set_position(Gtk.WindowPosition.CENTER_ON_PARENT)
        self.set_resizable(False)
        self.area = Gtk.DrawingArea()
        self.area.set_size_request(self.W, self.H)
        self.area.connect('draw', self.on_draw)
        self.add(self.area)
        self.connect('key-press-event', self.on_key)
        self.connect('destroy', lambda *_: GLib.source_remove(self.timer))
        self.auto = True
        self.mazes = 0
        self.new_maze()
        self.timer = GLib.timeout_add(33, self.tick)
        self.show_all()

    # A grid of (2n+1)^2: odd coordinates are cells, the rest walls carved by a depth-first walk.
    def new_maze(self):
        n = self.CELLS
        size = 2 * n + 1
        g = [[1] * size for _ in range(size)]
        stack = [(1, 1)]
        g[1][1] = 0
        while stack:
            x, y = stack[-1]
            nxt = [(x + dx, y + dy, x + dx // 2, y + dy // 2) for dx, dy in ((2, 0), (-2, 0), (0, 2), (0, -2))
                   if 0 < x + dx < size and 0 < y + dy < size and g[y + dy][x + dx] == 1]
            if not nxt:
                stack.pop()
                continue
            nx, ny, wx, wy = random.choice(nxt)
            g[wy][wx] = g[ny][nx] = 0
            stack.append((nx, ny))
        self.grid = g
        self.exit = (size - 2, size - 2)
        self.px, self.py = 1.5, 1.5
        self.angle = 0.0 if g[1][2] == 0 else math.pi / 2
        self.target = None           # (x, y, angle) the walker is heading to
        self.fade = 1.0              # fades in a new maze
        self.mazes += 1
        self.hue = random.random()

    def wall(self, x, y):
        if 0 <= int(y) < len(self.grid) and 0 <= int(x) < len(self.grid):
            return self.grid[int(y)][int(x)]
        return 1

    # Right-hand rule, one cell (two grid squares) at a time, turning in place first.
    def plan(self):
        cx, cy = int(self.px), int(self.py)
        heading = round(self.angle / (math.pi / 2)) % 4
        dirs = [(1, 0), (0, 1), (-1, 0), (0, -1)]   # east, south, west, north (screen y grows down)
        for turn in (1, 0, -1, 2):                     # right, ahead, left, back
            h = (heading + turn) % 4
            dx, dy = dirs[h]
            if self.grid[cy + dy][cx + dx] == 0:
                ang = self.angle + turn * math.pi / 2 if turn != 2 else self.angle + math.pi
                return (cx + 2 * dx + 0.5, cy + 2 * dy + 0.5, ang)
        return None

    def tick(self):
        if self.auto:
            if self.target is None:
                self.target = self.plan()
            if self.target:
                tx, ty, ta = self.target
                da = ta - self.angle
                if abs(da) > 0.01:
                    self.angle += max(-0.14, min(0.14, da))
                else:
                    self.angle = ta
                    dx, dy = tx - self.px, ty - self.py
                    dist = math.hypot(dx, dy)
                    step = 0.12
                    if dist <= step:
                        self.px, self.py, self.target = tx, ty, None
                    else:
                        self.px += dx / dist * step
                        self.py += dy / dist * step
        if (int(self.px), int(self.py)) == self.exit:
            self.new_maze()
        self.fade = max(0.0, self.fade - 0.04)
        self.area.queue_draw()
        return True

    def on_key(self, _w, ev):
        k = ev.keyval
        if k == Gdk.KEY_Escape:
            self.destroy()
            return True
        if k == Gdk.KEY_space:
            self.auto = True
            self.angle = round(self.angle / (math.pi / 2)) * (math.pi / 2)
            self.px, self.py = int(self.px) | 1, int(self.py) | 1   # back to a cell centre
            self.px += 0.5
            self.py += 0.5
            self.target = None
            return True
        moves = {Gdk.KEY_Up: 0.18, Gdk.KEY_Down: -0.18}
        turns = {Gdk.KEY_Left: -0.12, Gdk.KEY_Right: 0.12}
        if k in turns:
            self.auto, self.target = False, None
            self.angle += turns[k]
        elif k in moves:
            self.auto, self.target = False, None
            nx = self.px + math.cos(self.angle) * moves[k]
            ny = self.py + math.sin(self.angle) * moves[k]
            if not self.wall(nx, self.py):
                self.px = nx
            if not self.wall(self.px, ny):
                self.py = ny
        return True

    def _wall_rgb(self, side, dist, exit_tile):
        if exit_tile:
            base = (0.25, 0.95, 0.55)
        else:
            import colorsys
            base = colorsys.hsv_to_rgb((self.hue + (0.08 if side else 0)) % 1, 0.45, 0.85 if side else 1.0)
        shade = max(0.18, 1.0 - dist / 9.0)
        return tuple(c * shade for c in base)

    def on_draw(self, _w, cr):
        import cairo
        w, h = self.W, self.H
        sky = cairo.LinearGradient(0, 0, 0, h / 2)
        sky.add_color_stop_rgb(0, 0.05, 0.07, 0.18)
        sky.add_color_stop_rgb(1, 0.20, 0.26, 0.45)
        cr.rectangle(0, 0, w, h / 2)
        cr.set_source(sky)
        cr.fill()
        floor = cairo.LinearGradient(0, h / 2, 0, h)
        floor.add_color_stop_rgb(0, 0.10, 0.09, 0.08)
        floor.add_color_stop_rgb(1, 0.33, 0.29, 0.24)
        cr.rectangle(0, h / 2, w, h / 2)
        cr.set_source(floor)
        cr.fill()
        cols = 160
        cw = w / cols
        ex, ey = self.exit
        for i in range(cols):
            ray = self.angle + (i / cols - 0.5) * self.FOV
            rdx, rdy = math.cos(ray), math.sin(ray)
            mx, my = int(self.px), int(self.py)
            ddx = abs(1 / rdx) if rdx else 1e9
            ddy = abs(1 / rdy) if rdy else 1e9
            sx, sdx = (-1, (self.px - mx) * ddx) if rdx < 0 else (1, (mx + 1 - self.px) * ddx)
            sy, sdy = (-1, (self.py - my) * ddy) if rdy < 0 else (1, (my + 1 - self.py) * ddy)
            side = 0
            for _ in range(64):
                if sdx < sdy:
                    sdx += ddx
                    mx += sx
                    side = 0
                else:
                    sdy += ddy
                    my += sy
                    side = 1
                if self.wall(mx, my):
                    break
            dist = (sdx - ddx) if side == 0 else (sdy - ddy)
            dist = max(0.05, dist * math.cos(ray - self.angle))
            line = min(h * 2, 0.8 * h / dist)
            near_exit = abs(mx - ex) + abs(my - ey) == 1
            rgb = self._wall_rgb(side, dist, near_exit)
            hit = (self.py + dist / math.cos(ray - self.angle) * rdy) if side == 0 else \
                  (self.px + dist / math.cos(ray - self.angle) * rdx)
            frac = hit - math.floor(hit)
            if frac < 0.035 or frac > 0.965:   # a seam where two blocks meet: corners read as corners
                rgb = tuple(c * 0.55 for c in rgb)
            top = (h - line) / 2
            cr.set_source_rgb(*rgb)
            cr.rectangle(i * cw, top, cw + 0.6, line)
            cr.fill()
            cr.set_source_rgb(*(c * 0.6 for c in rgb))   # trim along the top and bottom of the wall
            cr.rectangle(i * cw, top, cw + 0.6, max(1.0, line * 0.04))
            cr.rectangle(i * cw, top + line - max(1.0, line * 0.04), cw + 0.6, max(1.0, line * 0.04))
            cr.fill()
        cr.select_font_face('Sans', 0, 0)
        cr.set_font_size(10)
        cr.set_source_rgba(1, 1, 1, 0.55)
        cr.move_to(8, h - 8)
        cr.show_text('Maze %d   %s' % (self.mazes, 'walking - arrows to drive' if self.auto else 'you drive - Space to let go'))
        if self.fade > 0:
            cr.rectangle(0, 0, w, h)
            cr.set_source_rgba(0, 0, 0, self.fade)
            cr.fill()
        return False


if __name__ == '__main__':   # (try it: python3 xpabout.py)
    w = show(None, 'FarStation', 'Thin-client firmware', [('Version', 'test')], [('Debian', '13')])
    w.connect('destroy', Gtk.main_quit)
    Gtk.main()

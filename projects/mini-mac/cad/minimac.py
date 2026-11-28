"""Mini Mac case for the Mini Pi: builds the printable STL files.

Run from the repo root:
    uv run --with manifold3d --with numpy projects/mini-mac/cad/minimac.py

Millimetres. World: x = right, y = back (0 = the front face), z = up.
Every size worth checking against the real parts is in the PARTS block below.
"""
import math
import os
import pathlib
import struct
import zipfile

import numpy as np
from manifold3d import CrossSection, JoinType, Manifold

OUT = pathlib.Path(__file__).resolve().parent.parent / "print"
SEG = 40  # segments for round things

# ---------- the case (1984 Macintosh proportions: H / W = 1.40) ----------
W, H = 108.0, 152.0
FOOT = 14.0          # the narrow band at the bottom; the drive lies inside it
TILT = 4.0           # the face leans back 4°
EXTRA = 7.0          # the screen leans 7° more inside its frame
R = 14.0             # thickness of the front piece (bezel)
WALL = 2.4
ROUND = 3.0          # outer edge rounding
CHAMFER = 18.0       # sloped corner at the top back (45°, prints without supports)

# ---------- PARTS: check these when the parts arrive ----------
# The front piece is made for one screen. MINIMAC_SCREEN=3.2 builds it for the old 3.2" instead.
# board outline, glass front to the back of its board, window, window shift, tabs on the long edges (x from, to)
SCREENS = {
    # lcdwiki MPI3501 drawing; picture 73.44 × 48.96, plus a small margin. Ken's photos of the real one:
    # picture ~1 mm off centre, away from the glass's ribbon end. Mounted with its pin header along
    # the bottom, that end is on the left seen from the front. Stack: the first print at 7.8 left the
    # hooks ~1 mm loose behind the board, so 6.8 (the springy hooks now grip it snugly).
    # Window: the second print showed the glass's silver edge ~1 mm at the bottom and ~0.6 at the top,
    # so it is 1.4 mm shorter and 0.25 lower than first drawn.
    "3.5": ((85.42, 55.60), 6.8, (76.0, 50.2), (1.0, -0.25), []),
    # "3.2 TFT for RPi 2/B+/B V4.2", measured from Ken's photos; picture 65.28 × 48.96.
    # Its buttons' end on the left, pin header along the bottom; the picture sits 1.5 mm toward the buttons.
    "3.2": ((85.4, 55.4), 6.6, (67.0, 50.4), (-1.5, 0.0), [(-27.0, -10.0), (11.0, 27.5)]),
}
SCREEN_NAME = os.environ.get("MINIMAC_SCREEN", "3.5")
SCREEN, SCREEN_STACK, WINDOW, WINDOW_SHIFT, SCREEN_TABS = SCREENS[SCREEN_NAME]
TAB_OUT = 3.0                 # room for the tabs, past the board edge
DRIVE = (69.85, 100.45, 7.0)  # 2.5" drive standard (SFF-8201)
DRIVE_PINS = (61.72, 14.0)    # bottom screw holes: spacing, distance from the non-connector end
PLUG = (50.0, 10.0, 15.0)     # SATA-USB plug head: width, height, length (measure!)
PLUG_X = 0.0                  # sideways position of the plug, to line it up with the drive
STICK = (56.9, 21.3, 10.9)     # SanDisk Ultra USB 3.0 (plastic): length, width, thickness
STICK_Y0 = 47.0               # its front end, in the bottom band under the shelf
SPLIT_A = (30.0, 16.0, 9.0)   # MOGOOD splitter heads, roughly: USB-A socket (length, width, height)
SPLIT_C = (24.0, 11.0, 6.5)   # its USB-C plug and USB-C power socket
USBC_HOLE = (12.4, 6.8)       # the splitter's ⚡ socket, through the back wall (the gauge's hole 3)
USBC_X = 33.0                 # its centre (x): the cradle clears the Pi's board edge
USBC_EARS = 10.2              # cradle screws (M3 × 12), either side of the socket; the blue test fitted
LOGO_SIZE = 16.0              # the raspberry logo, top of the leaves to the bottom of the berry
LOGO_AT = (-36.0, 17.0)       # its centre on the face (x, up the face), where the Mac had its apple
LOGO_DEPTH = 1.2              # pocket depth = thickness of the red piece, so it sits flush
LOGO_GAP = 0.15               # clearance all round, for a press fit with a drop of glue
LOGO_DOME = 1.0               # each little ball of the berry is domed and stands out of the face this much
FLOPPY_SLOT = (40.0, 4.5)     # the floppy slot: one straight cut through the front piece
                              # (a recess around a thin slot printed as a messy bridge, face down)
PI_PORTS = [(9.0, 13.2, 16.0), (27.0, 13.2, 16.0), (45.75, 15.9, 13.5)]  # Pi 4: USB 2, USB 3, network
                                                                          # (centre from the board edge, width, height)
PORT_OVER = 2.5               # how far the ports stick out past the board edge

# ---------- the top: a dip between two grilles, like the Mac's handle, holding a removable bin ----------
# Lift the bin out to clean it; the opening it leaves is right above the Pi's 4 screws.
GROOVE_W, GROOVE_D = 82.0, 5.0    # the dip across the top, between the two grilles
BIN = (76.0, 74.0, 69.0)          # bin outside: width, front to back, centre y
BIN_FLOOR = 102.0                 # tray floor (z): the screen's ribbon passes under its front
WELL = (36.0, 36.0, 57.0)         # deep pen well at the back right: width, front to back, bottom z
                                  # (9 mm above the Pi's ports)
BIN_WALL, BIN_GAP, BIN_R = 1.6, 0.4, 5.0
GRILLE = (40.0, 104.0, 4.0, 1.8)  # air slots in the two grilles: first y, last y, step, slot width

# ---------- derived layout ----------
T, E = math.radians(TILT), math.radians(EXTRA)
FACE_Y0, FACE_T = 2.5, 3.0                 # front wall of the band
FOOT_Y0 = FACE_Y0 + FACE_T                 # inside of that wall
DRIVE_Y0 = FOOT_Y0 + 0.2
DRIVE_Y1 = DRIVE_Y0 + DRIVE[1]
D = 128.0
assert D - WALL - (DRIVE_Y1 + PLUG[2]) >= 4.0, "plug head too long: make D bigger"
FLOOR = 2.0                                # the drive lies on the bottom of the case
BAY_W = 75.0
SHELF_Z = 23.0                             # underside of the shelf the Pi stands on, high enough
SHELF_Y0 = 39.0                            # to tilt the drive out from under it (front of the shelf)
PI_X = -10.0                               # Pi centre line (x)
PI_Y0 = D - WALL - 0.4 - 85.0              # front edge of the board: its ports reach the back wall
SHELF = SHELF_Z + WALL                     # top of the shelf
BOARD_Z = SHELF + 5.0                      # underside of the Pi board
YC, SCREEN_DEPTH = (105.0 - FOOT) / math.cos(T), 10.0
TOP_FRONT_Y = (H - FOOT) * math.tan(T)


# ---------- helpers ----------
def box(x0, x1, y0, y1, z0, z1):
    return Manifold.cube([x1 - x0, y1 - y0, z1 - z0]).translate([x0, y0, z0])


def cbox(cx, cy, cz, sx, sy, sz):
    return box(cx - sx / 2, cx + sx / 2, cy - sy / 2, cy + sy / 2, cz - sz / 2, cz + sz / 2)


def cyl_z(x, y, z0, z1, d, d1=None, seg=SEG):
    return Manifold.cylinder(z1 - z0, d / 2, (d1 if d1 else d) / 2, seg).translate([x, y, z0])


def cyl_x(x0, x1, y, z, d):
    return Manifold.cylinder(x1 - x0, d / 2, d / 2, SEG).rotate([0, 90, 0]).translate([x0, y, z])


def cyl_y(x, y0, y1, z, d):
    return Manifold.cylinder(y1 - y0, d / 2, d / 2, SEG).rotate([-90, 0, 0]).translate([x, y0, z])


def rrect(w, h, r, z0, z1, cx=0.0, cy=0.0):
    """Rounded rectangle slab (in x, y), from z0 to z1."""
    pts = [(cx + sx * (w / 2 - r), cy + sy * (h / 2 - r)) for sx in (-1, 1) for sy in (-1, 1)]
    return Manifold.batch_hull([cyl_z(px, py, z0, z1, 2 * r) for px, py in pts])


def inset(poly, d):
    """Shrink a convex counter-clockwise polygon by d."""
    lines = []
    n = len(poly)
    for i in range(n):
        (x0, y0), (x1, y1) = poly[i], poly[(i + 1) % n]
        L = math.hypot(x1 - x0, y1 - y0)
        nx, ny = -(y1 - y0) / L, (x1 - x0) / L          # inward normal for CCW
        lines.append(((x0 + nx * d, y0 + ny * d), (x1 - x0, y1 - y0)))
    out = []
    for i in range(n):
        (p, r), (q, s) = lines[i - 1], lines[i]
        den = r[0] * s[1] - r[1] * s[0]
        t = ((q[0] - p[0]) * s[1] - (q[1] - p[1]) * s[0]) / den
        out.append((p[0] + t * r[0], p[1] + t * r[1]))
    return out


def rounded_prism(profile_yz, x_half, inset_by, r):
    """Convex side profile (y, z) extruded across x, shrunk by inset_by, edges rounded with radius r."""
    pts = inset(profile_yz, inset_by + r)
    xh = x_half - inset_by - r
    s = Manifold.sphere(r, 24)
    return Manifold.batch_hull([s.translate([sx * xh, y, z]) for sx in (-1, 1) for (y, z) in pts])


def rounded_box(x0, x1, y0, y1, z0, z1, r):
    s = Manifold.sphere(r, 24)
    return Manifold.batch_hull([s.translate([x, y, z]) for x in (x0 + r, x1 - r) for y in (y0 + r, y1 - r) for z in (z0 + r, z1 - r)])


# Face frame: x right, y up the face, z out of the face (toward you). The face surface is z = 0.
FACE_M = np.array([[1, 0, 0, 0], [0, math.sin(T), -math.cos(T), 0], [0, math.cos(T), math.sin(T), FOOT]], dtype=float)
# Screen frame, inside the face frame: centred on the glass, tilted back by EXTRA.
SCREEN_IN_FACE = np.array([[1, 0, 0, 0],
                           [0, math.cos(E), math.sin(E), YC],
                           [0, -math.sin(E), math.cos(E), -SCREEN_DEPTH]], dtype=float)


def compose(a, b):
    """a ∘ b for 3×4 affine matrices."""
    A = np.vstack([a, [0, 0, 0, 1]])
    B = np.vstack([b, [0, 0, 0, 1]])
    return (A @ B)[:3]


SCREEN_M = compose(FACE_M, SCREEN_IN_FACE)
in_face = lambda m: m.transform(FACE_M)
in_screen = lambda m: m.transform(SCREEN_M)


# ---------- shapes ----------
PROFILE = [(0.0, FOOT), (D, FOOT), (D, H - CHAMFER), (D - CHAMFER, H), (TOP_FRONT_Y, H)]  # (y, z), CCW
outer = rounded_prism(PROFILE, W / 2, 0.0, ROUND)
cavity = rounded_prism(PROFILE, W / 2, WALL, 0.8)

# Split plane: parallel to the face, R behind it.
n = np.array([0.0, math.cos(T), -math.sin(T)])
split_off = float(np.dot(n, [0.0, 0.0, FOOT]) + R)
behind, front = outer.split_by_plane(n.tolist(), split_off)

TAB_V = (22.0, 132.0)       # where the bezel screws in, measured up the face
TAB_X = W / 2 - WALL - 0.3 - 2.5
TAB_Z = -(R + 6.0)          # screw line, in the face frame


def bezel():
    b = front
    # tabs that reach into the body; the side screws go into them
    for sx in (-1, 1):
        for v in TAB_V:
            b += in_face(cbox(sx * TAB_X, v, -(R + 6.0) + 0.5, 5.0, 8.0, 13.0))
    # screen seat: a ring around the board
    sw, sh = SCREEN[0] + 0.6, SCREEN[1] + 0.6
    out = 2 * TAB_OUT if SCREEN_TABS else 0.0
    ring = rrect(sw + 4, sh + 4 + out, 2, -(SCREEN_STACK - 0.5), 3.0) - box(-sw / 2, sw / 2, -sh / 2, sh / 2, -50, 50)
    b += in_screen(ring)
    # the sloped frame around the screen
    hole = rrect(90.0, 66.0, 6.0, -0.4, 6.0)
    win = in_screen(box(-WINDOW[0] / 2, WINDOW[0] / 2, -WINDOW[1] / 2, WINDOW[1] / 2, -0.6, 0.0).translate([*WINDOW_SHIFT, 0]))
    b -= Manifold.batch_hull([in_face(hole.translate([0, YC, 0])), win])
    # pocket for the screen board, and the four springy hooks that hold it from behind
    b -= in_screen(box(-sw / 2, sw / 2, -sh / 2, sh / 2, -40, 0))
    for x0, x1 in SCREEN_TABS:
        b -= in_screen(box(x0, x1, -sh / 2 - TAB_OUT, sh / 2 + TAB_OUT, -40, 0))
    for sx, cy in latch_spots():
        b -= in_screen(latch_room(sx, cy))
        b += in_screen(latch(sx, cy))
    # screw holes in the tabs
    for sx in (-1, 1):
        for v in TAB_V:
            b -= in_face(cyl_x(sx * TAB_X - 2.6, sx * TAB_X + 2.6, v, TAB_Z, 2.6))
    # face details, all cut in so the face can print flat on the bed
    ys = (43.0 - FOOT) / math.cos(T)
    b -= in_face(rrect(*FLOPPY_SLOT, 0.8, -R - 1, 1.0, 15.0, ys))
    b -= in_face(rrect(9.0, 5.6, 0.8, -2.2, 1.0, 38.5, ys + 0.3))
    b -= in_face(cyl_z(46.0, ys - 1.4, -1.0, 1.0, 1.6))
    b -= in_face(raspberry(*LOGO_AT, -LOGO_DEPTH, 1.0, LOGO_GAP))     # pocket for the red logo piece
    return b


LATCH_W, LATCH_T, LATCH_HOOK, LATCH_ROOT = 10.0, 1.4, 0.8, 1.8


def latch_spots():
    """Two hooks on each short side of the screen, clear of its pin header (screen frame: side, y)."""
    return [(sx, cy) for sx in (-1, 1) for cy in (-12.0, 12.0)]


def latch(sx, cy):
    """A springy arm along the pocket wall; its hook snaps over the back of the screen board."""
    x0 = SCREEN[0] / 2 + 0.3
    tip = -SCREEN_STACK - 2.2
    arm = box(x0, x0 + LATCH_T, cy - LATCH_W / 2, cy + LATCH_W / 2, tip, LATCH_ROOT + 0.5)
    hook = Manifold.batch_hull([box(x0 - LATCH_HOOK, x0 + 0.01, cy - LATCH_W / 2, cy + LATCH_W / 2, -SCREEN_STACK - 0.8, -SCREEN_STACK - 0.2),
                                box(x0 - 0.01, x0 + 0.01, cy - LATCH_W / 2, cy + LATCH_W / 2, tip, tip + 0.01)])
    return (arm + hook).scale([sx, 1, 1])


def latch_room(sx, cy):
    """Slot around the arm so it can bend outward."""
    x0 = SCREEN[0] / 2 + 0.3
    return box(x0 - 0.01, x0 + LATCH_T + 1.0, cy - LATCH_W / 2 - 0.8, cy + LATCH_W / 2 + 0.8, -40, LATCH_ROOT).scale([sx, 1, 1])


LOGO_S = LOGO_SIZE / 120.0                 # the logo drawing below is about 120 units tall
LOGO_CELL = 15.5 * LOGO_S                  # radius of each little ball of the berry
LOGO_CELLS = [((x - 90) * LOGO_S, -(y - 100) * LOGO_S) for x, y in
              [(62, 70), (90, 70), (118, 70), (48, 96), (76, 96), (104, 96), (132, 96), (62, 122), (90, 122), (118, 122), (76, 146), (104, 146)]]


def raspberry(cx, cy, z0, z1, grow=0.0):
    """The raspberry logo, one solid outline (berry, stem, two leaves), from z0 to z1.
    grow widens it all round: the pocket in the front is the logo grown by LOGO_GAP."""
    s = LOGO_S
    pt = lambda x, y: ((x - 90) * s, -(y - 100) * s)
    dots = [CrossSection.circle(LOGO_CELL, 32).translate(c) for c in LOGO_CELLS]
    shape = CrossSection.batch_hull(dots)  # a smooth berry: the bumps would print as fuzz at this size
    for d in dots:                         # ...with the bumps showing round its edge
        shape += d
    shape += CrossSection.batch_hull([CrossSection.circle(3.5 * s, 16).translate(pt(90, y)) for y in (60, 40)])
    for a, x in ((-30, 66), (30, 114)):
        shape += CrossSection.circle(1.0, 40).scale((26 * s, 9 * s)).rotate(a).translate(pt(x, 44))
    # round off every inside corner (0.4 mm) so no two shapes only just touch: that made a bad edge
    shape = shape.offset(0.4, JoinType.Round).offset(-0.4 + grow, JoinType.Round)
    return shape.extrude(z1 - z0).translate([cx, cy, z0])


def logo_piece():
    """The separate red logo, pressed and glued into its pocket in the front: a flat base that sits
    flush, with a dome on each ball of the berry standing LOGO_DOME out of the face, like a real
    raspberry. The leaves stay flat. Prints flat side down, domes up."""
    p = raspberry(0, 0, 0, LOGO_DEPTH)
    for c in LOGO_CELLS:
        p += Manifold.sphere(LOGO_CELL, 48).scale([1, 1, LOGO_DOME / LOGO_CELL]).translate([*c, LOGO_DEPTH])
    return p ^ box(-50, 50, -50, 50, 0, 50)


def body():
    b = behind + rounded_box(-W / 2 + 3, W / 2 - 3, FACE_Y0, D, 0.0, FOOT + 1.0, 2.0)
    b -= in_face(box(-100, 100, -50, 300, -R, 50)) ^ box(-100, 100, -100, 300, FOOT, 300)
    b -= cavity
    b -= cyl_y(-38, FACE_Y0 - 1, FACE_Y0 + 1.0, 7.5, 2.5)             # little round dimple, like the Mac
    # drive bay in the band; the Pi's shelf covers its back part, the front is open from above
    b -= box(-BAY_W / 2, BAY_W / 2, FOOT_Y0, D - WALL, FLOOR, SHELF_Z)
    b += box(-W / 2 + WALL - 0.5, W / 2 - WALL + 0.5, SHELF_Y0, D - WALL + 0.5, SHELF_Z, SHELF)
    # two pins drop into the drive's bottom screw holes and keep it in place
    for sx in (-1, 1):
        b += cyl_z(sx * DRIVE_PINS[0] / 2, DRIVE_Y0 + DRIVE_PINS[1], FLOOR - 0.1, FLOOR + 1.8, 2.3, 1.7, 24)
    # the drive's cable comes up through the shelf, right of the power socket, to the splitter
    # on the Pi's USB-C port
    b -= box(37.0, W / 2 - WALL, 92.0, D - WALL, SHELF_Z - 1, SHELF + 1)    # longer: the cradle covers its back
    # the Pi's ports, through the back wall (extra room on top to slide them in at a slant)
    for c, w, h in PI_PORTS:
        b -= cbox(PI_X + 28.0 - c, D - WALL / 2, BOARD_Z + 1.5 + (h + 1.7) / 2, w + 1.6, WALL + 2, h + 0.8 + 2.5)
    # back: power socket, air slots; top: the dip, the bin's opening and the grilles; sides: air slots
    pz = SHELF + 9.0
    # the socket sits flush in the wall, on a cradle; the clamp (the blue test's) screws down on it
    b += box(USBC_X - USBC_EARS - 3.8, USBC_X + USBC_EARS + 3.8, D - WALL - 12.0, D - WALL + 0.5, pz - 8.0, pz)
    b -= Manifold.batch_hull([cyl_y(USBC_X + sx * (USBC_HOLE[0] - USBC_HOLE[1]) / 2, D - WALL - 13, D + 1, pz, USBC_HOLE[1]) for sx in (-1, 1)])
    for sx in (-1, 1):                                   # M3 self-threads into 2.6 mm holes
        b -= cyl_z(USBC_X + sx * USBC_EARS, D - WALL - 6.0, pz - 9.0, pz + 1.0, 2.6)
    for f in (0.55, 0.62, 0.69, 0.76, 0.83):
        z = FOOT + (H - CHAMFER - FOOT) * f
        b -= Manifold.batch_hull([cyl_y(x, D - WALL - 1, D + 1, z, 3.0) for x in (-30.5, 30.5)])
    gw = GROOVE_W / 2
    b += box(-gw - WALL, gw + WALL, -1, D, H - GROOVE_D - WALL, H) ^ behind
    b -= box(-gw, gw, -1, D + 1, H - GROOVE_D, H + 1)
    b -= rrect(BIN[0] + 2 * BIN_GAP, BIN[1] + 2 * BIN_GAP, BIN_R + BIN_GAP, H - GROOVE_D - WALL - 1, H, 0, BIN[2])
    y0, y1, step, slot = GRILLE
    for sx in (-1, 1):
        x = sx * (gw + W / 2) / 2
        for i in range(int((y1 - y0) / step) + 1):
            y = y0 + i * step
            b -= rrect(7.0, slot, slot * 0.49, H - WALL - 1, H + 1, x, y)
    for sx in (-1, 1):
        for i in range(4):          # 4 mm bars: the thin ones broke on the first print
            z = 27.0 + i * 6.0
            x0, x1 = (W / 2 - WALL - 1, W / 2 + 1) if sx > 0 else (-W / 2 - 1, -W / 2 + WALL + 1)
            b -= Manifold.batch_hull([cyl_x(x0, x1, y, z, 2.0) for y in (D - 43, D - 9)])
    # side screws for the bezel
    for sx in (-1, 1):
        for v in TAB_V:
            local = np.array([sx * W / 2, v, TAB_Z, 1.0])
            p = FACE_M @ local
            b -= cyl_x(p[0] - 4 if sx > 0 else p[0] - 1, p[0] + 1 if sx > 0 else p[0] + 4, p[1], p[2], 3.4)
    # Pi standoffs (M2.5)
    for bx, by in pi_holes():
        b += cyl_z(bx, by, SHELF - 0.5, SHELF + 5.0, 6.5)
        b -= cyl_z(bx, by, SHELF - 1.5, SHELF + 5.1, 2.2)
    return b


def bin_piece():
    """The removable bin: a tray with a deep pen well at the back right, hanging by its rim in the dip.
    Its underside slopes from the tray floor down to the well, so it prints standing up without supports."""
    w, d, cy = BIN
    ww, wd, wz = WELL
    t, r = BIN_WALL, BIN_R
    top = H - GROOVE_D + 2.0                      # the rim stands 2 mm above the floor of the dip
    wx, wy = (w - ww) / 2, cy + (d - wd) / 2
    lip = GROOVE_W / 2 - BIN_GAP - w / 2
    outside = Manifold.batch_hull([rrect(w, d, r, BIN_FLOOR, top, 0, cy), rrect(ww, wd, r, wz, top, wx, wy)])
    outside += rrect(w + 2 * lip, d + 2 * lip, r + lip, top - 2.0, top, 0, cy)
    inside = rrect(w - 2 * t, d - 2 * t, r - t, BIN_FLOOR + t, top + 1, 0, cy)
    inside += rrect(ww - 2 * t, wd - 2 * t, r - t, wz + t, top + 1, wx, wy)
    return outside - inside


def pi_holes():
    """Pi 4 mounting holes in world x, y. The board lies with its USB ports toward the back
    and its GPIO header along the left side."""
    out = []
    for hx in (3.5, 61.5):
        for hy in (3.5, 52.5):
            out.append((PI_X + 28.0 - hy, PI_Y0 + hx))
    return out


def stand_ins():
    """Rough stand-ins for the real parts, only for the preview."""
    scr = box(-SCREEN[0] / 2, SCREEN[0] / 2, -SCREEN[1] / 2, SCREEN[1] / 2, -SCREEN_STACK, 0)
    hx = (3.7, 36.7) if SCREEN_NAME == "3.5" else (-36.7, -3.7)   # its pin header
    scr += box(*hx, -SCREEN[1] / 2 + 0.5, -SCREEN[1] / 2 + 5.5, -SCREEN_STACK - 8.5, -SCREEN_STACK)
    pi = Manifold()
    def piece(bx0, bx1, by0, by1, z0, z1):   # board coordinates: x along the length, y across
        return box(PI_X + 28 - by1, PI_X + 28 - by0, PI_Y0 + bx0, PI_Y0 + bx1, SHELF + 5 + z0, SHELF + 5 + z1)
    pi = piece(0, 85, 0, 56, 0, 1.5) + piece(7, 58, 50, 55, 1.5, 10) + piece(7.5, 15, -1, 7, 1.5, 4.7)
    for c, w, h in PI_PORTS:
        pi += piece(85 + PORT_OVER - 21, 85 + PORT_OVER, c - w / 2, c + w / 2, 1.5, 1.5 + h)
    # the USB stick lies in the bottom band, plugged into the splitter's USB-A head
    sx = -20.0
    stick = box(sx - STICK[1] / 2, sx + STICK[1] / 2, STICK_Y0, STICK_Y0 + STICK[0] - 12, FLOOR, FLOOR + STICK[2])
    # the splitter: its USB-C plug in the Pi, a cable down through the shelf's hole, two heads in the band
    pz = BOARD_Z + 3.1                                   # centre of the Pi's USB-C port
    usbc_y = PI_Y0 + 11.2
    sp = box(PI_X + 29, PI_X + 49, usbc_y - SPLIT_C[1] / 2, usbc_y + SPLIT_C[1] / 2, pz - SPLIT_C[2] / 2, pz + SPLIT_C[2] / 2)
    ay = STICK_Y0 + STICK[0] - 12
    sp += box(sx - SPLIT_A[1] / 2, sx + SPLIT_A[1] / 2, ay, ay + SPLIT_A[0], FLOOR, FLOOR + SPLIT_A[2])
    sp += box(15.0, 15.0 + SPLIT_C[1], 98.0, 98.0 + SPLIT_C[0], FLOOR, FLOOR + SPLIT_C[2])   # power input, open to the front
    sp += cbox(0, 116, 8, 10, 8, 6)                      # where the cable splits
    sp += cable([(PI_X + 49, usbc_y, pz), (47, 56, 32), (47, 104, 30), (47, 112, 19), (35, 116, 19), (30, 118, 13), (5, 117, 11), (0, 116, 8)])
    sp += cable([(-4, 117, 7), (-12, 123.5, 6), (sx, 123.5, 6)])
    sp += cable([(4, 117, 7), (12, 123.5, 6), (20.5, 123.5, 5)])
    # the back socket's own cable ends in a USB-C plug pushed into the power input head
    sp += box(15.0, 15.0 + SPLIT_C[1], 78.0, 98.0, FLOOR, FLOOR + SPLIT_C[2])
    sp += Manifold.batch_hull([cyl_y(USBC_X + k * (USBC_HOLE[0] - USBC_HOLE[1]) / 2, D - WALL - 12, D - WALL, SHELF + 9.0, USBC_HOLE[1]) for k in (-1, 1)])
    sp += cable([(USBC_X, D - WALL - 12, SHELF + 9.0), (41, 108, 30), (41, 106, 19), (35, 103, 19), (32, 92, 10), (28, 78, 6), (20.5, 76, 5), (20.5, 78, 5)])
    # the screws (Swpeet kit, hex socket heads): 4 × M2.5 × 8 hold the Pi, 4 × M3 × 6 hold the front
    # (the kit's M3 × 12 would hit the wall of the dip from the top tabs)
    top = BOARD_Z + 1.5
    pis = Manifold()
    for bx, by in pi_holes():
        pis += cyl_z(bx, by, top - 8.0, top, 2.5) + cyl_z(bx, by, top, top + 2.5, 4.5)
    sides = {}
    for sx in (-1, 1):
        m = Manifold()
        for v in TAB_V:
            q = FACE_M @ np.array([sx * W / 2, v, TAB_Z, 1.0])
            m += cyl_x(W / 2 - 6.0, W / 2, q[1], q[2], 3.0) + cyl_x(W / 2, W / 2 + 3.0, q[1], q[2], 5.5)
        sides[sx] = m.scale([sx, 1, 1])
    return {"ref-screen": in_screen(scr), "ref-pi": pi, "ref-stick": stick, "ref-splitter": sp,
            "ref-screws-pi": pis, "ref-screws-left": sides[-1], "ref-screws-right": sides[1]}


def cable(points, d=4.0):
    """A round cable through the points, only for the preview."""
    balls = [Manifold.sphere(d / 2, 16).translate(p) for p in points]
    out = Manifold()
    for a, b in zip(balls, balls[1:]):
        out += Manifold.batch_hull([a, b])
    return out


# ---------- export ----------
def write_stl(m, path):
    mesh = m.to_mesh()
    v = np.asarray(mesh.vert_properties)[:, :3]
    t = np.asarray(mesh.tri_verts)
    a, b, c = v[t[:, 0]], v[t[:, 1]], v[t[:, 2]]
    nrm = np.cross(b - a, c - a)
    ln = np.linalg.norm(nrm, axis=1, keepdims=True)
    nrm = np.divide(nrm, ln, out=np.zeros_like(nrm), where=ln > 0)
    data = np.zeros(len(t), dtype=[("n", "<f4", 3), ("a", "<f4", 3), ("b", "<f4", 3), ("c", "<f4", 3), ("x", "<u2")])
    data["n"], data["a"], data["b"], data["c"] = nrm, a, b, c
    with open(path, "wb") as f:
        f.write(b"Mini Mac case for the Mini Pi".ljust(80, b" "))
        f.write(struct.pack("<I", len(t)))
        f.write(data.tobytes())


def on_bed(m):
    """Centre on x, y and rest on z = 0."""
    x0, y0, z0, x1, y1, z1 = np.ravel(m.bounding_box())
    return m.translate([-(x0 + x1) / 2, -(y0 + y1) / 2, -z0])


def face_down(m):
    """Turn the bezel so its face lies on the bed."""
    rf = FACE_M[:, :3]
    inv = np.hstack([rf.T, (-rf.T @ FACE_M[:, 3]).reshape(3, 1)])
    flip = np.array([[1, 0, 0, 0], [0, -1, 0, 0], [0, 0, -1, 0]], dtype=float)
    return m.transform(compose(flip, inv))


def front_only():
    """Another screen: only its front piece, next to the usual files."""
    m = bezel()
    assert m.status().name == "NoError", m.status()
    name = f"2-front-{SCREEN_NAME}in.stl"
    write_stl(m, OUT / "assembled" / f"bezel-{SCREEN_NAME}in.stl")
    write_stl(on_bed(face_down(m)), OUT / name)
    print(f"front for the {SCREEN_NAME}\" screen  {m.volume() / 1000:.1f} cm³  -> {OUT / name}")


def main():
    OUT.mkdir(exist_ok=True)
    (OUT / "assembled").mkdir(exist_ok=True)
    if SCREEN_NAME != "3.5":
        return front_only()
    parts = {"bezel": bezel(), "body": body(), "bin": bin_piece()}
    for name, m in parts.items():
        assert m.status().name == "NoError", (name, m.status())
        write_stl(m, OUT / "assembled" / f"{name}.stl")
        vol = m.volume() / 1000
        bb = m.bounding_box()
        print(f"{name:7s} {vol:7.1f} cm³  bbox {np.round(bb, 1)}  genus {m.genus()}")
    for name, m in stand_ins().items():
        write_stl(m, OUT / "assembled" / f"{name}.stl")
    write_stl(in_face(logo_piece().translate([*LOGO_AT, -LOGO_DEPTH])), OUT / "assembled" / "logo.stl")
    print_ready = {
        "1-body.stl": on_bed(parts["body"].rotate([-90, 0, 0])),   # lying on its back
        "2-front.stl": on_bed(face_down(parts["bezel"])),          # face down
        "3-bin.stl": on_bed(parts["bin"]),                         # standing, as it sits in the case
        "4-logo-red.stl": on_bed(logo_piece()),                    # flat side on the bed, domes up
    }
    for name, m in print_ready.items():
        write_stl(m, OUT / name)
    with zipfile.ZipFile(OUT / "mini-mac-print-files.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for name in print_ready:
            z.write(OUT / name, name)
        for extra in ("2-front-3.2in.stl", "README.txt"):
            if (OUT / extra).exists():
                z.write(OUT / extra, extra)
    print("written to", OUT)


if __name__ == "__main__":
    main()

"""Tiny Mac case for miniesp32 (the ESP32 clock): builds the printable STL files and the 3D preview page.

Run from the minipi folder:
    uv run --with manifold3d --with numpy projects/tiny-mac/cad/minimac.py

Millimetres. World: x = right, y = back (0 = the front face), z = up.
Every size worth checking against the real parts is in the PARTS block below.
Made from the same recipe as the Mini Pi's Mini Mac (minipi/projects/mini-mac/cad/minimac.py).
"""
import base64
import math
import pathlib
import struct
import zipfile

import numpy as np
from manifold3d import Manifold

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE.parent / "print"
SEG = 32  # segments for round things

# ---------- the case: 1984 Macintosh proportions (height / width = 1.40) ----------
W, H, D = 60.0, 84.0, 74.0   # v2: 4 mm deeper (v1 was 70) so the ESP32 clears the more tilted front
FOOT = 6.0           # the narrow band at the bottom (it's set back a little, like the Mac's)
FACE_Y0 = 1.5        # how far the band is set back from the face
TILT = 10.0          # the face leans back 10° (v2: easier to read from above; v1 was 4°)
EXTRA = 4.0          # the screen leans 4° more inside its sloped frame
R = 12.0             # thickness of the front piece
WALL = 2.0
ROUND = 2.0          # outer edge rounding
CHAMFER = 12.0       # sloped corner at the top back (45°: prints without supports)

# ---------- PARTS: check these against the real parts ----------
# Waveshare 1.69" LCD module (official): board 39.0 x 31.5, picture 32.63 x 27.97.
# Used sideways, its cable connector on the left seen from the front.
SCREEN = (39.0, 31.5)          # board width, height
SCREEN_STACK = 4.2             # glass front to the back of the blue board (MEASURE: not the connector)
WINDOW = (33.4, 28.8)          # the hole in front of the picture: picture + 0.4 mm all round
WINDOW_SHIFT = (1.0, 0.0)      # picture sits ~1 mm away from the connector side (guess from the photos)
SCREEN_DEPTH = 6.5             # the glass sits this far behind the face, inside the sloped frame
                               # (deep enough that the frame's slope prints face down with no warning)
BEZEL = (46.0, 40.0)           # v2: the sloped frame starts from this big opening on the face: it reads as a
                               # bigger screen, like the 1984 Mac's (v1 was 37.4 x 32.4)
YC = 46.0                      # screen centre, measured up the face from the band
# Elegoo ESP32 DevKit V1, USB-C: board 51.8 x 28.2 (official), holes measured from Ken's photos.
BOARD = (51.8, 28.2, 1.6)      # length, width, thickness
HOLES = (47.0, 24.0)           # mounting hole spacing, along x across (MEASURE: centre to centre)
PEG_D = 2.2                    # pegs into the 3 mm holes: thin, so ±0.4 mm of error still fits
USBC_OVER = 1.8                # the USB-C socket sticks out past the board edge
USBC_UP = 1.6                  # socket centre above the board's top face
PLUG_HOLE = (12.8, 7.6)        # hole in the back for the cable's plug (overmould), w x h
POST_H = 21.0                  # posts under the board: room for the wire plugs on its pins underneath
SLED_T = 2.4                   # base plate thickness

# ---------- derived layout ----------
T, E = math.radians(TILT), math.radians(EXTRA)
TOP_FRONT_Y = (H - FOOT) * math.tan(T)
BAND_IN = 3.0                  # the band is this much narrower than the case on each side
FLOOR = WALL                   # inside floor of the band
SLED_Z0 = FLOOR + 2.0          # the base plate rests on two rails
SLED_Z1 = SLED_Z0 + SLED_T
BOARD_Z0 = SLED_Z1 + POST_H    # underside of the ESP32 board
BOARD_Z1 = BOARD_Z0 + BOARD[2]
BOARD_Y1 = D - WALL - USBC_OVER          # back edge of the board: the socket sits flush with the wall
BOARD_Y0 = BOARD_Y1 - BOARD[0]
BOARD_YC = (BOARD_Y0 + BOARD_Y1) / 2
USB_Z = BOARD_Z1 + USBC_UP
SLED_X = W / 2 - BAND_IN - WALL - 0.3    # half width of the base plate
SLED_Y0, SLED_Y1 = 12.8, D - WALL - 0.3   # starts behind the front piece
SLED_SCREWS = [(sx * 20.0, SLED_Y0 + 4.5) for sx in (-1, 1)]   # into the two rails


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
        nx, ny = -(y1 - y0) / L, (x1 - x0) / L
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
    s = Manifold.sphere(r, 16)
    return Manifold.batch_hull([s.translate([sx * xh, y, z]) for sx in (-1, 1) for (y, z) in pts])


def rounded_box(x0, x1, y0, y1, z0, z1, r):
    s = Manifold.sphere(r, 16)
    return Manifold.batch_hull([s.translate([x, y, z]) for x in (x0 + r, x1 - r) for y in (y0 + r, y1 - r) for z in (z0 + r, z1 - r)])


def compose(a, b):
    A = np.vstack([a, [0, 0, 0, 1]])
    B = np.vstack([b, [0, 0, 0, 1]])
    return (A @ B)[:3]


# Face frame: x right, y up the face, z out of the face (toward you). The face surface is z = 0.
FACE_M = np.array([[1, 0, 0, 0], [0, math.sin(T), -math.cos(T), 0], [0, math.cos(T), math.sin(T), FOOT]], dtype=float)
# Screen frame: centred on the glass, tilted back a little more (EXTRA).
SCREEN_IN_FACE = np.array([[1, 0, 0, 0],
                           [0, math.cos(E), math.sin(E), YC],
                           [0, -math.sin(E), math.cos(E), -SCREEN_DEPTH]], dtype=float)
SCREEN_M = compose(FACE_M, SCREEN_IN_FACE)
in_face = lambda m: m.transform(FACE_M)
in_screen = lambda m: m.transform(SCREEN_M)


# ---------- the shell ----------
PROFILE = [(0.0, FOOT), (D, FOOT), (D, H - CHAMFER), (D - CHAMFER, H), (TOP_FRONT_Y, H)]  # (y, z), CCW
outer = rounded_prism(PROFILE, W / 2, 0.0, ROUND)
cavity = rounded_prism(PROFILE, W / 2, WALL, 0.8)

# The front piece is everything closer than R to the face.
n = np.array([0.0, math.cos(T), -math.sin(T)])
split_off = float(np.dot(n, [0.0, 0.0, FOOT]) + R)
behind, front = outer.split_by_plane(n.tolist(), split_off)

# How the front piece holds on: 2 screws from underneath (hidden), and 2 snap hooks at the top that
# click into two short slots in the top (they look like part of the air grille).
ZT = H - WALL                                           # underside of the top wall
Y_SPLIT_TOP = (split_off + (ZT - 2.0) * math.sin(T)) / math.cos(T)   # back of the front piece, near the top
SNAP_X, SNAP_W, SNAP_L, SNAP_T = 12.0, 6.0, 14.0, 1.2  # hook arms: position, width, length, thickness
SNAP_GAP, SNAP_BITE = 1.6, 0.9                          # arm top below the wall, how far the hook pokes into its slot
SNAP_Y1 = Y_SPLIT_TOP + SNAP_L                          # back end of the hook
BOT_SCREWS = [(sx * 18.0, 6.5) for sx in (-1, 1)]       # M3 x 12 from underneath into the front piece
BLOCK_Z1 = FOOT - 0.3                                   # top of the solid block they pass through


# ---------- 1. front piece ----------
LATCH_W, LATCH_T, LATCH_HOOK, LATCH_ROOT = 8.0, 1.2, 0.7, 0.0   # root at the glass: the slots stay out of sight


def latch(sy, cx):
    """A springy arm along the pocket wall (top or bottom); its hook snaps over the back of the screen."""
    y0 = SCREEN[1] / 2 + 0.3
    tip = -SCREEN_STACK - 2.0
    arm = box(cx - LATCH_W / 2, cx + LATCH_W / 2, y0, y0 + LATCH_T, tip, LATCH_ROOT + 0.5)
    hook = Manifold.batch_hull([box(cx - LATCH_W / 2, cx + LATCH_W / 2, y0 - LATCH_HOOK, y0 + 0.01, -SCREEN_STACK - 0.7, -SCREEN_STACK - 0.2),
                                box(cx - LATCH_W / 2, cx + LATCH_W / 2, y0 - 0.01, y0 + 0.01, tip, tip + 0.01)])
    return (arm + hook).scale([1, sy, 1])


def latch_room(sy, cx):
    """Slot around the arm so it can bend outward."""
    y0 = SCREEN[1] / 2 + 0.3
    return box(cx - LATCH_W / 2 - 0.7, cx + LATCH_W / 2 + 0.7, y0 - 0.01, y0 + LATCH_T + 0.8, -40, LATCH_ROOT).scale([1, sy, 1])


LATCHES = [(sy, cx) for sy in (-1, 1) for cx in (-11.0, 11.0)]   # two on the top edge, two on the bottom


def snap(sx):
    """Springy arm under the top wall; its hook clicks up into a slot in the top."""
    z1 = ZT - SNAP_GAP
    z0 = z1 - SNAP_T
    x0, x1 = sx * SNAP_X - SNAP_W / 2, sx * SNAP_X + SNAP_W / 2
    arm = box(x0, x1, Y_SPLIT_TOP - 3.0, SNAP_Y1, z0, z1)
    top = ZT + SNAP_BITE
    # hook: its front face leans at 45° (face down in the printer it must not start in mid-air),
    # a long ramp toward the back so it slides in
    ya = SNAP_Y1 - 6.5
    pts = [(ya, z1 - 0.01), (ya + (top - z1), top), (ya + (top - z1) + 0.5, top), (SNAP_Y1, z1 - 0.01)]
    hook = Manifold.batch_hull([box(x0, x1, y, y + 0.01, z, z + 0.01) for y, z in pts])
    return arm + hook


def bezel():
    b = front
    for sx in (-1, 1):
        b += snap(sx)
    sw, sh = SCREEN[0] + 0.5, SCREEN[1] + 0.5
    ring = rrect(sw + 3.6, sh + 3.6, 1.5, -(SCREEN_STACK - 0.3), 2.0) - box(-sw / 2, sw / 2, -sh / 2, sh / 2, -50, 50)
    b += in_screen(ring)
    # the sloped frame around the screen, like the Mac's
    hole = rrect(BEZEL[0], BEZEL[1], 3.0, -0.4, 4.0)
    win = in_screen(box(-WINDOW[0] / 2, WINDOW[0] / 2, -WINDOW[1] / 2, WINDOW[1] / 2, -0.6, 0.0).translate([*WINDOW_SHIFT, 0]))
    b -= Manifold.batch_hull([in_face(hole.translate([0, YC, 0])), win])
    # pocket for the screen board, and the springy hooks that hold it from behind
    b -= in_screen(box(-sw / 2, sw / 2, -sh / 2, sh / 2, -40, 0))
    for sy, cx in LATCHES:
        b -= in_screen(latch_room(sy, cx))
        b += in_screen(latch(sy, cx))
    for x, y in BOT_SCREWS:                 # M3 screws cut their own thread in 2.6 mm holes
        b -= cyl_z(x, y, FOOT - 0.5, FOOT + 10.0, 2.6)
    # the floppy slot (v2: a real slot, cut all the way through) and its little dimple
    b -= in_face(rrect(16.0, 1.8, 0.6, -R - 5.0, 1.0, 11.0, 13.0))
    b -= in_face(cyl_z(22.5, 9.5, -0.6, 1.0, 1.6))
    return b


# ---------- 2. body ----------
def body():
    b = behind + rounded_box(-W / 2 + BAND_IN, W / 2 - BAND_IN, FACE_Y0, D, 0.0, FOOT + 1.0, 1.5)
    b -= in_face(box(-100, 100, -50, 300, -R, 50)) ^ box(-100, 100, -100, 300, FOOT, 300)
    b -= cavity
    # hollow band: the base plate lies in it
    b -= box(-W / 2 + BAND_IN + WALL, W / 2 - BAND_IN - WALL, FACE_Y0 + WALL, D - WALL, FLOOR, FOOT + WALL + 0.5)
    # two rails the base plate rests on; its 2 front screws go into them. Full length, so they print
    # as straight ribs when the body lies on its back (round bosses would hang in mid-air)
    for sx in (-1, 1):
        b += box(sx * 20.0 - 3.5, sx * 20.0 + 3.5, SLED_Y0 + 0.5, D - WALL + 0.1, FLOOR - 0.1, SLED_Z0)
    for x, y in SLED_SCREWS:
        b -= cyl_z(x, y, 0.6, SLED_Z0 + 0.1, 2.6)
    # a solid block at the front of the band: the front piece's 2 bottom screws go up through it
    # its back face slopes at 45°: lying on its back in the printer, a flat one would hang in mid-air
    bz = BLOCK_Z1 - FLOOR
    b += Manifold.batch_hull([box(-23.0, 23.0, FACE_Y0 + WALL - 0.1, 9.5, FLOOR - 0.1, BLOCK_Z1),
                              box(-23.0, 23.0, FACE_Y0 + WALL - 0.1, 9.5 + bz, FLOOR - 0.1, FLOOR)])
    for x, y in BOT_SCREWS:
        b -= cyl_z(x, y, -0.1, 3.4, 6.2)                  # the screw head sits inside the bottom
        b -= cyl_z(x, y, 3.3, BLOCK_Z1 + 0.1, 3.4)
    # two slots in the top for the snap hooks
    for sx in (-1, 1):
        b -= box(sx * SNAP_X - SNAP_W / 2 - 0.4, sx * SNAP_X + SNAP_W / 2 + 0.4, SNAP_Y1 - 5.2, SNAP_Y1 - 1.6, ZT - 1, H + 1)
    # a lip on the back wall: the base plate's back edge slides under it
    b += box(-8.0, 8.0, D - WALL - 4.0, D - WALL + 0.5, SLED_Z1 + 0.3, SLED_Z1 + 1.8)
    # the hole for the USB-C cable's plug, lined up with the board's socket
    b -= Manifold.batch_hull([cyl_y(sx * (PLUG_HOLE[0] - PLUG_HOLE[1]) / 2, D - WALL - 1, D + 1, USB_Z, PLUG_HOLE[1]) for sx in (-1, 1)])
    # air slots: back wall, and two grilles on top (the ESP32 gets warm)
    for f in (0.50, 0.60, 0.70, 0.80):
        z = FOOT + (H - CHAMFER - FOOT) * f
        b -= Manifold.batch_hull([cyl_y(x, D - WALL - 1, D + 1, z, 2.0) for x in (-18.0, 18.0)])
    for sx in (-1, 1):
        for i in range(4):
            y = SNAP_Y1 + 5.0 + i * 5.0
            b -= rrect(14.0, 1.8, 0.89, H - WALL - 1, H + 1, sx * 15.0, y)
    return b


# ---------- 3. base plate (sled) with the ESP32's posts ----------
def board_holes():
    return [(sx * HOLES[1] / 2, BOARD_YC + sy * HOLES[0] / 2) for sx in (-1, 1) for sy in (-1, 1)]


def sled():
    s = box(-SLED_X, SLED_X, SLED_Y0, SLED_Y1, SLED_Z0, SLED_Z1)
    s -= box(-8.0, 8.0, SLED_Y0 + 8.0, SLED_Y1 - 8.0, SLED_Z0 - 1, SLED_Z1 + 1)   # saves plastic, room for wires
    for x, y in board_holes():
        s += cyl_z(x, y, SLED_Z1 - 0.1, BOARD_Z0, 5.0)
        s += cyl_z(x, y, BOARD_Z0 - 0.1, BOARD_Z1 + 0.6, PEG_D, PEG_D - 0.4, 24)
    for x, y in SLED_SCREWS:                 # M3 x 6 down into the body's bosses
        s -= cyl_z(x, y, SLED_Z0 - 1, SLED_Z1 + 1, 3.4)
    return s


# ---------- stand-ins for the real parts, only for the preview ----------
def stand_ins():
    scr = box(-SCREEN[0] / 2, SCREEN[0] / 2, -SCREEN[1] / 2, SCREEN[1] / 2, -SCREEN_STACK, 0)
    scr += box(-SCREEN[0] / 2 + 1.5, -SCREEN[0] / 2 + 6.5, -7.0, 7.0, -SCREEN_STACK - 4.5, -SCREEN_STACK)   # its connector
    glass = box(-WINDOW[0] / 2 + 0.4, WINDOW[0] / 2 - 0.4, -WINDOW[1] / 2 + 0.4, WINDOW[1] / 2 - 0.4, -0.05, 0.05).translate([*WINDOW_SHIFT, 0])
    bx0, bx1 = -BOARD[1] / 2, BOARD[1] / 2
    esp = box(bx0, bx1, BOARD_Y0, BOARD_Y1, BOARD_Z0, BOARD_Z1)
    for x, y in board_holes():
        esp -= cyl_z(x, y, BOARD_Z0 - 1, BOARD_Z1 + 1, 3.0)
    esp += box(-9.0, 9.0, BOARD_Y0 + 0.5, BOARD_Y0 + 18.5, BOARD_Z1, BOARD_Z1 + 3.2)      # the ESP32 module, front end
    esp += box(-4.5, 4.5, BOARD_Y1 - 7.3 + USBC_OVER, BOARD_Y1 + USBC_OVER, BOARD_Z1, BOARD_Z1 + 3.2)   # USB-C
    pins = Manifold()
    for sx in (-1, 1):                       # the two pin headers underneath, with the wire plugs on 8 pins
        x = sx * 12.7
        pins += box(x - 1.27, x + 1.27, BOARD_YC - 19.05, BOARD_YC + 19.05, BOARD_Z0 - 2.5, BOARD_Z0)
    plugs = Manifold()
    for i in (0, 1, 4, 7, 8, 10, 13, 14):     # Ken's 8 wires (3V3, GND, D4, D5, D18, D21, D22, D23), all on one side
        y = BOARD_Y1 - 6.9 - i * 2.54
        plugs += box(12.7 - 1.25, 12.7 + 1.25, y - 1.25, y + 1.25, BOARD_Z0 - 2.5 - 14.0, BOARD_Z0 - 2.5)
    cable = Manifold.batch_hull([cyl_y(0, D + 0.2, D + 30.0, USB_Z, 6.5)]) + cbox(0, D - WALL / 2 + 0.5, USB_Z, 8.4, WALL + 1, 2.6)
    screws = Manifold()
    for x, y in BOT_SCREWS:                  # M3 x 12, head up inside the bottom
        screws += cyl_z(x, y, 0.2, 3.2, 5.5) + cyl_z(x, y, 3.2, 15.2, 3.0)
    for x, y in SLED_SCREWS:
        screws += cyl_z(x, y, SLED_Z1 - 6.0, SLED_Z1, 3.0) + cyl_z(x, y, SLED_Z1, SLED_Z1 + 3.0, 5.5)
    return {"ref-screen": in_screen(scr), "ref-glass": in_screen(glass), "ref-esp32": esp, "ref-pins": pins,
            "ref-plugs": plugs, "ref-cable": cable, "ref-screws": screws}


def screen_test():
    """Test piece: only the screen corner of the front piece (window, pocket, 4 hooks). ~20 min."""
    b = bezel()
    c = SCREEN_M @ np.array([0, 0, -SCREEN_STACK / 2, 1.0])
    m = rrect(BEZEL[0] + 6, BEZEL[1] + 6, 2.0, -(SCREEN_DEPTH + SCREEN_STACK + 2.6), 20)   # only as deep as the hooks
    clip = m.transform(compose(FACE_M, np.array([[1, 0, 0, 0], [0, 1, 0, YC], [0, 0, 1, 0]], dtype=float)))
    return b ^ clip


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
        f.write(b"miniesp32 tiny Mac case".ljust(80, b" "))
        f.write(struct.pack("<I", len(t)))
        f.write(data.tobytes())


def on_bed(m):
    x0, y0, z0, x1, y1, z1 = np.ravel(m.bounding_box())
    return m.translate([-(x0 + x1) / 2, -(y0 + y1) / 2, -z0])


def face_down(m):
    rf = FACE_M[:, :3]
    inv = np.hstack([rf.T, (-rf.T @ FACE_M[:, 3]).reshape(3, 1)])
    flip = np.array([[1, 0, 0, 0], [0, -1, 0, 0], [0, 0, -1, 0]], dtype=float)
    return m.transform(compose(flip, inv))


def main():
    asm = OUT / "assembled"
    OUT.mkdir(exist_ok=True)
    asm.mkdir(exist_ok=True)
    parts = {"body": body(), "bezel": bezel(), "sled": sled()}
    for name, m in parts.items():
        assert m.status().name == "NoError", (name, m.status())
        write_stl(m, asm / f"{name}.stl")
        print(f"{name:6s} {m.volume() / 1000:6.1f} cm³  bbox {np.round(np.ravel(m.bounding_box()), 1)}  genus {m.genus()}")
    refs = stand_ins()
    for name, m in refs.items():
        write_stl(m, asm / f"{name}.stl")
    # clearances worth knowing
    print(f"board underside z {BOARD_Z0:.1f}, top {BOARD_Z1:.1f}, USB-C centre z {USB_Z:.1f}, board y {BOARD_Y0:.1f}..{BOARD_Y1:.1f}")
    clash = {k: (parts["body"] ^ refs[k]).volume() + (parts["bezel"] ^ refs[k]).volume() + (parts["sled"] ^ refs[k]).volume()
             for k in ("ref-screen", "ref-esp32", "ref-plugs", "ref-pins")}
    clash["sled-body"] = (parts["sled"] ^ parts["body"]).volume()
    clash["sled-front"] = (parts["sled"] ^ parts["bezel"]).volume()
    clash["front-body"] = (parts["bezel"] ^ parts["body"]).volume()
    print("overlaps (mm³, should be ~0):", {k: round(v, 2) for k, v in clash.items()})
    print_ready = {
        "1-body.stl": on_bed(parts["body"].rotate([-90, 0, 0])),   # lying on its back
        "2-front.stl": on_bed(face_down(parts["bezel"])),          # face down
        "3-base-plate.stl": on_bed(parts["sled"]),                 # flat, posts up
        "0-test-screen.stl": on_bed(face_down(screen_test())),     # print this first
    }
    for name, m in print_ready.items():
        write_stl(m, OUT / name)
        x0, y0, z0, x1, y1, z1 = np.ravel(m.bounding_box())
        print(f"  {name:18s} {x1 - x0:5.1f} x {y1 - y0:5.1f} x {z1 - z0:5.1f} mm")
    with zipfile.ZipFile(OUT / "tiny-mac-print-files.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for name in print_ready:
            z.write(OUT / name, name)
        if (OUT / "README.txt").exists():
            z.write(OUT / "README.txt", "README.txt")
    # the preview page reads every assembled part from one small JS file
    with open(OUT / "parts.js", "w") as f:
        f.write("window.TM_PARTS = {\n")
        for p in sorted(asm.glob("*.stl")):
            f.write(f'  "{p.stem}": "{base64.b64encode(p.read_bytes()).decode()}",\n')
        f.write("};\n")
        # where the screen's glass is (3 x 4 matrix, screen frame -> world), for the picture in the preview
        f.write(f"window.TM_SCREEN = {{ m: {np.round(SCREEN_M, 5).tolist()}, w: {WINDOW[0] - 0.8}, h: {WINDOW[1] - 0.8}, "
                f"shift: {list(WINDOW_SHIFT)}, tilt: {TILT}, D: {D}, W: {W}, H: {H} }};\n")
    # the preview page: the viewer template with the parts inside it
    tpl = (HERE.parent / "viewer-template.html").read_text()
    (HERE.parent / "tiny-mac.html").write_text(tpl.replace("/*PARTS_JS*/", (OUT / "parts.js").read_text()))
    print("written to", OUT, "and tiny-mac.html")


if __name__ == "__main__":
    main()

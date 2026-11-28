"""Test piece for the splitter's USB-C power socket: a square of back wall with the socket's
hole, the cradle behind it and a separate clamp held by 2 × M3 × 12 from the Swpeet kit.
The socket goes through the wall, its face flush with the outside, so a power plug goes all
the way in; the clamp squeezes it in the cradle. Hole size from the gauge: hole 3 fitted.

    uv run --with manifold3d --with numpy projects/mini-mac/cad/usb_holder_test.py

Printed as the case is: the wall flat on the bed (outside face down), the cradle growing up
from it, so z here is the socket's axis, going into the case.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import minimac as m  # noqa: E402

SOCKET = (12.4, 6.8)        # the gauge's hole 3: the splitter's ⚡ socket slides through snugly
PLATE = (40.0, 30.0)        # the square of back wall
LEN = 12.0                  # cradle and clamp, along the socket
EARS = 10.2                 # screw centres, either side of the socket (x)
BELOW, ABOVE = 8.0, 5.4     # cradle depth under the socket's centre line, clamp height over it
SQUEEZE = 0.3               # the clamp's channel is this much shallower than the socket
GAP = 0.6                   # clamp sits this high over the cradle, room to tighten


def stadium(w, h, cx, cy, z0, z1):
    """The socket's face: straight sides, fully round ends; along z."""
    r = h / 2
    return m.Manifold.batch_hull([m.cyl_z(cx + s * (w / 2 - r), cy, z0, z1, h) for s in (-1, 1)])


def wall_and_cradle():
    w, h = SOCKET
    z1 = m.WALL + LEN
    p = m.box(-PLATE[0] / 2, PLATE[0] / 2, -PLATE[1] / 2, PLATE[1] / 2, 0, m.WALL)
    p += m.box(-EARS - 3.8, EARS + 3.8, -BELOW, 0, m.WALL, z1)
    p -= stadium(w, h, 0, 0, -1, z1 + 1)
    for s in (-1, 1):                                   # M3 self-threads into 2.6 mm holes
        p -= m.cyl_y(s * EARS, -BELOW - 1, 1, m.WALL + LEN / 2, 2.6)
    return p


def clamp():
    """Lies on the cradle, channel down; drawn in place, then turned flat to print."""
    w, h = SOCKET
    c = m.box(-EARS - 3.8, EARS + 3.8, GAP, ABOVE, m.WALL, m.WALL + LEN)
    c -= stadium(w, h, 0, -SQUEEZE, m.WALL - 1, m.WALL + LEN + 1)
    for s in (-1, 1):
        c -= m.cyl_y(s * EARS, GAP - 1, ABOVE + 1, m.WALL + LEN / 2, 3.4)
    return c


if __name__ == "__main__":
    base = m.on_bed(wall_and_cradle())
    top = m.on_bed(clamp().rotate([-90, 0, 0])).translate([0, -PLATE[1] / 2 - 12, 0])
    out = m.OUT / "test-usb-holder.stl"
    m.write_stl(base + top, out)
    print(out)

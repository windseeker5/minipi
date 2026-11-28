"""A small plate with 5 holes the shape of the splitter's USB-C power socket, in 0.4 mm steps,
to find which size it slides through snugly before drawing its holder in the back wall.
Hole 1 (one dot) is the smallest.

    uv run --with manifold3d --with numpy projects/mini-mac/cad/usb_gauge.py
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import minimac as m  # noqa: E402

SIZES = [(11.6 + 0.4 * i, 6.0 + 0.4 * i) for i in range(5)]   # width, height of each hole
STEP, T = 17.0, 3.0                                           # hole spacing, plate thickness


def stadium(w, h, x, z0, z1):
    """A hole shaped like the socket's face: straight sides, fully round ends."""
    r = h / 2
    return m.Manifold.batch_hull([m.cyl_z(x + s * (w / 2 - r), 0, z0, z1, h) for s in (-1, 1)])


def gauge():
    n = len(SIZES)
    p = m.rrect(STEP * n, 24.0, 3.0, 0.0, T, 0.0, 0.0)
    for i, (w, h) in enumerate(SIZES):
        x = (i - (n - 1) / 2) * STEP
        p -= stadium(w, h, x, -1, T + 1)
        for k in range(i + 1):                                # 1 to 5 dots above the hole
            p -= m.cyl_z(x + (k - i / 2) * 2.4, 8.5, T - 0.6, T + 1, 1.4)
    return p


if __name__ == "__main__":
    out = m.OUT / "test-usb-gauge.stl"
    m.write_stl(m.on_bed(gauge()), out)
    for i, (w, h) in enumerate(SIZES):
        print(f"hole {i + 1}: {w:.1f} x {h:.1f} mm")
    print(out)

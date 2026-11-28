"""Pi fit test: a slice of the Mini Mac body, cut from the real model.

It keeps the shelf the Pi stands on, its 4 posts, the side walls around it and the back wall
with the port holes and the USB-C socket hole. Print it, screw the Pi on, check the ports.

Run from the repo root:
    uv run --with manifold3d --with numpy projects/mini-mac/cad/test_pi.py
"""
import minimac as mm

Z0 = mm.SHELF_Z               # underside of the shelf: lies flat on the bed
Z1 = mm.BOARD_Z + 23.0        # just above the tallest port hole, below the pen well
Y0 = mm.SHELF_Y0 - 2.0        # a little in front of the shelf


def main():
    piece = mm.body() ^ mm.box(-100, 100, Y0, mm.D + 1, Z0, Z1)
    assert piece.status().name == "NoError", piece.status()
    piece = mm.on_bed(piece)
    out = mm.OUT / "test-pi-fit.stl"
    mm.write_stl(piece, out)
    x0, y0, z0, x1, y1, z1 = piece.bounding_box()
    print(f"test-pi-fit  {piece.volume() / 1000:.1f} cm³  {x1 - x0:.0f} × {y1 - y0:.0f} × {z1 - z0:.0f} mm  -> {out}")


if __name__ == "__main__":
    main()

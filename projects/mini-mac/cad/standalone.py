"""Builds projects/mini-mac/mini-mac.html: the print-kit page as ONE file to send to a friend.

The 3D parts and the print files (ZIP) are packed inside the page, so it works when opened
straight from a download folder. Only three.js and the fonts come from the internet.

Run after minimac.py:
    uv run --with manifold3d --with numpy projects/mini-mac/cad/standalone.py
"""
import base64
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import minimac as m  # noqa: E402

PROJECT = pathlib.Path(__file__).resolve().parent.parent
PRINT = PROJECT / "print"


def b64(path):
    return base64.b64encode(path.read_bytes()).decode()


def pocket_things(path):
    """Pens in the bin's well, USB sticks and an earbud case on its tray, to show its size."""
    fl = m.BIN_FLOOR + m.BIN_WALL
    w, d, cy = m.BIN
    ww, wd, wz = m.WELL
    wx, wy, wf = (w - ww) / 2, cy + (d - wd) / 2, wz + m.BIN_WALL
    t = m.Manifold()
    for dx, dy in ((-8, -8), (5, -9), (-6, 4), (7, 6), (-1, 12)):
        t += m.cyl_z(wx + dx, wy + dy, wf, wf + 140, 8.5)
    t += m.cbox(-27, 55, fl + 3, 14, 40, 6) + m.cbox(-10, 52, fl + 3.5, 12, 36, 7) + m.cbox(16, 50, fl + 4, 20, 26, 8)
    t += m.cyl_z(-16, 90, fl, fl + 25, 24)
    m.write_stl(t, path)


def main():
    asm = PRINT / "assembled"
    pocket_things(asm / "things.stl")
    parts = {n: b64(asm / f"{n}.stl") for n in ("body", "bezel", "bin", "ref-screen", "ref-pi", "ref-stick", "ref-splitter", "logo", "ref-screws-pi", "ref-screws-left", "ref-screws-right", "things")}
    files = {"mini-mac-print-files.zip": b64(PRINT / "mini-mac-print-files.zip")}

    s = (PROJECT / "kit.html").read_text()

    def rep(old, new):
        nonlocal s
        assert s.count(old) == 1, old[:60]
        s = s.replace(old, new)

    head_end = s.index("<style>")
    s = ('<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
         '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
         + s[:head_end].replace('<meta name="claude:viewport-fit-sides" content="cover">\n', "")
         + s[head_end:])
    rep("<style>", "<style>\n  *, *::before, *::after { box-sizing: border-box; }\n  body { margin: 0; }\n"
                   "  a.dl:hover { filter: brightness(1.08); }")
    rep("</style>\n", "</style>\n</head>\n<body>\n")
    rep('<p class="dl" role="note">Print files: ask Ken <small>a ZIP with the STL files + notes</small></p>',
        '<a class="dl" href="#" data-file="mini-mac-print-files.zip">Download the print files <small>ZIP · 5 STL files + notes</small></a>')
    rep('<span class="knob" aria-hidden="true"></span>See inside</label>',
        '<span class="knob" aria-hidden="true"></span>See inside</label>\n'
        '        <label class="toggle" for="things"><input type="checkbox" id="things" checked><span class="knob" aria-hidden="true"></span>Pens &amp; things</label>')
    rep('<span><i style="--c:#8a8f96"></i>Splitter &amp; cables</span>',
        '<span><i style="--c:#8a8f96"></i>Splitter &amp; cables</span>\n        <span><i style="--c:#c4561f"></i>Pens &amp; things, for scale</span>')
    rep("['ref-pi', mat(0x2f8a4c), false],", "['ref-pi', mat(0x2f8a4c), false], ['things', mat(0xc4561f), false],")
    rep("const geo = await loader.loadAsync(`parts/${name}.txt`);",
        "const geo = loader.parse(Uint8Array.from(atob(window.MM_PARTS[name]), c => c.charCodeAt(0)).buffer);")
    rep("  document.getElementById('xray').addEventListener('change', e => applyLook(e.target.checked));",
        "  document.getElementById('xray').addEventListener('change', e => applyLook(e.target.checked));\n"
        "  document.getElementById('things').addEventListener('change', e => { if (meshes.things) meshes.things.visible = e.target.checked; });")
    rep('src="ref-mac.jpg"', f'src="data:image/jpeg;base64,{b64(PROJECT / "ref-mac.jpg")}"')
    rep("This browser cannot show 3D models. Ken has the print files.", "This browser cannot show 3D models. The download button above still works.")
    rep("The 3D parts could not load here. Ken has the print files.", "The 3D view needs an internet connection. The download button above still works.")

    data = ("<script>\nwindow.MM_PARTS = " + json.dumps(parts) + ";\nwindow.MM_FILES = " + json.dumps(files) + ";\n"
            "document.querySelectorAll('[data-file]').forEach(a => {\n"
            "  const bytes = Uint8Array.from(atob(window.MM_FILES[a.dataset.file]), c => c.charCodeAt(0));\n"
            "  a.href = URL.createObjectURL(new Blob([bytes], { type: 'application/zip' }));\n"
            "  a.download = a.dataset.file;\n"
            "});\n</script>\n")
    rep('<script type="importmap">', data + '<script type="importmap">')
    # frame the pens sticking out of the top too
    rep("const target = new THREE.Vector3(0, 66, 0);", "const target = new THREE.Vector3(0, 84, 0);")
    rep("const dist = 120 / Math.sin", "const dist = 150 / Math.sin")
    s = s.rstrip() + "\n</body>\n</html>\n"

    out = PROJECT / "mini-mac.html"
    out.write_text(s)
    print(f"{out}  {out.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()

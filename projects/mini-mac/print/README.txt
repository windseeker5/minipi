MINI MAC (version 2): a 3D-printed case for a Raspberry Pi 4, a USB stick and an SPI screen
============================================================================================
Shaped like the 1984 Macintosh, at a bit under half its size: 10.8 x 12.8 x 15.2 cm.
Like the real Mac, the top has two air grilles with a dip between them. The dip holds a
removable bin (a tray with a deep pen well at the back right): lift it out to clean it, and
to reach the Pi's 4 screws. Nothing loops outside: a USB-C splitter on the Pi's side port
takes the power in and holds the USB stick, which lies in the bottom band.

THE FILES (each one is already turned the right way for printing)
  1-body.stl          the main shell. Prints lying on its back. About 4-5 h.
  2-front.stl         the front piece for the 3.5" screen. Prints face down. About 1.5-2 h.
  2-front-3.2in.stl   the same front piece for the old 3.2" screen.
  3-bin.stl           the removable bin. Prints standing. About 2 h.
  4-logo-red.stl      the raspberry logo, in red. Each ball of the berry is domed and stands
                      1 mm out of the face. Prints flat side down, domes up, with 0.08 mm
                      layers so the domes come out smooth. About 15 minutes.
                      It presses into the pocket at the bottom left of the front piece.

SETTINGS
  PLA (or PETG), 0.4 mm nozzle, 0.2 mm layers, 3 walls, 15 % infill.
  No supports needed: every overhang is 45° or less.
  Fits a 180 x 180 mm bed (the biggest piece stands 128 mm tall). About 300 g of plastic.

Print a front piece once its screen is here: its 4 little hooks must match the screen's
thickness.

HARDWARE
  Screws: all from the Swpeet kit (hex socket head, use its hex keys). No nuts: each hole is
  printed a bit smaller than the screw, so the screw cuts its own thread in the plastic.
  Turn slowly the first time and stop when snug, or the plastic thread strips.
  4 x M2.5 x 8   Pi onto its 4 posts, from the top, through the bin's opening (2 mm key)
  4 x M3 x 6     front piece, 2 per side of the body, into its tabs (2.5 mm key).
                 Not M3 x 12: at the top it would hit the wall of the dip.
  USB-C splitter with charging (power in + one USB-A port), on the Pi's USB-C port
  Official 15 W Raspberry Pi power supply, into the USB-C socket at the back
  Later, maybe: a small USB-C socket glued behind the floppy slot, which is a straight
  opening (40 x 4.5 mm) through the front piece.

ASSEMBLY (front piece off, bin out)
  1. Screw the panel USB-C socket into the hole at the back, on the right.
  2. Pass the splitter's two heads down through the hole in the shelf, at the back right,
     with the back socket's cable. Plug the USB stick into the USB-A head and slide it in
     under the shelf, on the left. Plug the back socket's cable into the USB-C head.
  3. Set the Pi on its 4 posts and slide it back until its ports sit in the holes of the back
     wall. Screw it down from the top, through the bin's opening.
  4. Plug the splitter's USB-C plug into the Pi's side USB-C port.
  5. Press the screen into the front piece from behind until the 4 hooks click.
     Plug the 40-pin ribbon into the screen and the Pi. CHECK PIN 1 (red stripe) BEFORE POWER-ON.
  6. Press the red logo into its pocket on the front, with a drop of glue.
  7. Slide the front piece on and put in the 4 side screws. Drop the bin into the dip on top.

TO CHANGE THE USB STICK: take off the front piece (4 screws) and pull the stick out of its head.

Source: the model is a Python script (projects/mini-mac/cad/minimac.py) and every size is a setting
at the top. MINIMAC_SCREEN=3.2 builds the front piece for the old 3.2" screen.

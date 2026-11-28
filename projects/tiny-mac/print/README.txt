TINY MAC (version 2): a 3D-printed case for the miniesp32 clock (ESP32 + 1.69" screen)
=====================================================================================
Shaped like the 1984 Macintosh, tiny: 6.0 x 8.4 x 7.4 cm. The screen sits in a big sloped frame
like the Mac's, with a real floppy slot below. No screws show from outside.

What changed since version 1 (the blue test print):
  - bigger sloped frame around the screen (46 x 40 mm opening): looks like a bigger screen
  - the front leans back 10 degrees instead of 4 (easier to read from above)
  - the floppy slot goes all the way through
  - the case is 4 mm deeper so the ESP32 still fits behind the more tilted front
  All 4 files changed: print them all again (the version 1 base plate is 4 mm too short).

PRINT IN THIS ORDER (each file is already turned the right way for printing)
  0-test-screen.stl   FIRST. Only the screen corner of the front piece, about 10-15 min.
                      Press the screen in from behind: the 4 hooks should click over the back of
                      the blue board, and the picture should sit centred in the window.
                      Tell Claude what you see (loose / tight / picture off-centre) before printing 2.
  1-body.stl          the shell. Prints lying on its back. About 1-1.5 h.
  2-front.stl         the front piece. Prints face down. About 35 min.
  3-base-plate.stl    the ESP32's base plate. Prints flat, posts up. About 15 min.
                      Check the board drops onto the 4 pegs before you print the body.

SETTINGS (Bambu Studio, A1 mini)
  Open the plain STL files in Bambu Studio (start it empty, then drag the files in).
  Bambu PLA Basic, 0.4 mm nozzle, "0.20mm Standard @BBL A1M". No supports.
  Body, front and base plate fit together on one plate if you want (about 2 h).

HARDWARE (Swpeet kit, no nuts: each hole is a bit smaller, the screw cuts its own thread.
          Turn slowly and stop when snug.)
  2 x M3 x 12   front piece, from underneath, up through the bottom (2.5 mm key)
  2 x M3 x 6    base plate, into the two rails in the bottom of the body
  The front piece also has 2 snap hooks at the top that click into the 2 short slots
  in the top. To take the front off: remove the 2 bottom screws, push the hooks down
  through the slots with a small screwdriver, pull the front forward.

ASSEMBLY
  1. Put the ESP32 on the base plate's 4 pegs, USB-C toward the back, chip toward the front.
     The 8 wire plugs stay on its pins underneath.
  2. Slide the base plate in from the front, its back edge under the little lip on the back
     wall, and screw its 2 front screws into the rails.
  3. Press the screen into the front piece from behind until the 4 hooks click. Its cable
     connector is on the LEFT seen from the front.
  4. Push the front piece on (top first: the hooks click into the top), then the 2 screws
     from underneath.
  5. USB-C cable into the hole at the back.

Note: with the case closed, the BOOT button can't be reached (it was used to forget the WiFi).

Source: projects/tiny-mac/cad/minimac.py (every size is a setting at the top).
Preview: projects/tiny-mac/tiny-mac.html

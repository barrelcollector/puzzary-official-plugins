# Jigsaw

Jigsaw is a digital-first image puzzle. Authors choose an image in the regular
Generate wizard, choose a grid size, add accessible image text, and preview the
processed image before publishing. Raster images are resized and stripped of
metadata in the browser; embedded PNG, JPEG, WebP, and sanitized SVG data are
validated again by the server.

Players can drag a piece to its matching board position or tap a piece and then
tap a position. Correct pieces snap into place, progress is saved to the signed-in
account, and completing every piece finishes the puzzle. The same play surface
works with mouse, keyboard, and touch-sized controls.

Group Solve shares correctly placed pieces while preserving each participant's
local selection. Only the host or a moderator can reset the shared board.

## Print and API behavior

Browser play is the primary experience. The print view is intentionally a
best-effort fallback: it prints the source image with a rectangular cutting grid
rather than reproducing interactive pieces. The normal Puzzary puzzle APIs expose
the image metadata, piece layout, and progress contract, but do not provide a
separate physical-piece export format.

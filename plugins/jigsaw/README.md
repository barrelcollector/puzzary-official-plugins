# Jigsaw

Jigsaw is a digital-first image puzzle. Authors choose an image in the regular
Generate wizard, choose a grid size and rectangular or traditional interlocking
edges, add accessible image text, and preview the processed image before publishing.
Traditional pieces support Simple, Varied, and Bold seeded geometry presets. Every
shared edge is generated once and persisted with the puzzle so adjoining pieces,
reloads, Group Solve, and print output use identical complementary curves.
Raster images are resized and stripped of
metadata in the browser; embedded PNG, JPEG, WebP, and sanitized SVG data are
validated again by the server.

Players can drag a piece to its matching board position or tap a piece and then
tap a position. Correct pieces snap into place, progress is saved to the signed-in
account, and completing every piece finishes the puzzle. Correctly placed pieces
are composited into one continuous artwork layer to avoid internal seams at
different viewport sizes and pixel densities. The same play surface works with
mouse, keyboard, and touch-sized controls.

Authors may make the reference image available or suppress it for restricted
experiences. When available, each player can independently show or hide the board
overlay and adjust its opacity. These view preferences are retained in that
browser and do not alter shared puzzle progress.

Group Solve shares correctly placed pieces while preserving each participant's
local selection. Only the host or a moderator can reset the shared board.

## Print and API behavior

Browser play is the primary experience. Rectangular puzzles print a dashed cutting
grid. Traditional puzzles print the exact persisted piece paths over the source
image. The normal Puzzary puzzle APIs expose the image metadata, piece layout,
geometry, reference policy, and progress contract. Dedicated cutting-machine
exports and separated physical-piece sheets remain future enhancements.

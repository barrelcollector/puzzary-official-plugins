# Jigsaw

Assemble a picture by moving pieces from the loose-piece tray onto the board.

![Sunset Valley Jigsaw with seven traditional pieces snapped onto the board and loose pieces in the tray](../../docs/gameplay/jigsaw.png)

## How to play

- Drag a loose piece to a board position with a mouse or touch. You can also select a piece, then select its position with touch or a keyboard.
- Start with the corners and outside edges. Use distinctive colors and patterns to orient the inner pieces.
- **Shuffle loose pieces** changes the tray order while leaving placed pieces in position. **Reset** clears the board.
- When the author enables a reference, show or hide the overlay and adjust its opacity to suit your view.

Correct pieces snap into place. Puzzary saves your progress to your account and
marks the puzzle complete when every piece is placed. Placed pieces form a
continuous artwork layer when the board resizes.

## Create a puzzle

Use **Generate → Jigsaw** to choose an image, a grid size, and rectangular or traditional interlocking
edges, add accessible image text, and preview the processed image before publishing.
Traditional pieces support Simple, Varied, and Bold seeded geometry presets. Every
shared edge is generated once and persisted with the puzzle so adjoining pieces,
reloads, Group Solve, and print output use identical complementary curves.
Raster images are resized and stripped of
metadata in the browser; embedded PNG, JPEG, WebP, and sanitized SVG data are
validated again by the server.

Authors may make the reference image available or suppress it for restricted
experiences. When available, each player can independently show or hide the board
overlay and adjust its opacity. These view preferences are retained in that
browser and do not alter shared puzzle progress.

## Group Solve

Group Solve synchronizes pieces once they have been placed. The tray, selected
piece, and reference controls are local to each player. Only the host or a
moderator can reset the shared board.

## Print and API behavior

Browser play is the primary experience. Rectangular puzzles print a dashed cutting
grid. Traditional puzzles print the exact persisted piece paths over the source
image. The normal Puzzary puzzle APIs expose the image metadata, piece layout,
geometry, reference policy, and progress contract. Dedicated cutting-machine
exports and separated physical-piece sheets remain future enhancements.

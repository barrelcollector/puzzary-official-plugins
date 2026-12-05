# Nonogram / Picross

Reconstruct a hidden pixel picture using number clues beside each row and above each column. A clue gives the lengths of the consecutive filled runs on that line.

![Partially filled heart-shaped Nonogram with row and column clues and marked empty cells](../../docs/gameplay/nonogram.png)

## How to play

1. Read the row clues left to right and the column clues top to bottom. A clue of `2 1` means two filled cells together, at least one empty cell, then one filled cell.
2. Use **Fill** to mark a solid square, **Empty** to mark a known blank, and **Erase** to remove an uncertain mark.
3. Work between rows and columns. Start with long runs or lines whose runs and required gaps nearly fill the available space.
4. Use **Check** to validate the grid. Some puzzles automatically confirm completed rows or columns.

Place a long run as early and as late as the clues allow. The squares those two placements share must be filled.

## Create a puzzle

Use **Generate → Nonogram** for square grids between 5 and 15 cells per side. Choose picture symmetry, optional starter cells, and row or column auto-confirmation. In the advanced editor, supply a picture grid as a JSON array of rows of `0` and `1`. Puzzary derives the clues from the picture.

## Play together, print, or download

Group Solve shares fills and empty marks. The print layout keeps the clue headers around the grid. Eligible offline downloads support marking cells and checking the completed picture.

**Package slug** `nonogram`

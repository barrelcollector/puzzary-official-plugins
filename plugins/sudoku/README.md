# Sudoku

Fill the grid so every row, column, and outlined box contains each required digit exactly once. Given digits stay fixed as you solve.

![Partially filled Sudoku with boxed groups, fixed starter digits, and a Check button](../../docs/gameplay/sudoku.png)

## How to play

1. Read the target digit range shown above the board. A 9 × 9 puzzle uses 1 through 9.
2. Pick a blank cell and rule out digits already used in its row, column, or box. Enter a digit when it is the only remaining candidate.
3. If a cell has several candidates, look for a digit that fits only one open cell in its row, column, or box.
4. Select **Check** to validate the grid. Puzzles with manual progressive validation can also show **Check Units** for eligible rows, columns, or boxes.

## Create a puzzle

Use **Generate → Sudoku** for 4 × 4, 6 × 6, or classic 9 × 9 grids, then choose the difficulty or adjust the given cells. Progressive Solve can recognize completed units automatically or on request. Authors can specify the order of units and choose whether completed units lock. The advanced editor supports custom grids.

## Play together, print, or download

Group Solve shares entries. Printed grids emphasize box boundaries, and current-state printing can include entered digits. Eligible offline downloads can validate completed grids using the Sudoku rules on the device.

**Package slug** `sudoku`

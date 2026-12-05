# Cross Equations

A shared number grid where each row and column is an arithmetic equation. A blank at an intersection has to satisfy both equations that use it.

![Cross Equations board with starter values, blank number cells, and an across and down equation list](../../docs/gameplay/cross_equations.png)

## How to play

1. Read the given numbers, operators, and result cells in each equation.
2. Enter a number in an empty square. Work left to right across a row and top to bottom down a column. The operations apply in the displayed order. For example, `2 + 3 × 4` evaluates to `20`.
3. Start with an equation that has just one empty cell. Use the number you find as a new clue for the crossing equation.
4. Select **Check** to validate the grid.

The same number may be usable in different cells. The arithmetic constraints determine what belongs in each position.

## Create a puzzle

Use **Generate → Cross Equations** to choose the grid size, operator set, number and result ranges, and starting clues. Authors can allow division and control whether divisions must yield whole numbers. Smaller grids with addition are a good introduction. The advanced editor supports manually defined boards.

## Play together, print, or download

Group Solve shares the grid so another player can work through the crossing equations while you fill an entry. The module also has a printable worksheet. Download eligible puzzles for offline entry and whole-puzzle checking.

**Package slug** `cross_equations`

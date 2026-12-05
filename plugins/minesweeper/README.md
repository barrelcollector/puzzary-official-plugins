# Minesweeper

Reveal every safe cell without hitting a mine. Each revealed number counts the mines in the eight cells surrounding it, including diagonals.

![Minesweeper board with a revealed safe area, numbered boundary, and a flagged cell](../../docs/gameplay/minesweeper.png)

## How to play

1. Choose **Reveal** and select a hidden cell. A mine ends that attempt. A numbered cell tells you how many neighboring cells contain mines.
2. Choose **Flag** to mark a suspected mine. On a mouse, right-click also toggles a flag. Flags are reminders. The board is won when all safe cells are open.
3. If a number already touches that many flags, its other hidden neighbors are safe. If its remaining hidden neighbors are exactly enough to satisfy the number, they can all be flagged.
4. Use **Reveal a safe cell** when you need a hint, or **Restart board** to try the same layout again.

## Create a puzzle

Use **Generate → Minesweeper** to set the width, height, and mine count. A 9 × 9 board with 10 mines is a manageable starting point. Turn on **Open connected safe spaces** to have every zero-mine reveal open its connected clear area and the numbered cells along its boundary. Turn it off for single-cell reveals.

## Play together or download

In Group Solve, reveals and flags update the shared board. Eligible offline downloads can run the game on the device. Minesweeper is a digital-only module.

**Package slug** `minesweeper`

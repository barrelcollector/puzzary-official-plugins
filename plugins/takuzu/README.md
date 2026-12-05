# Takuzu

Use binary logic to fill an even square with zeros and ones. Every row and column must balance both digits, avoid three identical consecutive digits, and be distinct from other lines in the same direction.

![A partly completed six-by-six Takuzu board with 0 and 1 tools](../../docs/gameplay/takuzu.png)

## How to play

1. Choose **Cycle** to cycle a cell among blank, 0, and 1. The separate **0**, **1**, and erase tools let you mark several cells directly.
2. If two matching digits sit together, the spaces directly beside that pair must contain the other digit. In a pattern such as `1 _ 1`, the middle cell must be 0.
3. Once a line has half its cells set to a digit, the rest of that line must use the other digit. Compare full rows with other rows and full columns with other columns.
4. Select **Check** to validate your grid. Auto-confirmed lines can provide feedback when the puzzle enables that option.

## Create a puzzle

Use **Generate → Takuzu** for a 4 × 4, 6 × 6, 8 × 8, or 10 × 10 board. Configure starter cells and automatic line confirmation. The advanced editor accepts a valid square solution grid of zeros and ones.

## Play together, print, or download

Group Solve shares the grid. The print layout keeps the starter digits and blank cells on a worksheet. Eligible offline downloads can validate a completed board using the binary rules.

**Package slug** `takuzu`

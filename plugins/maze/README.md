# Maze

Trace a continuous route through the maze from **S** to **F**. Walls block movement, and a wrong turn can be undone by retracing your path.

![Wide maze with a partially traced teal route starting at S](../../docs/gameplay/maze.png)

## How to play

1. Start at **S** and drag along the corridors with a mouse or touch. Follow the open edge between adjacent cells.
2. If you reach a dead end, drag backward along the route to undo that section. **Clear Path** removes the current trace.
3. Reach **F** and use **Mark Complete** to finish.

Trace a few junctions at a time. Backtracking preserves the route you still want to keep.

## Create a puzzle

Use **Generate → Maze** for square and wide presets, or set a custom width and height between 5 and 30 cells. Enable loops for routes with alternate passages, or disable them for a tree-shaped maze. A seed lets you recreate the same layout with the same settings. In the advanced editor, draw the walls for a custom maze.

## Play together, print, or download

In Group Solve, choose **Co-op** for a shared route, **Companions** for individual colored routes, or **Rally** for a relay through checkpoints. Rally hosts choose the number of legs. The print version shows the maze and its endpoints. Eligible offline downloads can validate a completed route using the public wall layout.

**Package slug** `maze`

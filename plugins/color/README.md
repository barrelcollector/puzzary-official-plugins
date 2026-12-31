# Color

Fill bounded areas in an illustration using your own colors in **Free Coloring**
or the numbered legend in **Color by Numbers**.

![Partly colored lighthouse with a numbered palette and zoom and pan controls](../../docs/gameplay/color.png)

## How to play

1. Select a palette swatch. In Color by Numbers, match the swatch number to the region label.
2. Click or tap an outlined region to fill it. You can also select regions through the keyboard region list.
3. Use **Undo** and **Redo** to revise fills. Zoom in for small regions, use **Pan** to move around, and choose **Fit** to see the whole picture.
4. Use **Mark Complete** in Free Coloring when you are happy with the artwork. Use **Check Colors** in Color by Numbers.

With Progressive Reveal, completing visible regions opens more of the drawing.

## Export completed artwork

On a Core version that supports image export, open **Export** and select
**Download artwork (PNG)** after completing the puzzle. The file preserves the
artwork's dimensions, fills, outlines and selected background. It omits play
controls and region labels. This works for saved solo artwork, authorized
completed Group Solve artwork, and downloaded offline copies. Choose
**Print or download PDF** in the same menu for the paper layout.

## Create a coloring page

Use **Generate → Color**. Authors can upload a
PNG, JPEG, WebP, sanitized SVG, or a raster-image PDF page in the regular
Generate wizard. The browser automatically converts it to line art and detects
regions. Advanced controls support outline correction, region merging or
splitting, palette assignment, and either Free Coloring or Color by Numbers.
The converter permanently closes the artwork's outer edge so regions that run
to the page boundary remain enclosed and reliably fillable.

The published puzzle contains only processed line art and normalized region
geometry. Player fills use the standard Puzzary progress API and are available
offline. The original upload is processed non-destructively in the editor and
is not included in the player payload.

Authors can mark detected areas as background regions. Background regions do
not count toward completion or Color by Numbers targets, and can use an
authored solid color or image. An author may also let players replace that
background with a shared solid color or compressed image. Background state is
saved with normal progress and is included in current-state printing.

Progressive Reveal can expose regions in an authored sequence or through
shared-edge adjacency. Authors choose starting regions and optional additional
multiplayer starts; disconnected adjacency groups receive a safe fallback
start. Hidden outlines, labels, fills, and direct-fill controls remain hidden
until unlocked. The same reveal state is used by saved progress, Group Solve,
offline play, and current-state printing.

The player viewport supports cursor-centered wheel zoom, pinch zoom,
two-finger pan, an explicit Pan mode, fit/reset controls, and fullscreen
expansion. Gestures do not color regions accidentally.

## Group Solve

Color supports live Group Solve sessions. Every accepted region fill is shared
with the group, and the standard participant marker shows who most recently
colored each region in the keyboard region list. Each participant keeps their
own selected palette color and zoom level.

Undo and redo only change a region while that participant's corresponding edit
is still the latest accepted change, so an older undo cannot overwrite another
participant's newer work. Only the host or a moderator can reset the shared
artwork. Free Coloring shares its Mark Complete state; Color by Numbers checks
the shared fills against the legend. Group Solve requires a connection.

## Print or download

Print the line art and, for a numbered puzzle, its palette legend. Current-state
printing can include saved fills and the active background. Eligible offline
downloads support coloring and preserve the downloaded puzzle's reveal settings.

Remote pointers use artwork-relative coordinates, so each participant sees the
same point after applying their own viewport size, zoom, scroll position, and
pixel density. Pointers outside the visible artwork viewport are clipped.

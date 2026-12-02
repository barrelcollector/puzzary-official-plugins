# Color

Interactive and printable region coloring in one module. Authors can upload a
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
the shared fills against the legend. Group Solve requires a connection even
though individual Color puzzles support offline play.

Remote pointers use artwork-relative coordinates, so each participant sees the
same point after applying their own viewport size, zoom, scroll position, and
pixel density. Pointers outside the visible artwork viewport are clipped.

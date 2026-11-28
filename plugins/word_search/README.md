# Word Search

Printable and interactive hidden-word grids.

This package owns the `word_search` type and retains its stable slug and
saved-puzzle payload contract across upgrades.

Found words are saved monotonically so overlapping or delayed requests cannot
erase earlier progress. Reopening a puzzle restores the found-word list,
completion count and the confirmed paths highlighted in the grid.


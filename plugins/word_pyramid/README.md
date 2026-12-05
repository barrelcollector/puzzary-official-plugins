# Word Pyramid

Solve clues from the smallest row to the largest. Each row is one letter longer than the preceding row. A strict pyramid also carries forward every letter from the previous answer.

![Five-row Word Pyramid with a starter answer at the top and clues attached to each row](../../docs/gameplay/word_pyramid.png)

## How to play

1. Begin with the shortest clue. Type its answer into the row. A starter row may already be filled.
2. Move down one row at a time. In a strict pyramid, rearrange the previous letters and add one new letter. For example, **ART** can become **STAR**, then **STARE**.
3. Compare the growing word with its clue. Double-check repeated letters, since each occurrence counts.
4. Use **More clues** when provided, and **Check** to validate the pyramid.

A clue ladder can use the loose rule, which gives each row its own answer and preserves the increasing lengths.

## Create a puzzle

Use **Generate → Word Pyramid** with a word bank containing definitions or clues. Choose the number of rows, starting word length, chain rule, clue placement, print layout, and starter rows. The advanced editor accepts a hand-written sequence of answers and clues. Curate a broad word bank for strict chains, since every new row needs a compatible word.

## Play together, print, or download

Group Solve shares row entries and clue progress. Choose a print layout with clues alongside or below the pyramid. Eligible offline downloads support entering rows and checking the puzzle. Extra clues need a connection.

**Package slug** `word_pyramid`

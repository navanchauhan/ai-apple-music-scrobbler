# Appearance

[snapshots/](snapshots) shows the original with the listener from [fixtures/listener.json](fixtures/listener.json), at 1280×900 (desktop), 900×1000 (tablet) and 390×844 (phone). They were taken in Chrome on macOS. Fonts for labels vary by system.

## Colours

| Role | Day | Night |
| --- | --- | --- |
| Paper (background) | `#f7f2e9` | `#161b1f` |
| Ink (text) | `#49443e` | `#ded6c8` |
| Headings, track names | `#35312d` | `#f2e9d8` |
| Muted text | `#716961` | `#b5afa5` |
| Hairlines | `rgb(74 60 45 / 24%)` | `rgb(230 222 207 / 24%)` |
| Accent (links, buttons) | `#1a5b74` | `#97cbdc` |
| Rail | `#164c62` | `#103747` |
| Text on the rail | `#fffaf0` | `#f2e9d8` |
| Secondary text on the rail | `#c6dbe0` | `#b7cdd4` |

**[VIS-6]** These colours must be used for these roles. Night mode also asks the browser for dark form controls.

## Type

**[VIS-7]** Headings and text are EB Garamond (bold headings, real italics); the name on the rail is Abril Fatface. Both are in [resources/fonts](resources/fonts) and must be served by Needle itself. The font files name their families `EB Garamond` and `Abril Fatface`; use those names in the styles too. Labels, times, table headings, buttons and fields use a humanist sans from the system: Seravek, Gill Sans Nova, Ubuntu, Calibri, DejaVu Sans, Source Sans, in that order.

- Text 21px with 1.5 line height (19.2px on narrow screens). Main heading 40px (32px), second 32px (25.6px), third 24px; line height 1.25. Journal table 19.2px. Labels 16px.
- Old-style figures in text; lining, evenly spaced figures in tables and labels.
- Links and buttons are underlined text in the accent colour: 1px, 2px on hover. Buttons have no box. Fields have only a bottom line.
- Focus: a 2px outline in the text colour, 4px away.

## Layout

- **[VIS-1]** Wide screens: a fixed, full-height rail on the left, 29% of the width between 272 and 360px, everything on it centred. The page scrolls beside it.
- **[VIS-2]** The main column starts a gutter (7.75% of the width, between 48 and 120px) after the rail, 80px from the top, at most 800px wide. It leaves about the same gutter on its right, so it is 722px wide at 1280 and 569px at 900. Running text and the landing page stay within 640px.
- At 1024px and below the rail is 248px and the gutter about 42px.
- **[VIS-3]** At 768px and below the rail becomes a header across the top, under 260px high: name, then navigation in a row, then footer items in a row. The main column is 89% of the width, at most 640px. Nothing may scroll sideways, down to 320px. At 390px the header is about 180px tall, with the navigation on one line.
- The name sits in a double-lined box as wide as the rail's content: a 1px line with a second, fainter one 5px inside; 48px type (34px and a 176px box in the header).
- On wide screens the name's box starts 80px from the top and is about 123px tall. The rail's navigation is a centred list that starts 32px below it, with lines 35px apart; the current page is bold and underlined. The footer ends 48px above the bottom: a line of text, then the two controls side by side.
- On wide but very low screens (under 512px high) the rail's spacing shrinks.
- **[VIS-4]** Journal table: columns of 31%, 24%, the rest, and 18%, played time right-aligned, albums in italics, hairlines between rows, muted sans headings. At 1152px and below only Track and Played remain, and artist and album move under the track in smaller muted type. Track names are regular weight; albums and times are muted, and times are in the sans. A hairline also runs above the headings. A row with one line of text is 47px tall, or about 70px with the artist and album underneath. There Track takes about 72% of the width and Played the rest. Names are never cut off: a long track, artist or album wraps onto more lines, also inside a very long word, and the row grows. On a phone the date and time may take two lines.
- **[VIS-5]** Review table: 40%, the rest, 35%. Long names wrap here too. The artist is under the track in muted italics. Statuses and times are muted sans, and times are right-aligned. The note above the table is small, muted and italic. Plays that cannot be selected show no checkbox, but keep its space. At 608px and below the headings go, and each play becomes a block: track and status side by side, then the time across the full width.
- Connections: a list with hairlines, service names bold on the left third, at most 640px wide.
- Status messages have a 2px accent line on their left.
- Questions and "Disconnect services" are rows between hairlines, in the accent colour, without a marker, underlined when open.

## The record

**[VIS-8]** Between two hairlines: a round black disc, 21% of the window's width between 80 and 112px, with fine grooves and soft light reflections, a round label covering 56% of it, and a small hole showing the paper. The label is the cover picture, or terracotta above cream (`#b55239`, `#e8d49d`) without one. Beside it: the heading, in the same serif at 25.6px, then the track. For a signed-in listener the whole block also has the accent line of a status message on its left. It turns once every 4 seconds while "Now Playing", stands still for "Recently played", and never turns for people who prefer reduced motion. It is hidden from assistive technology.

## How a judge compares

**[VIS-9]** With the published listener, each page must look like its snapshot. Pictures are reduced to 4-pixel cells and compared in 32 by 64 pixel tiles. At least 80% of tiles with print must be found within 48 pixels up or down and 16 across, in both directions, and 90% of plain tiles must keep their colour. Exact letter shapes and small offsets do not matter; missing blocks, other proportions and other colours do.

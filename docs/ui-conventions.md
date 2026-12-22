# Doodle interface conventions

Written 2026-08-30 after a consistency pass over every screen. These are the
rules the interface follows; a change that breaks one should change this file
too, or be reconsidered.

## Naming

**Doodle is the app. A doodle is a picture.** Capital D only when it names the
application or the Studio. "Save this doodle", "Open Doodle Studio", "Saved
doodles".

**One label per concept, across every form.** The three layout forms each set a
caption, a caption size and a margin, and each had invented its own wording for
them. The same setting reads the same wherever it appears:

| Concept | Label |
|---|---|
| Caption text | `Caption (optional)` |
| Caption size | `Caption size (pt)` |
| Which way round the page is | `Orientation` |
| Margin around the artwork | `Margin (mm)` |
| Margin around a badge grid | `Outer margin (mm)` |

The last is deliberately different: it is the margin around the whole sheet of
badges, not around one picture, so sharing a name would mislead.

**One label per action.** Returning to a blank homepage is `New doodle`
everywhere. Drawing is `Draw`, never `Create` or `Generate`.

## Casing

Sentence case for every label, button, heading and tab. Not Title Case. Proper
nouns keep their capitals: `Open OpenAI API keys`, `Doodle Studio`.

## Icons

Material Symbols (`icon=":material/name:"`), never emoji or typed glyphs. Arrows
such as `←` and `↗`, and symbols such as `♡` and `↻`, were used as makeshift
icons on four buttons; they render at text weight, do not match the Material set
used elsewhere, and are read aloud as punctuation by a screen reader.

The page icon in `st.set_page_config` stays an emoji, because that parameter
takes no Material Symbol.

## Buttons

One primary button per screen, on the action that screen exists for. Everything
else is secondary. A button label is a verb phrase describing what happens:
`Draw it`, `Build the PDF`, `Save to your doodles`.

Step numbers belong in the step heading above a control, never inside the
button's own label.

## Instructions

Help that explains a control goes in `help=` or a caption beneath it, not inside
the label. `Copies (0 = fill sheet)` put a rule where the name should be.

## Native elements over HTML

Prefer Streamlit's own elements. `st.container(border=True)` for grouping,
`st.segmented_control` for a compact either/or. Injected CSS is limited to the
homepage, where the defect being fixed lives inside Streamlit's own input chrome
and no native API reaches it.

## Routes

Every doodle is kept automatically, in History, the moment it is the picture on
screen: a new drawing, an alternative tapped, each change made to it, anything
set in Doodle Studio, and a character's portrait opened as a doodle. The same
picture seen again reuses its entry. Favourites are the ones kept on purpose,
marked with the heart. They replaced a library that held only what had been
saved by hand, so every picture nobody thought to save was lost. The rules:

- History and Favourites are reachable from wherever a doodle exists, never only
  from inside Doodle Studio. The top bar carries both; the homepage offers them
  in its top-right corner once there is at least one doodle, out of the centre
  column, and shows nothing there before that.
- The result screen's heart adds the doodle to favourites and takes it out
  again. There is no separate save step to forget.
- One picture, one screen. Opening a doodle from History or Favourites lands
  exactly where a freshly drawn one does, on the result screen, ready to print,
  with its grown-up sheet when it had one. It used to open Doodle
  Studio instead, so the same doodle wore two entirely different interfaces
  depending on how it was reached: a friendly page with the drawing and four
  buttons, or a numbered form with a black/white threshold slider and a
  despeckle menu. Doodle Studio is where the millimetres and the sliders live
  and is one click away under "Other sizes & advanced options"; it is not the
  front door to a picture.
- Adding someone to the cast, and redrawing an existing character's portrait,
  both stay on the characters screen with a confirmation naming who changed.
  Neither is a doodle: a saved character with no route back to a printable
  copy of their portrait once looked like one, headed "Your Doodle is ready"
  with buttons that made no sense for a face with no scene behind it. Every
  character tile carries its own `Open as a doodle` button instead, which
  costs nothing and works for a character added weeks ago as well as one
  just drawn.

Deleting a doodle asks first, and says so when it is a favourite. It removes the
only copy. Clearing History asks first too, and keeps every favourite.

## Printing

Every PDF Doodle builds exists to be printed at an exact millimetre size, so
the button beside one opens the browser's print dialogue rather than saving a
file. The bytes are handed to the page, loaded into a hidden frame and printed
from there, which is the only route a web page has to a print dialogue.

Downloading remains available under "Nothing happened when I pressed print",
for the browsers that refuse. Wherever printing is offered, the instruction to
set Scale to 100% and turn off Fit to page goes with it: the browser's own
default rescales a PDF, which is exactly the distortion the Print scale page
exists to correct.

## Before the drawing, and after it

Anything that changes what gets drawn is asked before the drawing, on the
homepage. Putting those controls only in Doodle Studio meant the first way to
change how many pictures Doodle draws was to draw the wrong one first and pay
for it. The answers persist, because a parent drawing for the same children
wants the same answers every time.

The homepage owes those answers a home that does not cost it its shape. Below
the logo it holds one full-width element, the idea box, and the button that
acts on it; the settings are a line of small grey text under the button reading
the current answers, each one opening its choices in a floating panel. A panel
below the button turned the page into a column of same-weight boxes, which is
the look the page exists to avoid. Nothing on the homepage opens in place, so
nothing below it ever moves.

Every screen holding a doodle carries the same top bar: the logo, `History`,
`Favourites (n)` and `New doodle`. Each route is one click from the top of the
page, never at the bottom of one and inside a tab on another.

Every screen, the homepage and the drawing screen included, carries `Back` and
`Forward` at the very top, greyed out when there is nowhere to go. There are no
other Back buttons: they used to be dotted about, one per screen and each with
its own idea of where it led, while the browser's own Back did nothing useful.
The pair and the browser's own buttons now walk one trail. The drawing screen
and the connection screen are never stops on it, so no Back or Forward can land
on the drawing screen and pay for a picture again; Back on the drawing screen
counts as Stop, and keeps whatever is already drawn.

`Draw this idea again` redraws the same idea; `New doodle` returns to an empty
homepage. The two used to read `Draw another` and `New doodle`, which describe
each other.

## While it draws

A batch of more than one picture is drawn one at a time, in one script run
each, rather than inside a single blocking call: the page comes back to life
between pictures with a live "Drawing 2 of 4" and a Stop drawing button,
where a whole-batch call would leave nothing on the page pressable until
every picture was done. The count is plain text, never a progress bar —
there is no fraction of a picture to show, only whole ones finished.

Stopping keeps whatever has already been drawn and goes straight to the
result screen with it, exactly as if that many had been asked for. Only
when nothing at all has been drawn yet does it return to the homepage, idea
still in the box. A request already sent to the drawing service finishes
and is charged regardless of when Stop is pressed — the copy says so
plainly rather than implying the picture in flight can be recalled.

A scene starring saved characters still draws one at a time through its own
call (refine_with_provider, carrying reference photographs) rather than
generate_with_provider's. With grown-up versions on, each scene and its
grown-up version are drawn before the next scene is begun, so stopping
partway leaves whole scenes.

The built-in-sample path draws nothing and costs nothing, so it keeps its
single blocking call and gains no Stop button: there would be nothing for
it to stop.

The homepage's settings line has no business on this screen — those
questions are already answered — and is hidden here outright rather than
left to not be drawn, the same defensiveness the corner "Saved doodles (n)"
link and the settings-row CSS elsewhere already show it.

Working the scene out comes first, as `Working out what to draw…` on the same
screen. When it could not be done, the picture is still drawn and the result
screen says that nobody worked the scene out. It never stops a drawing.

## One idea, two readers

"Who it is for" runs from a toddler's dozen large regions to a grown-up's
hundred and fifty small ones, and it changes the drawing rather than only the
words around it: the region count, the line weight and whether decorative
pattern is welcome all come from the chosen level. Every level still obeys the
rules that make a sheet colourable, so a grown-up page is intricate but never
shaded or filled.

Ticking "Also draw a grown-up version of each scene" draws every scene twice,
once for the children and once at grown-up detail, so a family colours the same
picture at once. Three scenes make six pictures, and the homepage says so. Until
21 December 2026 the tick overruled the number asked for and drew one scene;
Ollie asked for three stable scenes with a grown-up version of each and got one.

With several scenes, the result screen shows them all first, each children's
sheet beside its grown-up version, and the open one large underneath. The
children's sheet stays the doodle: changing, colouring and saving all act on it,
and the grown-up sheet is a second thing to print.

The grown-up sheet is cleaned more gently than the children's. The despeckle
pass that removes stray pixels from a bold drawing eats fine pattern work, and
thickening lines closes the smallest regions altogether.

## Word searches

A switch above the idea box, `Colouring page` / `Word search`, changes what the
homepage makes; the choice is remembered. It is a segmented control outside the
form, so the page still holds one text box and one button below the logo. In
word search mode the same box takes a topic or a list of words (placeholder
"A topic, or your own words: cat, dog, hen"), and the button reads
`Make the word search`.

The settings line swaps the picture count, style and characters for one
difficulty item, named after the preset or favourite chosen (`4-5 years`,
`Custom`, a favourite's own name). The image model stays, because it draws the
clue pictures. The difficulty panel holds the four presets, saved favourites
with `Delete <name>`, the `Pictures beside the words` switch, the custom
controls (`Grid size`, `Number of words`, `Directions`, `Capital letters`) and
`Save as a favourite` with a `Name for this favourite` box. Changing any custom
control selects Custom.

The result screen carries `Print this word search` (primary), `Save as a PDF`,
`Make another` (same words, new grid, pictures from the cache, no new charge)
and `Add to favourites`. Words that did not fit are named in a notice, never
dropped silently. The sheet is kept in History like any doodle and reopens on
the word search screen.

## Colour is for the screen only

`Colour it in for me` draws a coloured copy of the doodle to look at while
colouring the printed one. It never touches the PDF: the file that prints is
always the line art, because a colouring page a child cannot colour is not one.

The coloured copy is kept for as long as the picture is unchanged, so looking
at it again is free. Changing the picture, or choosing a different alternative,
asks again, because the copy no longer matches what is on screen.

## Who's in the picture

Three decisions from adding a saved cast of characters, recorded so a later
change has to argue with them rather than quietly undo them.

- The homepage settings line names a count, `3 characters`, never the
  characters themselves. That line is a row of two-or-three-word popovers
  built specifically to stay one row regardless of how many pictures Doodle
  can draw; a cast of names would grow with every character added and break
  the row it sits in. Opening the popover still lists every name, with a
  checkbox each, so nothing is hidden — only the closed line stays short.
- A person is always drawn at full facial fidelity, with no setting to turn
  it down. Whenever any character in a scene is a person, the prompt exempts
  their head from the reader's line profile, so a toddler sheet's few, large,
  simple shapes still leave a face carrying as much fine line work as it
  takes to be recognisably them. A face that is not recognisable has failed
  at the one job it had, at any age level.
- Every picture Doodle makes reaches the badge machinery the same way: it
  becomes `quick_processed`, and the badge strip looks up (or builds) its own
  fit from whatever `quick_processed` currently is. A newly drawn character's
  portrait, a redraw, a refinement and an earlier version picked back up from
  the version strip all pass through that one door; nothing sets the badge
  preview directly, so nothing can leave it pointing at a picture no longer
  on screen.
- Unlike `Saved doodles (n)` in the corner, the characters popover is not
  hidden until there is something to show. Copying that rule here once left
  no control anywhere on a clean install that reached the characters screen,
  so a parent could never add their first character. It renders from the
  first run, inviting the parent to add someone, and is hidden only when the
  active drawing service declares it cannot look at a reference picture at
  all — in which case nothing behind the control could work regardless of
  what is saved.
- A doodle records which characters it was actually drawn with, on the
  artwork's own metadata, rather than the badge redraw reading whoever
  happens to be ticked when that button is pressed. Ticking someone after a
  picture is drawn — a sample, or an ordinary idea drawn with no cast — must
  never put them into a redraw of a picture that never had them.
- Two characters sharing a name is allowed by design — a girl and her teddy
  may both be called Ida — so saving one does not ask for confirmation or
  block the save. It does say so afterwards, plainly, because six identical
  entries from one accident is a different problem from two deliberate
  ones, and only the parent can tell the two apart.

## Paid controls cannot fire twice from one press

Every button that spends a generation sets a session-state flag before it
calls out and clears it in a `finally`, whatever the call's own name for the
flag (`busy_add_character`, `busy_redraw_<id>`, and so on). Streamlit can
queue a click made while that same control's previous press is still
blocked in the call, and replay it the moment the call returns; without the
flag, a parent who pressed a silent-looking button a second time paid for a
second picture, and once for a second saved character. The flag is checked
before the call starts and always released afterwards, success or failure,
so a failed call leaves its button pressable again rather than wedged shut
for the rest of the session. Every such button also names what it is doing
while it runs, in `st.spinner`, because a button with no visible effect is
indistinguishable from a broken one and invites exactly the second press
this guard exists to survive.

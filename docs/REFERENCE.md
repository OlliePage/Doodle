# Doodle reference

This is the technical companion to the [main README](../README.md). It covers
how Doodle is put together, the exact print geometry, provider details, local
data and the test suite.

Doodle keeps two jobs separate:

- The image model invents the drawing.
- The layout engine controls the PDF page, circles, margins, spacing and
  captions in millimetres.

AI artwork is probabilistic: the same words can produce a different
illustration. Print geometry remains deterministic.

## What is included

- Minimal Doodle homepage
- AI generation through Google Gemini, OpenAI or Recraft
- Three original offline demo drawings
- PNG, JPG and WebP upload
- Strict black-and-white conversion
- Adjustable threshold, speck removal, whitespace crop and line thickening
- A4 portrait or landscape colouring pages
- A4 sheets of repeated circular designs
- Separate finished, paper-cut and safe-area badge diameters
- Custom-size PDF pages
- Optional captions added as proper PDF text
- PDF preview and download
- A local history of every doodle made, with favourites marked by a heart
- A picture dragged anywhere onto the page, which drops into the prompt bar
  and is drawn from
- Saved characters — people, toys or anything else recognisable — kept on this
  computer from a reference photograph
- Any picture drawn with your saved characters in it, in their likeness
- Photos of a person checked before anything is drawn, with a verdict on each
- Character sheets for every person: their head from four sides and with six
  expressions, which every later picture is drawn from
- A lifelike pencil style, shaded and finished, beside the colouring styles
- A free 58 mm badge preview beneath every finished doodle, with a redraw
  composed for the circle
- HEIC/HEIF photo upload for a character's reference photos, via `pillow-heif`,
  since an iPhone saves photos in a format Pillow cannot open on its own
- Printer calibration with optional horizontal and vertical compensation
- Automated tests for geometry and PDF page boxes

## Starting from a terminal

The double-click launchers in the main README cover most uses. From a
terminal on macOS, get into the Doodle folder first — type `cd `, drag the
folder into the Terminal window, press Return — then run:

```bash
make doodle
```

That is the whole startup sequence in one command. It pulls new code when the
checkout is clean and on `main` and leaves it alone otherwise, creates the
private `.venv` and installs anything missing, says which drawing services
have a key, stops an app left running on port 8501 after asking, and opens
Doodle.

Stopping an old app matters more than it sounds. Streamlit re-reads `app.py`
on every click but keeps the files it imported at startup, so an app left
running through an update calls new code from old modules and fails on
functions that are sitting right there in the file.

Two more targets: `make check` runs every check and reports without
launching, and `make stop` stops an app running in a terminal you have since
closed.

Fully manual start:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

## The homepage

The homepage contains no settings, menus or explanation. It presents only the
Doodle wordmark and one prompt bar. Enter a picture idea and press Return;
Doodle opens the working studio with the idea carried into the generation
form. Use **New doodle** in the studio to return to the clean homepage.

### Dropping a picture on it

Drag a photograph anywhere over the page and Doodle offers to take it, the
way Google Search does. Let go and the picture appears as a small thumbnail
inside the prompt bar, with a cross beside it to take it back out.

![Doodle offering to take a dragged picture](../samples/drop-a-picture-dragging.png)

What happens next is decided by the settings already under the bar — how many
pictures, who they are for, which style, who else is in them. The picture is
the thing to draw; anything you type is the scene it goes into. Drop a
photograph of a teddy and type *riding a rocket to the moon*, and you get
that teddy, bald ear and all, in a rocket.

![The dropped picture sitting in the prompt bar](../samples/drop-a-picture-in-the-bar.png)

Drop one and type nothing, and Doodle draws the picture itself as a colouring
page. It asks the drawing service to describe what is in the photograph
first, so the waiting screen has something to show you and several
alternatives are several readings of the same thing rather than four copies.

A dropped picture takes one of the drawing service's reference places, so the
number of saved characters you can tick alongside it drops by one while it is
attached. Pressing **New doodle** forgets it.

Desktop and mobile visual previews are included in the `samples/` folder.

## AI generation

Doodle can draw with any of three providers. The first time you enter an idea
it opens a connection screen with a link to the right page for creating a
key, so you never have to hunt for it.

| Provider | Environment variable | Where to get a key |
|---|---|---|
| Google Gemini | `GEMINI_API_KEY` | https://aistudio.google.com/apikey |
| OpenAI | `OPENAI_API_KEY` | https://platform.openai.com/settings/organization/api-keys |
| Recraft | `RECRAFT_API_TOKEN` | https://app.recraft.ai/profile/api |

Google Gemini has a free allowance, so it is the cheapest way to start.
OpenAI and Recraft both require billing before they will generate anything.

A key can come from three places, checked in this order: one typed into the
current session, then the environment variable above, then a key you asked
Doodle to remember. Remembered keys are written to `~/.doodle/credentials.json`
with owner-only file permissions. They are never written into artwork, PDFs
or the saved-doodle library. Demo and upload modes need no key at all.

You can also set a key before launch:

```bash
export GEMINI_API_KEY="your-key-here"
./run.command
```

### Alternatives

When you ask for more than one alternative, Doodle first asks the provider's
text model to plan that many different scenes, varying the moment in the
story, the camera framing, the setting and the mood. It is told who has been
ticked and what any dropped picture shows, so it writes about them rather than
making somebody up. Recraft has no text
model, so it falls back to Doodle's own variation rules. Either way the
drawing style, age profile and composition rules stay identical between
alternatives, so what differs is the interpretation rather than the drawing
conventions. The studio shows the plan under **How the alternatives differ**.

### Scenes that make sense

Before any scene is drawn, the text model works it out: the place seen from
above, the action followed through to where it ends up, and where to look at it
from. The artist gets the result as a few plain sentences under the idea, with
the characters' expressions. This happens for every scene, on the homepage, in
the studio and for a badge, with or without saved characters, and one request
covers a whole batch. `stage_scenes` in `variations.py` holds the wording, and
nothing in it is about a particular kind of scene. The plan is kept with the
picture as `layout`. A picture dropped without any words is drawn as it is. If
the text model cannot answer, or the provider is Recraft, which has none, the
scene is drawn from the idea alone.

### People, from photos to character sheets

**Checking the photos.** Add up to six photos of somebody. On a Mac, Doodle
finds every face with the Vision framework built into macOS, on the computer
itself and free of charge, and marks each photo *Great*, *Usable* or *Won't
help*, with the reason: too small, blurred, too dark, cut off, or turned
away. What it shows is the close-up it will draw from. If several people are
in a photo you say which one is meant. The set then gets one answer: whether
it is enough, and which angle would help most next. The best set is one from
the front, one with the head turned to the side, and one laughing.

Sunglasses, a hand, food or face paint can measure as a perfect face, so the
close-ups also go to the text model, which says what is in the way of each. It
usually notices a photo of somebody else in the set too. If that look fails, the
screen says it was not done. A busy background does not matter, because only the
face is cut out and used.

**The photos or the drawing?** When a drawing does not look like somebody, one
of the two is at fault, and Doodle says which. At least one *Great* photo from
the front means the photos are good enough, so correct the drawing or draw it
again. Otherwise the photos are the weak point, and it says what to add. This
shows while you look over the sheets, on the person's card, and under a finished
picture in **Doesn't look like them?**

The rules live in `photo_check.py` and the face finder in `faces.py`. On
Windows and Linux there is no built-in finder, so a text model is asked where
the face is and the photos get no verdicts.

**Drawing the sheets.** From the close-ups Doodle draws two pencil sheets,
the way a games studio does before building a character: the head from four
sides, then six expressions. You see them beside the photo before anything is
saved. If something is wrong, say so in the box ("her chin is smaller") and
the sheets are drawn again with that put right. The portraits to choose from
are traced from the heads on the expression sheet. This costs two generations
plus one for each portrait offered.

They are saved in the character's folder as `angles.png` and
`expressions.png`. Scenes, badges and changes attach them, with close-ups in
whatever room the provider leaves. Google takes four pictures, so with
several people in the scene each gets a sheet first and extras share the
rest. Anybody saved before sheets existed has a **Draw their character
sheets** button on the characters screen.

**Colouring pages of real people are traced.** Asked for outlines straight away,
the image model draws a rounder, more ordinary face. So a page with somebody
who has sheets is drawn in pencil first and then traced, with their sheet beside
it to check the face against. That is two generations a page and two to
three minutes. A pair is traced twice from one pencil drawing. The tracing is done at a
larger size where the provider has one, because a face in a scene is small and
its fine lines would run together. A traced page also skips the clean-up to pure
black and white, which turns pale lines solid black and fills in the eyes. Only
the paper is whitened.

Toys, pets and anything else have no sheets. They are drawn from the portrait,
straight to outlines, as before.

**One of each.** No picture shows the same character twice, and anybody
invented to fill a scene is told to look like somebody else. The exception is
an idea that asks for it: twins, copies, or a reflection in a mirror.

### Lifelike pencil

This style asks for a finished, shaded graphite drawing instead of a colouring
page. Shading does not survive the usual clean-up to pure black and white, so
a pencil picture gets its own: grey, with the paper lifted to white. The style
is stored with the picture, so reopening it from History, changing it or
turning it into a badge keeps the pencil whatever the homepage is set to by
then. The age setting, the grown-up pairing and **Colour it in for me** do not
apply and are not offered. It always draws at high quality and takes about a
minute.

### Changing a picture

Beneath any generated picture is a **Make a change** box. Describe what you
want different — "give the dinosaur a party hat", "move the fire engine away
from the edge" — and Doodle changes that picture rather than drawing a new
one from your original words.

Every version is kept in a strip beneath the picture, captioned with what you
asked for. Going back to an earlier version does not delete the ones after
it, so exploring an idea and changing your mind costs nothing but the drawing
itself.

Two things to expect. The whole picture is redrawn each time, so parts you
did not ask about may shift a little; this is how all three providers work
without a brush mask, and is not a fault. And each change costs one image
generation, so the version count is shown beside the box.

Refining works on generated pictures. Uploaded and demo artwork can be laid
out and printed but not changed, because Doodle does not know which model
drew them.

## Badge dimensions

A nominal 58 mm badge can involve three distinct measurements:

- **Finished face:** the visible front of the completed badge.
- **Paper cut diameter:** the disc cut from the printed sheet. Some presses
  require extra paper to wrap around the shell.
- **Safe artwork diameter:** the central area in which faces, eyes and text
  should remain.

Do not assume the paper cut is 58 mm. Use the template supplied with the
badge press.

With a 58 mm cut, 10 mm A4 margins and 5 mm gaps, the default grid holds
twelve circles: three columns by four rows.

The circle sheet shows a live preview of one badge with all three diameters
drawn: a solid line where the paper is cut, a dashed line for the visible
face, and a dotted line for the safe area. It appears as soon as you change a
setting, before any PDF is built.

By default the whole picture is fitted inside the safe circle, so nothing is
cut off. This makes the artwork about 71 per cent of the safe diameter,
because a square that fits inside a circle is narrower than the circle
itself. Choose **Fill the circle** if you would rather the picture were
larger and accept losing its corners.

## Printing at scale

1. Download the PDF rather than printing the browser preview.
2. Choose **Actual size** or **100%** in the print dialogue.
3. Disable **Fit**, **Shrink oversized pages** and **Scale to printable
   area**.
4. Print one calibration page and measure it before making a batch.

For example, a 100 mm line that prints as 98.6 mm needs this correction:

```text
100 / 98.6 = 1.0142, or 101.42%
```

Doodle can store separate horizontal and vertical corrections.

## Local data

By default, saved doodles, saved characters and calibration settings live
at:

```text
~/.doodle
```

Override the location with:

```bash
export DOODLE_DATA_DIR="/your/chosen/folder"
```

For compatibility, an existing `~/.colouring_factory` library is retained
when no `~/.doodle` folder exists.

## Run the tests

```bash
make test
```

Or by hand:

```bash
source .venv/bin/activate
pip install -r requirements-dev.txt
pytest
```

The tests cover, among other things:

- A4 PDF MediaBox dimensions
- exact custom PDF dimensions
- 58 mm circle-grid capacity
- printer-compensation mathematics
- binary black-and-white output
- all three main application layout branches

## Repository structure

```text
app.py                         Doodle interface
colouring_factory/
  badge_preview.py            One badge rendered with its three boundaries
  calibration.py              Printer compensation
  credentials.py              Provider keys stored on this computer
  demo.py                     Built-in artwork catalogue
  faces.py                    Finding faces with macOS Vision
  generators.py               AI image providers
  guidance.py                 What each failure means and how to fix it
  history.py                  The chain of versions behind a refined picture
  image_processing.py         Black-and-white clean-up
  layouts.py                  Millimetre geometry and grids
  models.py                   Typed configuration objects
  pdf_export.py               PDF creation
  photo_check.py              Whether a photo will make a likeness
  preview.py                  PDF-to-PNG preview
  prompts.py                  Colouring-art prompt factory
  providers.py                The image providers Doodle can use
  sheets.py                   Cutting single heads from a character sheet
  storage.py                  Saved doodles and settings
  variations.py               Turning one idea into distinct scenes, and working
                              out how each one fits together
assets/                       Original demo line art
docs/screenshots/             Images used by the main README
samples/                      Ready-made outputs
scripts/                      Sample-generation utility
tests/                        Geometry, export and smoke tests
```

## MVP boundaries

- Generated artwork is raster PNG rather than editable vector SVG.
- A free-form image model may alter a recurring character between
  generations. Character sheets make this much rarer for people, not
  impossible.
- Doodle cannot score a likeness. Four text models were tried and could not
  tell a good portrait from a poor one, so a person decides.
- Anatomical and complexity scoring is not automated; you choose the
  acceptable picture visually. Nor does Doodle check that a finished scene
  makes sense: planning makes a muddle much rarer, not impossible.
- Calibration corrects generated content dimensions but cannot remove a
  printer's hard non-printable margins.

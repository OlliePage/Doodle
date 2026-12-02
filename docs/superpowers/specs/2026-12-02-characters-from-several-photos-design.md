# Characters from several good photos

Ollie, 2 December 2026: "rearchitect it so that we can upload photos that are of a
good size (and maybe even two or three photos to get a better representation)".

## Why

A character is drawn from one photo, and everything later copies the face from
the portrait made from it. All three saved characters' photos are small: 480×640
for Aria and Naomi, 640×600 for Ollie. Naomi's face is about 80 pixels wide.
Doodle never shrank them, because its limit is 1,536 pixels on the long side. They
arrived that size, most likely from the phone's photo picker or a messaging app
[ASSUMPTION]. One small photo gives the portrait little to copy, and one angle or
one expression stands in for the whole person.

## What changes

1. **Up to three photos per character.** The add form's uploader takes one to
   three files. The portrait is drawn with all of them attached, and the request
   says they are the same person from different angles, so the drawing combines
   them. The appearance description is drafted from all of them too.
2. **Size check on upload.** A photo under 1,000 pixels on its long side gets a
   plain warning, before anything is drawn, showing its size and saying that a
   full-size original gives a better likeness. It is a warning only; you can go
   ahead anyway.
3. **Size limit unchanged.** `MAX_PHOTO_EDGE_PX` stays at 1,536, which is
   already more than double the current photos. Raising it waits until OpenAI's
   image-input limits show that a larger photo would actually be used.
4. **Storage.** The first photo stays `photo.png`, and the second and third
   are saved beside it as `photo-2.png` and `photo-3.png`. Existing characters,
   and everything that reads `photo.png`, keep working without a migration.
5. **Edit panel.** "Change their photos" replaces the set (one to three), then
   offers "Redraw their portrait" as it does today. This is also how you would
   give Aria, Naomi and Ollie their full-size photos.
6. **Scenes are unchanged.** A scene still sends one portrait per character. The
   31 August test found that two pictures of the same face get averaged, and a
   second picture per person would halve how many characters fit in one scene.
   Several photos help where they are combined into one deliberate drawing, which
   is the portrait.

## Out of scope here

These are covered by the questions in the Claude doc "Doodle characters: making
them look like the real person":

- automatic face cropping
- whether the portrait stays a caricature or becomes a faithful likeness sheet
- picking from several portraits
- the structured description box

## Risks

- Three full-size photos make the portrait request bigger and slower. It is one
  request per character, made rarely, so this is acceptable.
- A model handed three photos taken years apart may combine two ages. The upload
  help text asks for recent photos.

# Plan: draw a character's portrait from a close-up of their face

Ollie, 2 December 2026, choosing from the questions in the Claude doc "Doodle
characters: making them look like the real person". In the saved photos, the face
fills a small part of the frame: Naomi's is about 80 pixels wide in a 480-pixel
photo. The drawing model sees the whole frame at once, so it gets few pixels of
the one thing it must copy.

No face-detection library is installed, so the head is found by the vision model
that already describes the photos. That is one extra short text call when photos
are chosen.

Executed inline, because the steps share the characters screen in `app.py`.

- [x] `appearance.locate_face(photo, provider_id, api_key)` asks for the head's
  box, hair included, as fractions of the picture in JSON. It returns `None` for
  anything it cannot read, and never raises for an unreadable answer.
- [x] `photos.face_close_up(photo, box, room)` cuts a square head-and-shoulders
  crop centred on the head. `room` is 0.75, 1 or 1.4 for Tighter, As found and
  Looser. It is clamped inside the picture, cut from the full-size original
  before any shrinking, and saved as PNG up to 1024 pixels.
- [x] Storage: each character can have `face.png`. It is saved with the
  character, loaded for redraws, and removed when their photos are changed, then
  replaced by the new photos' close-up.
- [x] The portrait prompt takes `close_up=True`. The first attached picture is a
  close-up of the face, which the drawing uses for facial detail. Hair, build
  and colouring come from the full photographs.
- [x] Add form: the head is found on the first photo at the same moment the
  description is drafted. A small preview of the close-up appears with a "Face
  close-up" control: Tighter, As found, Looser, Don't use. If the head is not
  found, there is no control and the drawing uses the photos alone, as today.
- [x] Change their photos: the same control under the new photos, saved with
  them.
- [x] Tests for each step, then the full suite.

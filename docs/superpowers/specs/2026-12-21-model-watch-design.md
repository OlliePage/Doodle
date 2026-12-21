# Knowing when a model is going, or has gone

Agreed with Ollie on 21 December 2026, after OpenAI withdrew the text model
Doodle used on 11 December and nothing said so. The same day's check found that
`gpt-image-2`, which draws his pictures, ends on 10 February 2027.

## What it does

**Warns early.** On the homepage, at most once a day, Doodle asks OpenAI when
each of the models it uses will be shut down (the `shutdown_date` in its model
list). A drawing model with an end date is named there, with the date, the days
left and a button for each of the two newest drawing models with no end date.
The replacements come from the provider's own list, so a model released after
this version of Doodle can be offered without a code change.

**Stops hiding failures.** Every quiet fallback (plain title, built-in words,
standard variations, missing pictures, unread photographs) records what was done
instead and why. The screen that shows the result says so. The last hundred stay
in `problems.json` and are listed in Doodle Studio's sidebar. Keys are removed
from anything recorded.

**Keeps writing.** Each provider can name backup text models. If the first has
gone, the next one answers the same request, and the homepage says so until it
is dismissed.

**Asks before changing the drawing model.** A different one changes how pictures
look and what they cost.

## Approaches considered

- *A scheduled job with a Mac notification.* Reaches him when Doodle is shut, at
  the cost of something running all the time. OpenAI gives at least three months'
  notice for drawing models, and a withdrawn model matters only when Doodle is
  open. Not chosen.
- *Read OpenAI's deprecations web page.* Names each replacement, but breaks when
  the page changes. The model list carries the same date as data.
- *Check in the app when it opens.* Chosen.

## Limits

- Google and Recraft publish no end dates in their model lists, so for them
  Doodle can only report a model once it has failed.
- If the check cannot be made, the last saved answer is used and the date of
  that check is shown in Doodle Studio.

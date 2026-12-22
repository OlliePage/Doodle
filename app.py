"""Doodle. Start it with `make doodle`.

Streamlit runs this file again on every click: it sets the page up, then shows
the current screen. Each screen is a file of its own in `interface/`.
"""

from interface.navigation import sync_navigation
from interface.page import set_up_page
from interface.screens import show_current_screen
from interface.session import initialise_state, open_finished_artwork_in_studio

set_up_page()
initialise_state()
open_finished_artwork_in_studio()
sync_navigation()
show_current_screen()

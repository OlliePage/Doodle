"""One file for each outside service, and nothing about any of them elsewhere.

Each has `LABEL`, `draw` and `change`, which return a picture and what to record
about it, and `check_key`. OpenAI and Google can also `write` and `list_models`.
"""

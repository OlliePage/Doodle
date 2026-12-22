"""Choosing, adding and retiring the models Doodle draws with."""

from __future__ import annotations

from datetime import date

import streamlit as st

from colouring_factory import generators, model_watch
from colouring_factory.generators import GeneratorError
from colouring_factory.providers import PROVIDERS, get_provider, provider_id_from_label
from colouring_factory.storage import change_settings, load_settings, save_settings
from interface.problems import in_words
from interface.services import (
    active_provider_id,
    model_for,
    models_for,
    provider_key,
    service_in_use,
    set_active_provider,
)


def _add_model(provider_id: str, name: str) -> None:
    name = name.strip()
    if not name:
        return
    settings = load_settings()
    added = [str(item) for item in settings.get(f"{provider_id}_added_models", [])]
    if name not in get_provider(provider_id).models and name not in added:
        added.append(name)
    settings[f"{provider_id}_added_models"] = added
    settings[f"{provider_id}_model"] = name
    save_settings(settings)
    # The home page's model menu keeps its own value between reruns; dropping
    # it lets the menu pick up the model just added instead.
    st.session_state.pop(f"home_model_{provider_id}", None)


def _add_typed_model(provider_id: str) -> None:
    _add_model(provider_id, str(st.session_state.get("new_model_name", "")))
    # Clearing a widget's value is allowed here, in its own callback, and
    # refused anywhere after the widget has been drawn.
    st.session_state.new_model_name = ""


def _remove_added_model(provider_id: str, name: str) -> None:
    settings = load_settings()
    settings[f"{provider_id}_added_models"] = [
        str(item)
        for item in settings.get(f"{provider_id}_added_models", [])
        if str(item) != name
    ]
    if settings.get(f"{provider_id}_model") == name:
        settings[f"{provider_id}_model"] = get_provider(provider_id).default_model
    save_settings(settings)
    st.session_state.pop(f"home_model_{provider_id}", None)


def _choose_home_provider() -> None:
    set_active_provider(provider_id_from_label(st.session_state.home_provider))


def _choose_home_model(provider_id: str) -> None:
    change_settings(
        {f"{provider_id}_model": st.session_state[f"home_model_{provider_id}"]}
    )


def render_home_model_picker() -> None:
    """The image model, named on the homepage's own line of settings.

    Providers retire models every few months, and the only place to see or
    change the model used to be the Studio sidebar, which this page hides.
    """

    provider_id = active_provider_id()
    spec = get_provider(provider_id)
    settings = load_settings()
    models = models_for(provider_id, spec, settings)
    model = model_for(provider_id, spec, settings)
    api_key, _source = provider_key(provider_id)
    with st.popover(model, type="tertiary", icon=":material/brush:"):
        st.selectbox(
            "Image provider",
            [item.label for item in PROVIDERS.values()],
            index=list(PROVIDERS).index(provider_id),
            key="home_provider",
            on_change=_choose_home_provider,
        )
        st.selectbox(
            "Image model",
            models,
            index=models.index(model),
            key=f"home_model_{provider_id}",
            on_change=_choose_home_model,
            args=(provider_id,),
        )
        if not api_key:
            st.caption(
                f"{spec.label} is not connected yet. Open Doodle Studio to connect it."
            )
        render_model_manager(provider_id, spec, api_key, model, boxed=False)


def render_model_notice() -> None:
    """Say when a model Doodle uses is going, or has gone.

    Drawn last, because once a day it asks the provider first, and everything
    above is already on screen and usable by then.
    """

    provider_id, spec, api_key = service_in_use()
    if not api_key:
        return
    if st.session_state.models_checked != (provider_id, date.today()):
        st.session_state.models_checked = (provider_id, date.today())
        model_watch.refresh(provider_id, api_key)

    settings = load_settings()
    model = model_for(provider_id, spec, settings)
    drawing = model_watch.standing(provider_id, model)
    if drawing.gone or drawing.ends:
        if drawing.gone:
            said = (
                f"{spec.label} has withdrawn {model}, so Doodle cannot draw until "
                "you choose another model."
            )
        else:
            left = {0: "today", 1: "tomorrow"}.get(
                drawing.days_left, f"{drawing.days_left} days from now"
            )
            said = (
                f"{spec.label} will switch off {model}, which draws your pictures, "
                f"on {in_words(drawing.ends)}, {left}. Choose a newer one and "
                "Doodle will use it from your next picture."
            )
        st.warning(said, icon=":material/event_busy:")
        newer = model_watch.replacements(provider_id, model)
        for column, name in zip(st.columns(max(len(newer), 1)), newer):
            column.button(
                f"Draw with {name}",
                key=f"model_switch_{name}",
                on_click=_add_model,
                args=(provider_id, name),
                width="stretch",
            )

    writer = spec.text_model
    if not writer:
        return
    in_use = model_watch.text_model_in_use(spec)
    writing = model_watch.standing(provider_id, writer)
    if model_watch.standing(provider_id, in_use).gone:
        st.warning(
            f"{spec.label} has withdrawn every model Doodle writes with. Titles, word "
            "lists and descriptions will be plain until Doodle is updated.",
            icon=":material/event_busy:",
        )
    elif in_use != writer and settings.get("text_backup_noted") != in_use:
        st.info(
            f"{spec.label} has withdrawn {writer}, which wrote titles, word lists and "
            f"descriptions. Doodle now uses {in_use} for them.",
            icon=":material/swap_horiz:",
        )
        st.button(
            "Hide this message",
            key="model_text_noted",
            on_click=_note_text_backup,
            args=(in_use,),
        )
    elif writing.ends and not writing.gone:
        st.info(
            f"{spec.label} will switch off {writer}, which writes titles, word lists "
            f"and descriptions, on {in_words(writing.ends)}. Doodle will change to "
            f"{spec.text_backups[0]} by itself."
            if spec.text_backups
            else f"{spec.label} will switch off {writer}, which writes titles, word "
            f"lists and descriptions, on {in_words(writing.ends)}.",
            icon=":material/event_busy:",
        )


def _note_text_backup(model: str) -> None:
    change_settings({"text_backup_noted": model})


def _find_new_models(provider_id: str, api_key: str) -> None:
    st.session_state.model_lookup_error = ""
    st.session_state.found_models = []
    try:
        listed = generators.list_image_models(provider_id, api_key)
    except GeneratorError as exc:
        st.session_state.model_lookup_error = str(exc)
        return
    known = set(models_for(provider_id, get_provider(provider_id), load_settings()))
    st.session_state.found_models = [name for name in listed if name not in known]
    st.session_state.found_models_checked = True


def render_model_manager(
    provider_id: str, spec, api_key: str, model: str, *, boxed: bool = True
) -> None:
    """Bring in a model Doodle does not know about yet, without a code change."""

    settings = load_settings()
    added = [str(item) for item in settings.get(f"{provider_id}_added_models", [])]
    wrapper = st.expander("Use a newer model") if boxed else st.container()
    with wrapper:
        if not boxed:
            st.markdown("**Use a newer model**")
        st.caption(
            "Providers release new image models and retire old ones every few "
            "months. Add one by the name in its documentation and it becomes "
            "the model Doodle draws with."
        )
        st.link_button(
            f"Open {spec.label}'s model list",
            spec.docs_url,
            icon=":material/open_in_new:",
            width="stretch",
        )
        st.text_input("Model name", key="new_model_name", placeholder=model)
        st.button(
            "Add this model",
            key="add_model",
            width="stretch",
            on_click=_add_typed_model,
            args=(provider_id,),
        )
        if api_key and provider_id in {"openai", "google"}:
            st.button(
                f"Ask {spec.label} for new models",
                key="find_models",
                width="stretch",
                icon=":material/travel_explore:",
                on_click=_find_new_models,
                args=(provider_id, api_key),
            )
            if st.session_state.get("model_lookup_error"):
                st.error(st.session_state.model_lookup_error)
            found = st.session_state.get("found_models") or []
            for name in found:
                st.button(
                    f"Add {name}",
                    key=f"add_found_{name}",
                    width="stretch",
                    on_click=_add_model,
                    args=(provider_id, name),
                )
            if st.session_state.get("found_models_checked") and not found:
                st.caption("Doodle already lists every image model your key can use.")
        if model in added:
            st.button(
                f"Remove {model} from the list",
                key="remove_model",
                width="stretch",
                icon=":material/delete:",
                on_click=_remove_added_model,
                args=(provider_id, model),
            )

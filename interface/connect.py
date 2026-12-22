"""The screen that connects a drawing service."""

from __future__ import annotations

import streamlit as st

from colouring_factory import generators
from colouring_factory.credentials import (
    delete_provider_key,
    mask_key,
    save_provider_key,
)
from colouring_factory.generators import GeneratorError
from colouring_factory.providers import (
    DEFAULT_PROVIDER,
    PROVIDERS,
    get_provider,
    provider_id_from_label,
)
from colouring_factory.storage import data_root
from interface.navigation import render_nav_arrows
from interface.page import use_style
from interface.services import (
    active_provider_id,
    provider_connection_message,
    provider_key,
    set_active_provider,
)
from interface.top_bar import render_brand_home


def _continue_after_connection() -> None:
    destination = str(st.session_state.get("connect_return", "generate"))
    st.session_state.connection_error = None
    st.session_state.connect_replace = False
    if destination == "generate":
        st.session_state.quick_mode = "ai"
    st.session_state.screen = (
        destination
        if destination in {"generate", "studio", "result", "characters"}
        else "generate"
    )
    st.rerun()


def render_connect() -> None:
    use_style("connect")

    # The arrows' Back replaces this screen's own, which had to be told where
    # it had been reached from; the trail already knows.
    render_nav_arrows(where="connect")
    render_brand_home("connect", centred=True)

    st.markdown(
        '<div class="connection-title">Connect an image generator</div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div class="connection-subtitle">One key lets Doodle turn your description into a printable picture. You only do this once.</div>',
        unsafe_allow_html=True,
    )

    idea = str(st.session_state.get("generation_idea", "")).strip()
    if idea and st.session_state.get("connect_return") == "generate":
        st.markdown(
            '<div class="idea-waiting"><div class="idea-waiting__label">Your idea is waiting</div></div>',
            unsafe_allow_html=True,
        )
        st.write(idea)

    active_id = str(st.session_state.get("provider_choice") or active_provider_id())
    active_id = active_id if active_id in PROVIDERS else DEFAULT_PROVIDER
    labels = [spec.label for spec in PROVIDERS.values()]
    current_index = list(PROVIDERS).index(active_id)
    chosen_label = st.radio(
        "Choose a provider",
        labels,
        index=current_index,
        horizontal=True,
        help="You can switch provider later without changing your saved Doodles.",
    )
    provider_id = provider_id_from_label(chosen_label)
    st.session_state.provider_choice = provider_id
    spec = get_provider(provider_id)

    st.markdown(
        f'<div class="provider-note"><strong>{spec.label}</strong>{spec.description}<br><span class="small-muted">{spec.billing_note}</span></div>',
        unsafe_allow_html=True,
    )

    st.markdown(
        '<div class="step-label">Step 1 · Create a provider key</div>',
        unsafe_allow_html=True,
    )
    link_a, link_b = st.columns(2)
    with link_a:
        st.link_button(
            f"Open {spec.label} API keys",
            spec.key_url,
            width="stretch",
            icon=":material/open_in_new:",
        )
    with link_b:
        st.link_button(
            spec.billing_button_label,
            spec.billing_url,
            width="stretch",
            icon=":material/open_in_new:",
        )

    st.caption(spec.setup_hint)

    connection_error = st.session_state.get("connection_error")
    if connection_error and str(connection_error.get("provider", "")).lower() in {
        "",
        spec.label.lower(),
    }:
        st.error(str(connection_error.get("message", "The connection failed.")))
        code = str(connection_error.get("code", ""))
        if code == "billing":
            st.info(
                "The key may be valid, but the provider has no usable API balance or billing method."
            )
        elif code == "verification":
            st.info(
                "Finish the provider's account verification, then try the same key again."
            )

    existing_key, existing_source = provider_key(provider_id)
    replacing = bool(st.session_state.get("connect_replace"))

    if existing_key and not replacing:
        st.markdown(
            '<div class="step-label">Step 2 · Confirm the connection</div>',
            unsafe_allow_html=True,
        )
        st.success(
            f"{spec.label} is connected using {mask_key(existing_key)} ({existing_source})."
        )
        use_col, replace_col = st.columns(2)
        with use_col:
            if st.button(
                "Use this connection"
                if st.session_state.connect_return != "generate"
                else "Use this connection & draw",
                type="primary",
                width="stretch",
            ):
                set_active_provider(provider_id)
                _continue_after_connection()
        with replace_col:
            if st.button("Replace key", width="stretch"):
                st.session_state.connect_replace = True
                st.rerun()

        if existing_source != get_provider(provider_id).env_var:
            if st.button("Disconnect this provider", width="stretch"):
                session_keys = dict(st.session_state.get("session_provider_keys", {}))
                session_keys.pop(provider_id, None)
                st.session_state.session_provider_keys = session_keys
                delete_provider_key(provider_id)
                st.session_state.connect_replace = True
                st.session_state.connection_error = None
                st.rerun()
        else:
            st.caption(
                f"This key comes from the {spec.env_var} environment variable. Remove it in Terminal to disconnect it."
            )
    else:
        st.markdown(
            '<div class="step-label">Step 2 · Paste the key</div>',
            unsafe_allow_html=True,
        )
        with st.form(f"connect_{provider_id}", clear_on_submit=False):
            pasted_key = st.text_input(
                f"{spec.label} API key",
                type="password",
                placeholder=spec.key_placeholder,
                help="Doodle never writes this key into artwork, PDFs or the Git repository.",
            )
            remember_key = st.checkbox("Remember on this Mac", value=True)
            # The step number belongs to the heading above, not to the button.
            submit_label = (
                "Connect and draw"
                if st.session_state.connect_return == "generate"
                else "Connect"
            )
            connect_clicked = st.form_submit_button(
                submit_label,
                type="primary",
                width="stretch",
                icon=":material/link:",
            )

        with st.expander("Where is my key stored?"):
            st.caption(
                f"Doodle stores remembered keys only on this computer at {data_root() / 'credentials.json'}, "
                "with user-only file permissions. The file is outside the repository and excluded by Git."
            )

        if connect_clicked:
            key = pasted_key.strip()
            if not key:
                st.session_state.connection_error = {
                    "message": "Paste the API key you just created.",
                    "code": "missing_key",
                    "provider": spec.label,
                }
                st.rerun()
            try:
                with st.spinner(f"Checking {spec.label}…"):
                    check = generators.check_provider_connection(provider_id, key)
                credits = check.get("credits")
                if provider_id == "recraft" and credits is not None:
                    try:
                        credit_balance = float(credits)
                    except (TypeError, ValueError):
                        credit_balance = None
                    if credit_balance is not None and credit_balance <= 0:
                        raise GeneratorError(
                            "Recraft is connected, but the API-unit balance is zero.",
                            provider="Recraft",
                            code="billing",
                        )
            except GeneratorError as exc:
                st.session_state.connection_error = provider_connection_message(exc)
                st.rerun()

            session_keys = dict(st.session_state.get("session_provider_keys", {}))
            session_keys[provider_id] = key
            st.session_state.session_provider_keys = session_keys
            if remember_key:
                save_provider_key(provider_id, key)
            elif replacing:
                delete_provider_key(provider_id)
            set_active_provider(provider_id)
            st.session_state.connection_error = None
            _continue_after_connection()

    st.divider()
    if st.button("Try Doodle with a sample picture instead", width="stretch"):
        st.session_state.quick_mode = "demo"
        st.session_state.generation_nonce = 0
        st.session_state.screen = "generate"
        st.session_state.connection_error = None
        st.rerun()
    st.caption(
        "The sample tests the complete print flow, but it will not match the description you entered."
    )

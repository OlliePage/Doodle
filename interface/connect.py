"""The screen that connects a drawing service."""

from __future__ import annotations

import streamlit as st

from colouring_factory import generators
from colouring_factory.credentials import (
    delete_provider_key,
    mask_key,
    save_provider_key,
)
from colouring_factory.errors import GeneratorError
from colouring_factory.providers import (
    DEFAULT_PROVIDER,
    PROVIDERS,
    ProviderSpec,
    get_provider,
    provider_id_from_label,
)
from colouring_factory.storage import data_root
from interface.navigation import render_nav_arrows
from interface.page import use_style
from interface.services import (
    provider_connection_message,
    provider_key,
    set_active_provider,
)
from interface.top_bar import render_brand_home


def _continue_after_connection() -> None:
    destination = st.session_state.connect_return
    st.session_state.connection_error = None
    st.session_state.connect_replace = False
    if destination == "generate":
        st.session_state.quick_mode = "ai"
    st.session_state.screen = destination
    st.rerun()


def render_connect() -> None:
    use_style("connect")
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
    # Kept by storing it again: in Studio the idea belongs to a text box, and
    # Streamlit forgets what a box held once it has been off the screen a while.
    idea = st.session_state.generation_idea = st.session_state.generation_idea.strip()
    if idea and st.session_state.connect_return == "generate":
        st.markdown(
            '<div class="idea-waiting"><div class="idea-waiting__label">Your idea is waiting</div></div>',
            unsafe_allow_html=True,
        )
        st.write(idea)

    provider_id = _choose_provider()
    spec = get_provider(provider_id)
    _render_how_to_get_a_key(spec)
    _render_what_went_wrong(spec)

    key, source = provider_key(provider_id)
    if key and not st.session_state.connect_replace:
        _render_connected(provider_id, spec, key, source)
    else:
        _render_paste_a_key(provider_id, spec)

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


def _choose_provider() -> str:
    showing = st.session_state.provider_choice
    if showing not in PROVIDERS:
        showing = DEFAULT_PROVIDER
    chosen = st.radio(
        "Choose a provider",
        [spec.label for spec in PROVIDERS.values()],
        index=list(PROVIDERS).index(showing),
        horizontal=True,
        help="You can switch provider later without changing your saved Doodles.",
    )
    st.session_state.provider_choice = provider_id_from_label(chosen)
    return st.session_state.provider_choice


def _step(words: str) -> None:
    st.markdown(f'<div class="step-label">{words}</div>', unsafe_allow_html=True)


def _render_how_to_get_a_key(spec: ProviderSpec) -> None:
    st.markdown(
        f'<div class="provider-note"><strong>{spec.label}</strong>{spec.description}<br><span class="small-muted">{spec.billing_note}</span></div>',
        unsafe_allow_html=True,
    )
    _step("Step 1 · Create a provider key")
    keys_col, billing_col = st.columns(2)
    for column, label, url in (
        (keys_col, f"Open {spec.label} API keys", spec.key_url),
        (billing_col, spec.billing_button_label, spec.billing_url),
    ):
        column.link_button(label, url, width="stretch", icon=":material/open_in_new:")
    st.caption(spec.setup_hint)


def _render_what_went_wrong(spec: ProviderSpec) -> None:
    error = st.session_state.connection_error
    if not error or error["provider"].lower() != spec.label.lower():
        return
    st.error(error["message"])
    if error["code"] == "billing":
        st.info(
            "The key may be valid, but the provider has no usable API balance or billing method."
        )
    elif error["code"] == "verification":
        st.info(
            "Finish the provider's account verification, then try the same key again."
        )


def _render_connected(
    provider_id: str, spec: ProviderSpec, key: str, source: str
) -> None:
    _step("Step 2 · Confirm the connection")
    st.success(f"{spec.label} is connected using {mask_key(key)} ({source}).")
    use_col, replace_col = st.columns(2)
    with use_col:
        if st.button(
            "Use this connection & draw"
            if st.session_state.connect_return == "generate"
            else "Use this connection",
            type="primary",
            width="stretch",
        ):
            set_active_provider(provider_id)
            _continue_after_connection()
    with replace_col:
        if st.button("Replace key", width="stretch"):
            st.session_state.connect_replace = True
            st.rerun()

    if source == spec.env_var:
        st.caption(
            f"This key comes from the {spec.env_var} environment variable. Remove it in Terminal to disconnect it."
        )
    elif st.button("Disconnect this provider", width="stretch"):
        st.session_state.session_provider_keys.pop(provider_id, None)
        delete_provider_key(provider_id)
        st.session_state.connect_replace = True
        st.session_state.connection_error = None
        st.rerun()


def _render_paste_a_key(provider_id: str, spec: ProviderSpec) -> None:
    _step("Step 2 · Paste the key")
    with st.form(f"connect_{provider_id}", clear_on_submit=False):
        pasted = st.text_input(
            f"{spec.label} API key",
            type="password",
            placeholder=spec.key_placeholder,
            help="Doodle never writes this key into artwork, PDFs or the Git repository.",
        )
        remember = st.checkbox("Remember on this Mac", value=True)
        # The step number belongs to the heading above, not to the button.
        connect_clicked = st.form_submit_button(
            "Connect and draw"
            if st.session_state.connect_return == "generate"
            else "Connect",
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
        try:
            _connect(provider_id, spec, pasted.strip(), remember=remember)
        except GeneratorError as exc:
            st.session_state.connection_error = provider_connection_message(exc)
            st.rerun()
        _continue_after_connection()


def _connect(provider_id: str, spec: ProviderSpec, key: str, *, remember: bool) -> None:
    """Check the key with the service, and keep it only if it works."""

    if not key:
        raise GeneratorError(
            "Paste the API key you just created.",
            provider=spec.label,
            code="missing_key",
        )
    with st.spinner(f"Checking {spec.label}…"):
        check = generators.check_provider_connection(provider_id, key)
    # Recraft is the only one that says what is left in the account.
    if _is_spent(check.get("credits")):
        raise GeneratorError(
            f"{spec.label} is connected, but the API-unit balance is zero.",
            provider=spec.label,
            code="billing",
        )
    st.session_state.session_provider_keys[provider_id] = key
    if remember:
        save_provider_key(provider_id, key)
    elif st.session_state.connect_replace:
        delete_provider_key(provider_id)
    set_active_provider(provider_id)


def _is_spent(credits: object) -> bool:
    try:
        return float(credits) <= 0
    except (TypeError, ValueError):
        # Not told, or not in a number: the first drawing will say.
        return False

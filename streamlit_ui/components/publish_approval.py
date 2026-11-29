import streamlit as st


_PUBLISH_QUESTION = (
    "Your WordPress draft is ready. Would you like to publish it now?"
)


def render_publish_approval(
    *,
    thread_id: str,
    details: dict,
) -> dict[str, str] | None:
    st.subheader("WordPress publishing")
    st.markdown(f"**{_PUBLISH_QUESTION}**")
    st.write(f"**Title:** {details.get('title') or 'Untitled post'}")
    st.write(f"**Post ID:** {details.get('post_id') or 'Unavailable'}")
    status = details.get("status") or "unknown"
    st.write(f"**Status:** {status}")
    url = details.get("url")
    if isinstance(url, str) and url.startswith(("https://", "http://")):
        st.link_button("Open WordPress post", url)

    publish_error = details.get("publish_error")
    if publish_error:
        st.warning(publish_error)

    if status == "draft":
        if st.button("Publish Now", key=f"publish_now_{thread_id}"):
            return {"action": "publish"}
        if st.button("Keep as Draft", key=f"keep_draft_{thread_id}"):
            return {"action": "keep_as_draft"}
    elif status == "publish":
        st.info("WordPress reports that this post is already published.")
        if st.button("Continue", key=f"continue_published_{thread_id}"):
            return {"action": "publish"}
    else:
        st.warning(
            "The post status could not be confirmed. Publishing will check its "
            "current status before taking action."
        )
        if st.button("Retry Status Check", key=f"retry_publish_{thread_id}"):
            return {"action": "publish"}
        if st.button(
            "Continue Without Publishing",
            key=f"continue_unconfirmed_{thread_id}",
        ):
            return {"action": "keep_as_draft"}

    return None

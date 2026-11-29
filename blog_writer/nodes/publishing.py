import logging

from langgraph.types import interrupt

from blog_writer.integrations.wordpress_mcp import WordPressMCPClient
from blog_writer.state import State


_logger = logging.getLogger(__name__)
_PUBLISH_QUESTION = (
    "Your WordPress draft is ready. Would you like to publish it now?"
)


def human_publish_approval(state: State) -> dict:
    decision = interrupt(
        {
            "message": _PUBLISH_QUESTION,
            "title": state.get("wordpress_post_title") or state.get("topic", ""),
            "post_id": state.get("wordpress_post_id"),
            "status": state.get("wordpress_status") or "unknown",
            "url": state.get("wordpress_post_url"),
            "publish_error": state.get("publish_error", ""),
        }
    )
    if not isinstance(decision, dict) or decision.get("action") not in {
        "publish",
        "keep_as_draft",
    }:
        raise ValueError("Invalid WordPress publishing decision.")
    return {
        "publish_decision": decision["action"],
        "publish_error": "",
    }


def route_after_publish_approval(state: State) -> str:
    decision = state.get("publish_decision")
    if decision == "publish":
        return "wordpress_publish"
    if decision == "keep_as_draft":
        return "wordpress_verify_post"
    raise ValueError("A WordPress publishing decision is required.")


def route_after_publishing(state: State) -> str:
    if state.get("publish_error"):
        return "publish_approval"
    return "finish"


async def wordpress_verify_post_node(state: State) -> dict:
    post_id = state.get("wordpress_post_id")
    if not isinstance(post_id, int) or isinstance(post_id, bool) or post_id <= 0:
        return {
            "wordpress_status": "unknown",
            "publish_error": (
                "The WordPress post status could not be confirmed."
            ),
        }

    client = WordPressMCPClient()
    try:
        await client.connect()
        post = await client.get_post(post_id)
        if post.get("id") != post_id:
            return {
                "wordpress_status": "unknown",
                "publish_error": (
                    "The WordPress post status could not be confirmed."
                ),
            }
        status = post.get("status")
        if not isinstance(status, str) or not status:
            status = "unknown"
        return {
            "wordpress_status": status,
            "wordpress_post_url": post.get("link") or state.get("wordpress_post_url"),
            "publish_error": (
                ""
                if status == "draft"
                else "The post status differs from the requested draft status."
            ),
        }
    except Exception as exc:
        _logger.error(
            "WordPress post status check failed (%s).",
            type(exc).__name__,
        )
        return {
            "wordpress_status": "unknown",
            "publish_error": (
                "The WordPress post status could not be confirmed."
            ),
        }
    finally:
        try:
            await client.close()
        except Exception as exc:
            _logger.error(
                "WordPress client cleanup failed (%s).",
                type(exc).__name__,
            )


def _failure_state(state: State, *, status: str, url: str | None = None) -> dict:
    return {
        "wordpress_status": status,
        "wordpress_post_url": url or state.get("wordpress_post_url"),
        "publish_error": (
            "WordPress could not confirm that publishing completed. "
            "Check the post status before retrying."
        ),
    }


def _published_state(post: dict, state: State) -> dict:
    return {
        "wordpress_status": "publish",
        "wordpress_post_url": post.get("link"),
        "wordpress_post_id": post.get("id") or state.get("wordpress_post_id"),
        "publish_error": "",
    }


async def wordpress_publish_node(state: State) -> dict:
    post_id = state.get("wordpress_post_id")
    if not isinstance(post_id, int) or isinstance(post_id, bool) or post_id <= 0:
        return _failure_state(state, status="unknown")

    client = WordPressMCPClient()
    connected = False
    try:
        await client.connect()
        connected = True

        existing_post = await client.get_post(post_id)
        if existing_post.get("id") != post_id:
            return _failure_state(state, status="unknown")
        existing_status = existing_post.get("status")
        existing_url = existing_post.get("link") or state.get("wordpress_post_url")
        if existing_status == "publish":
            return _published_state(existing_post, state)
        if existing_status != "draft":
            _logger.warning(
                "WordPress post %s has non-draft status before publishing.",
                post_id,
            )
            return _failure_state(
                state,
                status=existing_status or "unknown",
                url=existing_url,
            )

        published_post = await client.publish_post(
            post_id,
            confirmed=True,
        )
        if (
            published_post.get("id") == post_id
            and published_post.get("status") == "publish"
        ):
            return _published_state(published_post, state)

        verified_post = await client.get_post(post_id)
        if (
            verified_post.get("id") == post_id
            and verified_post.get("status") == "publish"
        ):
            return _published_state(verified_post, state)
        return _failure_state(
            state,
            status=verified_post.get("status") or "unknown",
            url=verified_post.get("link") or existing_url,
        )
    except Exception as exc:
        _logger.error(
            "WordPress publishing attempt failed (%s).",
            type(exc).__name__,
        )
        if connected:
            try:
                current_post = await client.get_post(post_id)
            except Exception as status_exc:
                _logger.error(
                    "WordPress post status check failed (%s).",
                    type(status_exc).__name__,
                )
                return _failure_state(state, status="unknown")
            if (
                current_post.get("id") == post_id
                and current_post.get("status") == "publish"
            ):
                return _published_state(current_post, state)
            return _failure_state(
                state,
                status=current_post.get("status") or "unknown",
                url=current_post.get("link"),
            )
        return _failure_state(
            state,
            status="unknown",
        )
    finally:
        try:
            await client.close()
        except Exception as exc:
            _logger.error(
                "WordPress client cleanup failed (%s).",
                type(exc).__name__,
            )

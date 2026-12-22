"""Keeping data only as long as it is useful.

Three kinds of rows outlive their purpose if nothing removes them: the
assistant's prompt and answer excerpts (personal text kept for tracing a
recommendation, which nobody needs to read months later), spent or expired
one-time codes, and the bookkeeping rows behind rate limits and token
revocation once their windows have passed. The worker runs this once an
hour; `erase_user` runs it for one account the moment she asks for erasure.

What is never touched: the trace itself. An `ai_interactions` row keeps its
model version, prompt version, trace id and counts — section 06 requires
that — only the excerpts are blanked.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.audit import AiInteraction
from app.models.auth_token import RevokedToken
from app.models.conversation import AssistantConversation
from app.models.profession import ProfessionSkillMark
from app.models.rate_limit import AuthThrottle
from app.models.user import OtpChallenge


@dataclass(slots=True)
class Purged:
    ai_excerpts: int = 0
    otp_challenges: int = 0
    revoked_tokens: int = 0
    throttle_rows: int = 0
    conversations: int = 0


async def purge(session: AsyncSession, *, now: datetime | None = None) -> Purged:
    """One sweep. Flushes nothing on its own; the caller commits."""
    now = now or datetime.now(UTC)
    out = Purged()

    excerpt_cutoff = now - timedelta(days=max(1, settings.ai_trace_retention_days))
    result = await session.execute(
        update(AiInteraction)
        .where(
            AiInteraction.created_at < excerpt_cutoff,
            (AiInteraction.prompt_excerpt.is_not(None))
            | (AiInteraction.response_excerpt.is_not(None)),
        )
        .values(prompt_excerpt=None, response_excerpt=None)
    )
    out.ai_excerpts = result.rowcount or 0

    # Sensitive rows go sooner: health questions after the shorter window,
    # and any safety-filter row still holding text (written before the filter
    # stored only a category) at once. Idempotent; the trace stays (I-16).
    sensitive_cutoff = now - timedelta(days=max(1, settings.ai_sensitive_trace_retention_days))
    result = await session.execute(
        update(AiInteraction)
        .where(
            AiInteraction.feature == "assistant_health",
            AiInteraction.created_at < sensitive_cutoff,
            (AiInteraction.prompt_excerpt.is_not(None))
            | (AiInteraction.response_excerpt.is_not(None)),
        )
        .values(prompt_excerpt=None, response_excerpt=None)
    )
    out.ai_excerpts += result.rowcount or 0
    result = await session.execute(
        update(AiInteraction)
        .where(
            (AiInteraction.prompt_version == "safety-filter")
            # The Coach once labelled its guardrail rows "coach-fallback".
            | (
                (AiInteraction.model_version == "guardrail")
                & (AiInteraction.prompt_version == "coach-fallback")
            ),
            AiInteraction.prompt_excerpt.is_not(None),
            AiInteraction.prompt_excerpt.not_like("[safety:%"),
        )
        .values(prompt_excerpt=None)
    )
    out.ai_excerpts += result.rowcount or 0

    otp_cutoff = now - timedelta(hours=max(1, settings.otp_retention_hours))
    result = await session.execute(delete(OtpChallenge).where(OtpChallenge.created_at < otp_cutoff))
    out.otp_challenges = result.rowcount or 0

    result = await session.execute(delete(RevokedToken).where(RevokedToken.expires_at < now))
    out.revoked_tokens = result.rowcount or 0

    result = await session.execute(delete(AuthThrottle).where(AuthThrottle.expires_at < now))
    out.throttle_rows = result.rowcount or 0

    # Saved conversations she has not opened or added to for a year (by
    # default) go entirely: the list is for coming back to, not an archive.
    chat_cutoff = now - timedelta(days=max(1, settings.assistant_chat_retention_days))
    result = await session.execute(
        delete(AssistantConversation).where(AssistantConversation.updated_at < chat_cutoff)
    )
    out.conversations = result.rowcount or 0
    return out


async def erase_user(
    session: AsyncSession, user_id: uuid.UUID, identifiers: list[str] | None = None
) -> None:
    """What erasure removes beyond the account row: the text of her
    conversations with the assistant — the trace excerpts and the saved
    conversation list — her marks on profession skills, and any one-time codes
    addressed to her. The traces stay, blank; the aggregate figures stay,
    anonymous."""
    # The list would go with the account row (ON DELETE CASCADE); removed here
    # as well so erasure does not depend on how the row itself is retired.
    await session.execute(
        delete(AssistantConversation).where(AssistantConversation.user_id == user_id)
    )
    await session.execute(delete(ProfessionSkillMark).where(ProfessionSkillMark.user_id == user_id))
    await session.execute(
        update(AiInteraction)
        .where(AiInteraction.user_id == user_id)
        .values(prompt_excerpt=None, response_excerpt=None)
    )
    clean = [value for value in (identifiers or []) if value]
    if clean:
        await session.execute(delete(OtpChallenge).where(OtpChallenge.identifier.in_(clean)))

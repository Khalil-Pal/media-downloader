from __future__ import annotations

import asyncio
import logging
from html import escape

from aiogram import Bot, Router
from aiogram.filters import Command, CommandObject
from aiogram.types import Message

from config.settings import settings
from services import db
from services.payments import PURCHASABLE_PLANS
from services.user_store import get_all_user_ids, user_count

logger = logging.getLogger(__name__)
router = Router(name="admin")


def _is_admin(user_id: int) -> bool:
    return bool(settings.admin_id) and user_id == settings.admin_id


@router.message(Command("grantplan"))
async def cmd_grant_plan(message: Message, command: CommandObject) -> None:
    sender = message.from_user
    if sender is None or not _is_admin(sender.id):
        return

    parts = (command.args or "").split()
    replace_active = len(parts) == 3 and parts[2] == "--replace"
    if len(parts) != 2 and not replace_active:
        plan_keys = ", ".join(PURCHASABLE_PLANS)
        await message.answer(
            f"Usage: /grantplan <user_id> <plan> [--replace]\n\nPlans: {plan_keys}",
            parse_mode=None,
        )
        return

    raw_id, plan_key = parts[:2]
    valid_id = raw_id.isascii() and raw_id.isdecimal() and len(raw_id) <= 19
    if not valid_id or not 0 < int(raw_id) < 2 ** 63:
        await message.answer("Enter a valid numeric Telegram user ID.", parse_mode=None)
        return
    user_id = int(raw_id)
    plan = PURCHASABLE_PLANS.get(plan_key)
    if plan is None:
        await message.answer("Unknown paid plan. Use /grantplan to see plan keys.", parse_mode=None)
        return

    try:
        grant = await db.grant_user_plan(user_id, plan, sender.id, replace_active=replace_active)
    except db.PlanGrantError as exc:
        await message.answer(str(exc), parse_mode=None)
        return

    expiry = grant["expires_at"].strftime("%Y-%m-%d %H:%M UTC")
    await message.answer(
        f"Granted {plan.name} to {user_id} until {expiry}. Grant #{grant['id']}.",
        parse_mode=None,
    )


@router.message(Command("users"))
async def cmd_users(message: Message) -> None:
    if not _is_admin(message.from_user.id):
        return
    total = await user_count()
    await message.answer(
        "<b>User Statistics</b>\n\n"
        "Total registered users: <b>" + str(total) + "</b>"
    )


@router.message(Command("broadcast"))
async def cmd_broadcast(message: Message, bot: Bot) -> None:
    if not _is_admin(message.from_user.id):
        return
    text = message.text or ""
    parts = text.split(maxsplit=1)
    if len(parts) < 2 or not parts[1].strip():
        total = await user_count()
        await message.answer(
            "<b>Broadcast Usage</b>\n\n"
            "<code>/broadcast Your message here</code>\n\n"
            "Sends to all registered users.\n"
            "Current users: <b>" + str(total) + "</b>"
        )
        return
    broadcast_text = parts[1].strip()
    user_ids = await get_all_user_ids()
    recipients = [uid for uid in user_ids if uid != settings.admin_id]
    skipped_admin = len(user_ids) - len(recipients)
    if not recipients:
        await message.answer("No users to broadcast to yet.")
        return
    status = await message.answer(
        "Broadcasting to <b>" + str(len(recipients)) + "</b> users..."
    )
    sent = 0
    failed_users: list[tuple[int, str]] = []
    for uid in recipients:
        try:
            await bot.send_message(uid, broadcast_text, parse_mode=None)
            sent += 1
        except Exception as exc:
            failed_users.append((uid, exc.__class__.__name__))
            logger.warning("Broadcast failed for user %s: %s", uid, exc)
        await asyncio.sleep(0.05)
    failed_preview = ""
    if failed_users:
        failed_preview = "\nFailed IDs: <code>" + escape(
            ", ".join(f"{uid} ({reason})" for uid, reason in failed_users[:10])
        ) + "</code>"
        if len(failed_users) > 10:
            failed_preview += "\nMore failures are in Railway logs."
    await status.edit_text(
        "<b>Broadcast complete</b>\n\n"
        "Sent: <b>" + str(sent) + "</b>\n"
        "Skipped admin: <b>" + str(skipped_admin) + "</b>\n"
        "Failed (blocked/deleted/error): <b>" + str(len(failed_users)) + "</b>"
        + failed_preview
    )

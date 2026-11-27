from __future__ import annotations

import os
import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from aiogram.filters import CommandObject

os.environ.setdefault("BOT_TOKEN", "123456:test-token")

from config.settings import settings
from handlers.admin import cmd_grant_plan
from services import db
from services.payments import PLANS, check_usage_allowed, increment_usage


class AdminPlanGrantTests(unittest.IsolatedAsyncioTestCase):
    admin_id = 9001
    user_id = 8001

    def setUp(self) -> None:
        patches = patch.multiple(
            db, _pool=None, _memory_users={}, _memory_payments={},
            _memory_user_plans={}, _memory_admin_plan_grants=[], _memory_next_payment_id=1,
        )
        patches.start()
        self.addCleanup(patches.stop)
        old_admin_id = settings.admin_id
        object.__setattr__(settings, "admin_id", self.admin_id)
        self.addCleanup(object.__setattr__, settings, "admin_id", old_admin_id)

    async def _command(self, sender_id, args):
        sender = SimpleNamespace(id=sender_id) if sender_id is not None else None
        message = SimpleNamespace(from_user=sender, answer=AsyncMock())
        command = CommandObject(prefix="/", command="grantplan", args=args)
        await cmd_grant_plan(message, command)
        return message.answer

    async def test_grant_activates_entitlements_without_recording_payment(self) -> None:
        await db.register_user(self.user_id)
        await increment_usage(self.user_id, "conversion")

        answer = await self._command(self.admin_id, f"{self.user_id} downloader_pro")
        self.assertIn("Grant #1", answer.await_args.args[0])
        self.assertEqual(await check_usage_allowed(self.user_id, "download"), (True, None))
        self.assertEqual(
            await check_usage_allowed(self.user_id, "conversion"),
            (False, "plan_feature_not_included"),
        )
        user = await db.get_user_plan(self.user_id)
        self.assertEqual(user["payment_status"], "none")
        self.assertEqual(user["free_conversions_used"], 1)
        grant, = db._memory_admin_plan_grants
        self.assertEqual(grant["admin_id"], self.admin_id)
        self.assertEqual(grant["user_id"], self.user_id)
        self.assertEqual(grant["previous_plan_key"], "free")
        self.assertEqual(grant["expires_at"] - grant["granted_at"], timedelta(days=30))

    async def test_grant_command_rejects_unauthorized_and_invalid_requests(self) -> None:
        with patch.object(db, "grant_user_plan", new=AsyncMock()) as grant:
            for sender_id in (None, self.user_id):
                answer = await self._command(sender_id, f"{self.user_id} annual")
                answer.assert_not_awaited()
            for args in (None, "-1 annual", "9223372036854775808 annual", f"{self.user_id} free"):
                answer = await self._command(self.admin_id, args)
                answer.assert_awaited_once()
            grant.assert_not_awaited()

        answer = await self._command(self.admin_id, f"{self.user_id} annual")
        self.assertIn("must start the bot", answer.await_args.args[0])
        self.assertEqual(db._memory_admin_plan_grants, [])

    async def test_manual_grant_preserves_pending_reference_and_legacy_payments(self) -> None:
        legacy_user = self.user_id + 1
        await db.register_user(self.user_id)
        await db.register_user(legacy_user)
        await db.set_payment_pending(self.user_id, "annual", "USD", "SSB-8001-TEST")
        await db.create_payment_request(
            user_id=legacy_user, username="legacy", plan=PLANS["annual"],
            currency="USD", amount="$1",
        )
        for user_id in (self.user_id, legacy_user):
            answer = await self._command(self.admin_id, f"{user_id} annual --replace")
            self.assertIn("pending payment", answer.await_args.args[0])
        self.assertEqual(db._memory_admin_plan_grants, [])
        self.assertIsNotNone(await db.get_pending_payment_by_ref("SSB-8001-TEST"))
        self.assertIsNotNone(await db.get_pending_payment_for_user(legacy_user))

    async def test_replacing_existing_plan_is_explicit_and_audited(self) -> None:
        await db.activate_user_plan(self.user_id, PLANS["starter_pack"])
        await increment_usage(self.user_id, "download")
        args = f"{self.user_id} all_in_one"
        answer = await self._command(self.admin_id, args)
        self.assertIn("--replace", answer.await_args.args[0])
        self.assertEqual(db._memory_admin_plan_grants, [])
        self.assertEqual((await db.get_user_plan(self.user_id))["package_uses_remaining"], 14)

        await self._command(self.admin_id, f"{args} --replace")
        grant, = db._memory_admin_plan_grants
        self.assertEqual(grant["previous_package_uses"], 14)
        self.assertEqual((await db.get_user_plan_details(self.user_id))["plan_key"], "all_in_one")

    async def test_stale_expiry_check_cannot_revoke_a_new_grant(self) -> None:
        old_expiry = datetime.now(timezone.utc) - timedelta(days=1)
        await db.set_user_plan(self.user_id, "downloader_pro", old_expiry)
        await db.grant_user_plan(self.user_id, PLANS["downloader_pro"], self.admin_id)
        await db.set_user_plan(
            self.user_id, "free", None, expected_expired_plan=("downloader_pro", old_expiry),
        )
        self.assertEqual((await db.get_user_plan(self.user_id))["plan"], "downloader_pro")

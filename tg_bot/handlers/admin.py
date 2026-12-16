import re
from datetime import datetime
from aiogram import Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

from config import ADMIN_IDS, BANNED, RANKS, TARGET_CHAT_IDS, USERS, bot, default_user_data, save_banned, save_users
from handlers.start import easter_egg_handler
from utils import is_banned, tr

admin_router = Router()
USER_ID_RE = re.compile(r"🆔 <code>(\d+)</code>")


@admin_router.message(Command("check_event"))
async def cmd_check_event(message: Message):
    await message.answer(
        f"🔍 <b>Отладка:</b>\n"
        f"Твой ID: <code>{message.from_user.id}</code>\n"
        f"ADMIN_IDS: <code>{ADMIN_IDS}</code>\n"
        f"Ты в списке: <b>{message.from_user.id in ADMIN_IDS}</b>",
        parse_mode="HTML",
    )


@admin_router.message(Command("testgroup"))
async def cmd_test_group(message: Message, state: FSMContext):
    if message.from_user.id not in ADMIN_IDS:
        await easter_egg_handler(message, state)
        return
    if not TARGET_CHAT_IDS:
        await message.answer("❌ TARGET_CHAT_IDS пуст")
        return
    try:
        await bot.send_message(TARGET_CHAT_IDS[0], "✅ Тест связи")
        await message.answer("✅ Успешно отправлено!")
    except Exception as e:
        await message.answer(f"❌ Ошибка: {e}")


@admin_router.message(Command("setrank"))
async def cmd_setrank(message: Message):
    if message.from_user.id not in ADMIN_IDS:
        return
    args = message.text.split()
    if len(args) < 3:
        await message.answer(tr(str(message.from_user.id), "setrank_usage"))
        return
    try:
        target_id = str(args[1])
        rank_id = int(args[2])
    except ValueError:
        await message.answer(tr(str(message.from_user.id), "setrank_bad_id"))
        return
    if rank_id not in RANKS:
        await message.answer(tr(str(message.from_user.id), "setrank_no_rank"))
        return
    if target_id not in USERS:
        USERS[target_id] = default_user_data()
    USERS[target_id]["rank_id"] = rank_id
    save_users()
    admin_uid = str(message.from_user.id)
    await message.answer(tr(admin_uid, "setrank_done", uid=target_id, rank=RANKS[rank_id][0]))
    try:
        await bot.send_message(int(target_id), tr(target_id, "rank_given", rank=RANKS[rank_id][0]), parse_mode="HTML")
    except Exception as e:
        await message.answer(tr(admin_uid, "setrank_notify_fail", err=e))


@admin_router.message(Command("staff"))
async def cmd_staff(message: Message):
    uid_admin = str(message.from_user.id)
    if message.from_user.id not in ADMIN_IDS and USERS.get(uid_admin, {}).get("rank_id", 0) < 19:
        return
    staff_list = []
    for uid, data in USERS.items():
        rank_id = data.get("rank_id", 1)
        if rank_id in RANKS:
            _, _, _, rank_type = RANKS[rank_id]
            if rank_type in ("modder", "staff"):
                staff_list.append((rank_id, uid, data))
    if not staff_list:
        await message.answer(tr(uid_admin, "staff_empty"))
        return
    staff_list.sort(key=lambda x: x[0], reverse=True)
    text_lines = [tr(uid_admin, "staff_title") + "\n"]
    for rank_id, uid, data in staff_list:
        text_lines.append(f"<b>{RANKS[rank_id][0]}</b> | ID: <code>{uid}</code>\n└ XP: {data.get('xp', 0)} | Идей: {data.get('ideas', 0)}\n")
    full_text = "\n".join(text_lines)
    if len(full_text) > 4000:
        parts = []
        current_part = ""
        for line in text_lines:
            if len(current_part) + len(line) > 4000:
                parts.append(current_part)
                current_part = line + "\n"
            else:
                current_part += line + "\n"
        if current_part:
            parts.append(current_part)
        for part in parts:
            await message.answer(part, parse_mode="HTML")
    else:
        await message.answer(full_text, parse_mode="HTML")


@admin_router.message(Command("reply"))
async def cmd_reply(message: Message):
    if message.from_user.id not in ADMIN_IDS:
        return
    args = message.text.split(maxsplit=2)
    if message.reply_to_message and len(args) >= 2:
        target_user_id = None
        if message.reply_to_message.text:
            match = USER_ID_RE.search(message.reply_to_message.text)
            if match:
                target_user_id = int(match.group(1))
            elif message.reply_to_message.forward_from:
                target_user_id = message.reply_to_message.forward_from.id
        if not target_user_id:
            await message.answer("❌ Не удалось найти ID в сообщении.")
            return
        reply_text = args[1] if len(args) > 1 else ""
    elif len(args) >= 3:
        try:
            target_user_id = int(args[1])
            reply_text = args[2]
        except ValueError:
            await message.answer("❌ Неверный ID.")
            return
    else:
        await message.answer("❌ Использование: /reply <id> <текст>")
        return
    try:
        await bot.send_message(target_user_id, f"<b>✉️ Сообщение от администрации:</b>\n\n{reply_text}", parse_mode="HTML")
        await message.answer(f"✅ Доставлено пользователю {target_user_id}")
    except Exception as e:
        await message.answer(f"❌ Ошибка: {e}")


@admin_router.message(Command("ban"))
async def cmd_ban(message: Message):
    uid_admin = str(message.from_user.id)
    if message.from_user.id not in ADMIN_IDS and USERS.get(uid_admin, {}).get("rank_id", 0) < 18:
        return
    target_id = None
    args = message.text.split()
    if message.reply_to_message and message.reply_to_message.from_user:
        target_id = message.reply_to_message.from_user.id
        reason_args = args[1:]
    else:
        if len(args) < 3:
            await message.answer(tr(uid_admin, "ban_usage"))
            return
        try:
            target_id = int(args[1])
            reason_args = args[2:]
        except ValueError:
            await message.answer(tr(uid_admin, "setrank_bad_id"))
            return
    if target_id in ADMIN_IDS:
        return
    forever = False
    until_dt = None
    if reason_args and reason_args[0].lower() in ("never", "навсегда"):
        forever = True
        reason = " ".join(reason_args[1:]) if len(reason_args) > 1 else "Без причины"
    else:
        if len(reason_args) < 2 and not message.reply_to_message:
            await message.answer(tr(uid_admin, "ban_usage"))
            return
        if message.reply_to_message:
            forever = True
            reason = " ".join(reason_args) if reason_args else "Без причины"
        else:
            try:
                until_dt = datetime.strptime(f"{reason_args[0]} {reason_args[1]}", "%d.%m.%Y %H:%M:%S")
            except ValueError:
                await message.answer(tr(uid_admin, "ban_invalid_date"))
                return
            if until_dt <= datetime.now():
                await message.answer(tr(uid_admin, "ban_past"))
                return
            reason = " ".join(reason_args[2:]) if len(reason_args) > 2 else "Без причины"
    target_str = str(target_id)
    BANNED[target_str] = {"reason": reason, "until": "never" if forever else until_dt.strftime("%Y-%m-%d %H:%M:%S")}
    save_banned()
    if target_str not in USERS:
        USERS[target_str] = default_user_data()
    USERS[target_str]["bans"] += 1
    save_users()
    if TARGET_CHAT_IDS:
        try:
            await bot.ban_chat_member(TARGET_CHAT_IDS[0], target_id)
        except Exception:
            pass
    try:
        if forever:
            await bot.send_message(target_id, tr(target_str, "ban_notify_forever", reason=reason))
        else:
            await bot.send_message(
                target_id,
                tr(target_str, "ban_notify", reason=reason, until=until_dt.strftime("%d.%m.%Y %H:%M:%S")),
            )
    except Exception:
        pass
    if forever:
        await message.answer(tr(uid_admin, "ban_done_forever", uid=target_id, reason=reason))
    else:
        await message.answer(tr(uid_admin, "ban_done", uid=target_id, until=until_dt.strftime("%d.%m.%Y %H:%M:%S"), reason=reason))


@admin_router.message(Command("unban"))
async def cmd_unban(message: Message):
    uid_admin = str(message.from_user.id)
    if message.from_user.id not in ADMIN_IDS:
        return
    target_id = None
    if message.reply_to_message and message.reply_to_message.from_user:
        target_id = message.reply_to_message.from_user.id
    else:
        args = message.text.split()
        if len(args) < 2:
            await message.answer(tr(uid_admin, "unban_usage"))
            return
        try:
            target_id = int(args[1])
        except ValueError:
            await message.answer(tr(uid_admin, "setrank_bad_id"))
            return
    if str(target_id) in BANNED:
        del BANNED[str(target_id)]
        save_banned()
        if TARGET_CHAT_IDS:
            try:
                await bot.unban_chat_member(TARGET_CHAT_IDS[0], target_id)
            except Exception:
                pass
        await message.answer(tr(uid_admin, "unban_reply_success", uid=target_id))
    else:
        await message.answer(tr(uid_admin, "unban_not_found"))


@admin_router.message(Command("banlist"))
async def cmd_banlist(message: Message):
    if message.from_user.id not in ADMIN_IDS:
        return
    if not BANNED:
        await message.answer(tr(str(message.from_user.id), "banlist_empty"))
        return
    lines = []
    for uid, info in BANNED.items():
        until = info.get("until", "?")
        if until == "never":
            until = "навсегда"
        lines.append(f"• {uid} | до {until} | {info.get('reason', '')}")
    await message.answer(tr(str(message.from_user.id), "banlist_title") + "\n" + "\n".join(lines))


@admin_router.message(Command("mystatus"))
async def cmd_mystatus(message: Message):
    uid = str(message.from_user.id)
    banned, info = is_banned(uid)
    if not banned:
        await message.answer(tr(uid, "mystatus_no_ban"))
        return
    until = info.get("until", "")
    if until == "never":
        until_text = tr(uid, "mystatus_until_forever")
    else:
        until_text = tr(
            uid,
            "mystatus_until",
            until=datetime.strptime(until, "%Y-%m-%d %H:%M:%S").strftime("%d.%m.%Y %H:%M:%S"),
        )
    text = f"{tr(uid, 'mystatus_title')}\n{until_text}\n{tr(uid, 'mystatus_reason', reason=info.get('reason', '?'))}"
    await message.answer(text)


@admin_router.message(Command("commands"))
async def cmd_commands_list(message: Message):
    uid = str(message.from_user.id)
    rank_id = USERS.get(uid, {}).get("rank_id", 1)
    is_admin = message.from_user.id in ADMIN_IDS
    lines = [
        "<b>📜 Список команд бота</b>\n",
        "<b>Основные команды:</b>",
        "• <code>/start</code> — запуск бота и профиль",
        "• <code>/cancel</code> — отмена текущего действия",
        "• <code>/lang</code> — выбор языка (RU / BE / EN)",
        "• <code>/mystatus</code> — проверить свой ранг и права",
    ]
    if is_admin or rank_id >= 18:
        lines.extend([
            "\n<b>Модерация и персонал:</b>",
            "• <code>/ban &lt;id&gt; [время] [причина]</code> — выдать бан",
            "• <code>/unban &lt;id&gt;</code> — снять бан",
            "• <code>/banlist</code> — список активных банов",
            "• <code>/staff</code> — список команды и модераторов",
        ])
    if is_admin:
        lines.extend([
            "\n<b>Администрирование:</b>",
            "• <code>/setrank &lt;id&gt; &lt;rank_id&gt;</code> — выдать звание/ранг",
            "• <code>/reply &lt;id&gt; &lt;текст&gt;</code> — ответить пользователю",
            "• <code>/testgroup</code> — проверка отправки в чат логов",
            "• <code>/check_event</code> — проверка статуса и ADMIN_IDS",
            "• <code>/testevent</code> — тест ивента",
            "• <code>/reset_event</code> — сброс ивента",
        ])
    await message.answer("\n".join(lines), parse_mode="HTML")

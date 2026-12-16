import logging

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from config import ADMIN_IDS, ALL_MENU_BUTTONS, USERS, bot, save_users
from handlers.start import cmd_start
from keyboards import generate_profile_text, get_main_keyboard, get_profile_kb
from states import UserState
from texts import LOCALES
from utils import check_ban_and_block, get_display_name, tr

logger = logging.getLogger(__name__)

profile_router = Router()


@profile_router.message(Command("profile"))
async def cmd_profile(message: Message, state: FSMContext):
    await state.clear()
    if await check_ban_and_block(message):
        return
    uid = str(message.from_user.id)
    if uid not in USERS:
        await cmd_start(message, state)
        return
    text = await generate_profile_text(uid)
    await message.answer(text, parse_mode="HTML", reply_markup=get_profile_kb(uid))


@profile_router.message(F.text.in_([LOCALES["ru"]["btn_profile"], LOCALES["be"]["btn_profile"], LOCALES["en"]["btn_profile"]]))
async def btn_profile_click(message: Message, state: FSMContext):
    await cmd_profile(message, state)


@profile_router.callback_query(F.data == "back_to_profile")
async def cb_back_to_profile(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.answer()
    uid = str(callback.from_user.id)
    text = await generate_profile_text(uid)
    try:
        await callback.message.edit_text(text, parse_mode="HTML", reply_markup=get_profile_kb(uid))
    except Exception as e:
        logger.debug("back_to_profile edit_text failed: %s", e)


@profile_router.callback_query(F.data == "invite_friend")
async def cb_invite_friend(callback: CallbackQuery):
    await callback.answer()
    uid = str(callback.from_user.id)
    bot_info = await bot.get_me()
    link = f"https://t.me/{bot_info.username}?start=ref_{uid}"
    kb = InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text=tr(uid, "btn_back"), callback_data="back_to_profile")]]
    )
    try:
        await callback.message.edit_text(tr(uid, "invite_text", link=link), reply_markup=kb)
    except Exception as e:
        logger.debug("invite_friend edit_text failed: %s", e)


@profile_router.callback_query(F.data == "friends_menu")
async def cb_friends_menu(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.answer()
    uid = str(callback.from_user.id)
    data = USERS[uid]
    text = tr(uid, "friends_title")
    kb = InlineKeyboardMarkup(inline_keyboard=[])
    if data.get("friend_requests"):
        text += tr(uid, "friends_requests") + "\n"
        for req_uid in data["friend_requests"]:
            kb.inline_keyboard.append([
                InlineKeyboardButton(text=f"✅ {get_display_name(req_uid)}", callback_data=f"friend_accept_{req_uid}"),
                InlineKeyboardButton(text="❌", callback_data=f"friend_decline_{req_uid}"),
            ])
    text += tr(uid, "friends_list") + "\n"
    if data.get("friends"):
        for f_uid in data["friends"]:
            kb.inline_keyboard.append([
                InlineKeyboardButton(text=f"💬 {get_display_name(f_uid)}", callback_data=f"friend_msg_{f_uid}")
            ])
    else:
        text += tr(uid, "friends_empty")
    kb.inline_keyboard.append([InlineKeyboardButton(text=tr(uid, "btn_back"), callback_data="back_to_profile")])
    try:
        await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    except Exception as e:
        logger.debug("friends_menu edit_text failed: %s", e)


@profile_router.callback_query(F.data.startswith("friend_accept_"))
async def cb_friend_accept(callback: CallbackQuery, state: FSMContext):
    uid = str(callback.from_user.id)
    req_uid = callback.data.replace("friend_accept_", "")
    data = USERS.get(uid)
    if req_uid in data.get("friend_requests", []):
        data["friend_requests"].remove(req_uid)
        data.setdefault("friends", []).append(req_uid)
        USERS[req_uid].setdefault("friends", []).append(uid)
        save_users()
        await callback.answer(tr(uid, "friend_req_accept", name=get_display_name(req_uid)), show_alert=True)
        try:
            await bot.send_message(int(req_uid), f"✅ {get_display_name(uid)} принял твою заявку в друзья!")
        except Exception:
            pass
    else:
        await callback.answer()
    await cb_friends_menu(callback, state)


@profile_router.callback_query(F.data.startswith("friend_decline_"))
async def cb_friend_decline(callback: CallbackQuery, state: FSMContext):
    uid = str(callback.from_user.id)
    req_uid = callback.data.replace("friend_decline_", "")
    if req_uid in USERS[uid].get("friend_requests", []):
        USERS[uid]["friend_requests"].remove(req_uid)
        save_users()
        await callback.answer(tr(uid, "friend_req_decline"), show_alert=True)
    else:
        await callback.answer()
    await cb_friends_menu(callback, state)


@profile_router.callback_query(F.data.startswith("friend_req_"))
async def cb_friend_req(callback: CallbackQuery):
    sender_uid = str(callback.from_user.id)
    target_uid = callback.data.replace("friend_req_", "")
    if target_uid == sender_uid:
        await callback.answer("Это ты сам!", show_alert=True)
        return
    target_data = USERS.get(target_uid)
    if not target_data:
        await callback.answer("Игрок не найден", show_alert=True)
        return
    if sender_uid in target_data.get("friends", []):
        await callback.answer("Вы уже друзья!", show_alert=True)
        return
    if sender_uid in target_data.get("friend_requests", []):
        await callback.answer("Заявка уже отправлена!", show_alert=True)
        return
    target_data.setdefault("friend_requests", []).append(sender_uid)
    save_users()
    try:
        await bot.send_message(
            int(target_uid),
            f"🔔 Тебе пришла заявка в друзья от <b>{get_display_name(sender_uid)}</b>!\nЗайди в Профиль -> Друзья.",
            parse_mode="HTML",
        )
    except Exception:
        pass
    await callback.answer(tr(sender_uid, "friend_req_sent"), show_alert=True)


@profile_router.callback_query(F.data.startswith("friend_msg_"))
async def cb_friend_msg(callback: CallbackQuery, state: FSMContext):
    target_uid = callback.data.replace("friend_msg_", "")
    await callback.answer()
    await state.set_state(UserState.awaiting_friend_msg)
    await state.update_data(friend_target=target_uid)
    await callback.message.answer(
        tr(str(callback.from_user.id), "friend_msg_prompt", name=get_display_name(target_uid)),
        parse_mode="HTML",
    )


@profile_router.message(UserState.awaiting_friend_msg, ~F.text.in_(ALL_MENU_BUTTONS))
async def process_friend_msg(message: Message, state: FSMContext):
    data = await state.get_data()
    target_uid = data.get("friend_target")
    uid = str(message.from_user.id)
    msg_text = message.text
    await state.clear()
    if not target_uid:
        return
    try:
        await bot.send_message(
            int(target_uid),
            tr(target_uid, "friend_msg_received", name=get_display_name(uid), text=msg_text),
            parse_mode="HTML",
        )
        await message.answer(tr(uid, "friend_msg_sent"), reply_markup=get_main_keyboard(uid))
        if "social" not in USERS[uid]["achievements"]:
            USERS[uid]["achievements"].append("social")
            save_users()
    except Exception:
        await message.answer(
            "Не удалось отправить (возможно, пользователь заблокировал бота).",
            reply_markup=get_main_keyboard(uid),
        )


@profile_router.callback_query(F.data == "admin_commands_info")
async def cb_admin_commands_info(callback: CallbackQuery):
    # Отвечаем на callback СРАЗУ, чтобы спиннер на кнопке исчез
    await callback.answer()

    uid = str(callback.from_user.id)
    rank_id = USERS.get(uid, {}).get("rank_id", 1)
    is_admin = callback.from_user.id in ADMIN_IDS

    lines = [
        "<b>📜 Команды бота</b>\n",
        "• <code>/start</code> — запуск и профиль",
        "• <code>/cancel</code> — отмена действия",
        "• <code>/lang</code> — смена языка",
        "• <code>/mystatus</code> — твой ранг и доступ",
    ]
    if is_admin or rank_id >= 18:
        lines.extend([
            "• <code>/ban</code>, <code>/unban</code>, <code>/banlist</code> — баны",
            "• <code>/staff</code> — состав команды",
        ])
    if is_admin:
        lines.extend([
            "• <code>/setrank</code> — выдача ранга",
            "• <code>/reply</code> — ответ игроку",
            "• <code>/testgroup</code>, <code>/check_event</code>, <code>/testevent</code>, <code>/reset_event</code> — тесты и ивент",
        ])

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 Назад в профиль", callback_data="back_to_profile")]
    ])

    try:
        await callback.message.edit_text("\n".join(lines), parse_mode="HTML", reply_markup=kb)
    except Exception as e:
        # TelegramBadRequest: message is not modified — это нормально, не ошибка
        logger.debug("admin_commands_info edit_text failed: %s", e)

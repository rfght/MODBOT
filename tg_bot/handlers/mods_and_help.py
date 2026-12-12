from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from config import (
    ADMIN_IDS,
    ALL_MENU_BUTTONS,
    CHANNEL_LINK,
    OLD_BOOSTERS_GUIDE_RU,
    TARGET_CHAT_IDS,
    USERS,
    bot,
    default_user_data,
    logger,
    save_users,
)
from keyboards import (
    get_boosters_info_keyboard,
    get_feedback_keyboard,
    get_font_info_keyboard,
    get_help_keyboard,
    get_lang_keyboard,
    get_main_keyboard,
    get_medals_info_keyboard,
    get_misc_keyboard,
    get_mod_info_keyboard,
    get_mods_keyboard,
)
from states import UserState
from texts import LOCALES
from utils import (
    add_gold,
    check_ban_and_block,
    check_rank_up,
    check_subscription,
    forward_to_admins,
    is_banned,
    send_mod_file,
    tr,
    unlock_achievement,
)

mods_help_router = Router()

MOD_FILES_MAP = {
    "old_font": ("old_font.rar", "v1.0"),
    "old_medals": ("old_medals.zip", "v1.0"),
    "old_ui": ("old_ui.rar", "v3.0"),
    "old_boosters": ("OLD_Boosters.zip", "v1.0"),
}

OLD_FONT_DETAILS_RU = (
    "Это мод не тот, что лежит на сайте For Blitz, это наш отдельный мод, "
    "нам пришлось его сделать потому что тот что на сайте не совсем корректно работает"
)

OLD_MEDALS_DETAILS_RU = (
    "Это мод не тот, что лежит на сайте For Blitz, это наш отдельный мод, "
    "потому что мы считаем медальки должны быть со значками Wot Blitz, то есть как было года 2 назад"
)


@mods_help_router.message(F.text.in_([LOCALES["ru"]["btn_mods"], LOCALES["be"]["btn_mods"], LOCALES["en"]["btn_mods"]]))
async def btn_mods(message: Message, state: FSMContext):
    if await check_ban_and_block(message):
        return
    await state.clear()
    uid = str(message.from_user.id)
    await message.answer(tr(uid, "mods_menu"), parse_mode="HTML", reply_markup=get_mods_keyboard(uid))


@mods_help_router.callback_query(F.data.startswith("mod_old_"))
async def cb_mod_any(callback: CallbackQuery):
    uid = str(callback.from_user.id)
    if is_banned(uid)[0]:
        await callback.answer("Вы забанены", show_alert=True)
        return
    if callback.data == "mod_old_font_info":
        await callback.answer()
        await callback.message.answer(OLD_FONT_DETAILS_RU)
        return
    if callback.data == "mod_old_medals_info":
        await callback.answer()
        await callback.message.answer(OLD_MEDALS_DETAILS_RU)
        return
    if callback.data == "mod_old_ui_info":
        await callback.answer()
        await callback.message.answer(tr(uid, "old_ui_info_text"))
        return
    if callback.data == "mod_old_boosters_info":
        await callback.answer()
        await callback.message.answer(OLD_BOOSTERS_GUIDE_RU, parse_mode="HTML")
        return

    await callback.answer()
    mod_key = callback.data.replace("mod_", "")
    file_info = MOD_FILES_MAP.get(mod_key)
    if not file_info:
        await callback.message.answer(tr(uid, "unavailable_text"))
        return

    file_name, version = file_info
    if not await check_subscription(callback.from_user.id):
        await callback.message.answer(
            tr(uid, "subscribe_needed"),
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[[InlineKeyboardButton(text=tr(uid, "btn_subscribe"), url=CHANNEL_LINK)]]
            ),
        )
        return

    await callback.message.answer(tr(uid, "version", ver=version))
    kb = None
    if mod_key == "old_font":
        kb = get_font_info_keyboard()
    elif mod_key == "old_medals":
        kb = get_medals_info_keyboard()
    elif mod_key == "old_ui":
        kb = get_mod_info_keyboard(uid)
    elif mod_key == "old_boosters":
        kb = get_boosters_info_keyboard()

    await send_mod_file(callback.from_user.id, file_name, reply_markup=kb)
    if uid not in USERS:
        USERS[uid] = default_user_data()
    USERS[uid]["downloads"] += 1
    add_gold(uid, 10)
    save_users()
    new_rank = check_rank_up(uid)
    if new_rank:
        await callback.message.answer(tr(uid, "rank_up", rank=new_rank))
    if USERS[uid]["downloads"] in (1, 10, 50):
        ach = unlock_achievement(
            uid, f"mods_{USERS[uid]['downloads']}" if USERS[uid]["downloads"] > 1 else "first_download"
        )
        if ach:
            await callback.message.answer(tr(uid, "ach_unlocked", ach=ach))


@mods_help_router.message(F.text.in_([LOCALES["ru"]["btn_fun"], LOCALES["be"]["btn_fun"], LOCALES["en"]["btn_fun"]]))
async def btn_fun(message: Message, state: FSMContext):
    if await check_ban_and_block(message):
        return
    await state.set_state(UserState.awaiting_fun)
    uid = str(message.from_user.id)
    await message.answer(tr(uid, "fun_prompt"), reply_markup=get_main_keyboard(uid))


@mods_help_router.message(UserState.awaiting_fun, ~F.text.in_(ALL_MENU_BUTTONS))
async def receive_fun(message: Message, state: FSMContext):
    await state.clear()
    uid = str(message.from_user.id)
    user = message.from_user
    header = f"<b>Прикол от игрока</b>\n{user.full_name} (@{user.username})\nID: <code>{user.id}</code>\n\n"
    await forward_to_admins(message, header)
    add_gold(uid, 5)
    await message.answer(tr(uid, "fun_thanks"), reply_markup=get_main_keyboard(uid))


@mods_help_router.message(F.text.in_([LOCALES["ru"]["btn_feedback"], LOCALES["be"]["btn_feedback"], LOCALES["en"]["btn_feedback"]]))
async def btn_feedback(message: Message, state: FSMContext):
    if await check_ban_and_block(message):
        return
    await state.clear()
    uid = str(message.from_user.id)
    await message.answer(tr(uid, "feedback_menu"), parse_mode="HTML", reply_markup=get_feedback_keyboard(uid))


@mods_help_router.message(F.text.in_([LOCALES["ru"]["btn_back"], LOCALES["be"]["btn_back"], LOCALES["en"]["btn_back"]]))
async def btn_back(message: Message, state: FSMContext):
    await state.clear()
    uid = str(message.from_user.id)
    await message.answer(tr(uid, "main_menu"), reply_markup=get_main_keyboard(uid))


@mods_help_router.message(F.text.in_([LOCALES["ru"]["btn_suggest"], LOCALES["be"]["btn_suggest"], LOCALES["en"]["btn_suggest"]]))
async def btn_suggest_mod(message: Message, state: FSMContext):
    if await check_ban_and_block(message):
        return
    await state.set_state(UserState.awaiting_mod_suggestion)
    uid = str(message.from_user.id)
    await message.answer(tr(uid, "suggest_prompt"), parse_mode="HTML", reply_markup=get_feedback_keyboard(uid))


@mods_help_router.message(UserState.awaiting_mod_suggestion, ~F.text.in_(ALL_MENU_BUTTONS))
async def receive_mod_suggestion(message: Message, state: FSMContext):
    await state.clear()
    uid = str(message.from_user.id)
    user = message.from_user
    header = f"<b>Новая идея от игрока</b>\n{user.full_name} (@{user.username})\nID: <code>{user.id}</code>\n\n"
    await forward_to_admins(message, header)
    if uid not in USERS:
        USERS[uid] = default_user_data()
    USERS[uid]["ideas"] += 1
    add_gold(uid, 25)
    save_users()
    new_rank = check_rank_up(uid)
    if new_rank:
        await message.answer(tr(uid, "rank_up", rank=new_rank))
    if USERS[uid]["ideas"] in (1, 10):
        ach = unlock_achievement(uid, f"ideas_{USERS[uid]['ideas']}" if USERS[uid]["ideas"] > 1 else "first_idea")
        if ach:
            await message.answer(tr(uid, "ach_unlocked", ach=ach))
    await message.answer(tr(uid, "suggest_thanks"), reply_markup=get_main_keyboard(uid))


@mods_help_router.message(F.text.in_([LOCALES["ru"]["btn_bug"], LOCALES["be"]["btn_bug"], LOCALES["en"]["btn_bug"]]))
async def btn_bug_report(message: Message, state: FSMContext):
    if await check_ban_and_block(message):
        return
    await state.set_state(UserState.awaiting_bug_report)
    uid = str(message.from_user.id)
    await message.answer(tr(uid, "bug_prompt"), reply_markup=get_feedback_keyboard(uid))


@mods_help_router.message(UserState.awaiting_bug_report, ~F.text.in_(ALL_MENU_BUTTONS))
async def receive_bug_report(message: Message, state: FSMContext):
    uid = str(message.from_user.id)
    if message.voice or (not message.text and not message.photo and not message.video and not message.document):
        await message.answer(tr(uid, "bug_voice"))
        return
    await state.clear()
    user = message.from_user
    header = f"<b>[ОШИБКА] Репорт от игрока</b>\n{user.full_name} (@{user.username})\nID: <code>{user.id}</code>\n\n"
    kb = InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text=tr(uid, "btn_report_fixed"), callback_data=f"bug_fixed_{uid}")]]
    )
    if TARGET_CHAT_IDS:
        for chat_id in TARGET_CHAT_IDS:
            try:
                await bot.send_message(chat_id, header, parse_mode="HTML", reply_markup=kb)
                await message.forward(chat_id)
            except Exception as exc:
                logger.error(f"Не удалось отправить: {exc}")
    add_gold(uid, 15)
    await message.answer(tr(uid, "bug_thanks"), reply_markup=get_main_keyboard(uid))


@mods_help_router.message(F.text.in_([LOCALES["ru"]["btn_question"], LOCALES["be"]["btn_question"], LOCALES["en"]["btn_question"]]))
async def btn_question(message: Message, state: FSMContext):
    if await check_ban_and_block(message):
        return
    await state.set_state(UserState.awaiting_question)
    uid = str(message.from_user.id)
    await message.answer(tr(uid, "question_prompt"), reply_markup=get_feedback_keyboard(uid))


@mods_help_router.message(UserState.awaiting_question, ~F.text.in_(ALL_MENU_BUTTONS))
async def receive_question(message: Message, state: FSMContext):
    await state.clear()
    uid = str(message.from_user.id)
    user = message.from_user
    header = (
        f"<b>Вопрос от игрока</b>\n{user.full_name} (@{user.username})\nID: <code>{user.id}</code>\n\n"
        f"Ответь реплаем на это сообщение, чтобы отправить ответ"
    )
    if not TARGET_CHAT_IDS:
        await message.answer(tr(uid, "question_no_group"))
        return
    for chat_id in TARGET_CHAT_IDS:
        try:
            await bot.send_message(chat_id, header, parse_mode="HTML")
            await message.forward(chat_id)
        except Exception as exc:
            logger.error(f"Не удалось отправить: {exc}")
    if uid not in USERS:
        USERS[uid] = default_user_data()
    USERS[uid]["questions"] += 1
    add_gold(uid, 5)
    save_users()
    if USERS[uid]["questions"] == 1:
        ach = unlock_achievement(uid, "first_question")
        if ach:
            await message.answer(tr(uid, "ach_unlocked", ach=ach))
    await message.answer(tr(uid, "question_thanks"), reply_markup=get_main_keyboard(uid))


@mods_help_router.callback_query(F.data == "apply_team")
async def cb_apply_team(callback: CallbackQuery, state: FSMContext):
    uid = str(callback.from_user.id)
    await callback.answer()
    await state.set_state(UserState.awaiting_team_apply)
    await callback.message.answer(tr(uid, "apply_team_text"), parse_mode="HTML")


@mods_help_router.message(UserState.awaiting_team_apply, ~F.text.in_(ALL_MENU_BUTTONS))
async def receive_team_apply(message: Message, state: FSMContext):
    await state.clear()
    uid = str(message.from_user.id)
    user = message.from_user
    header = f"<b>📝 Анкета в команду</b>\n{user.full_name} (@{user.username})\nID: <code>{user.id}</code>\n\n"
    if TARGET_CHAT_IDS:
        for chat_id in TARGET_CHAT_IDS:
            try:
                await bot.send_message(chat_id, header, parse_mode="HTML")
                await message.forward(chat_id)
            except Exception as exc:
                logger.error(f"Ошибка отправки: {exc}")
    await message.answer(tr(uid, "apply_team_thanks"), reply_markup=get_main_keyboard(uid))


@mods_help_router.callback_query(F.data.startswith("bug_fixed_"))
async def cb_bug_fixed(callback: CallbackQuery):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("Только админ", show_alert=True)
        return
    target_id = callback.data.split("_")[-1]
    add_gold(target_id, 50)
    try:
        await bot.send_message(int(target_id), tr(target_id, "bug_report_fixed"))
    except Exception:
        pass
    await callback.message.edit_text(callback.message.text + "\n\n✅ <b>Статус: Исправлено</b>", parse_mode="HTML")
    await callback.answer("Уведомлен!")


@mods_help_router.callback_query(F.data == "appeal_ban")
async def cb_appeal_ban(callback: CallbackQuery, state: FSMContext):
    uid = str(callback.from_user.id)
    await callback.answer()
    await state.set_state(UserState.awaiting_appeal)
    await callback.message.answer(tr(uid, "appeal_usage"), reply_markup=None)


@mods_help_router.message(UserState.awaiting_appeal)
async def receive_appeal(message: Message, state: FSMContext):
    await state.clear()
    uid = str(message.from_user.id)
    if USERS.get(uid, {}).get("appeal_pending"):
        await message.answer(tr(uid, "appeal_already"))
        return
    if uid not in USERS:
        USERS[uid] = default_user_data()
    USERS[uid]["appeal_pending"] = True
    save_users()
    user = message.from_user
    header = (
        f"<b>🔓 Заявка на разбан</b>\n{user.full_name} (@{user.username})\nID: <code>{user.id}</code>\n"
        f"Причина: {message.text}\n\n<i>Ответь реплаем на это сообщение, чтобы разбанить.</i>"
    )
    if TARGET_CHAT_IDS:
        for chat_id in TARGET_CHAT_IDS:
            try:
                await bot.send_message(chat_id, header, parse_mode="HTML")
            except Exception as exc:
                logger.error(f"Ошибка: {exc}")
    await message.answer(tr(uid, "appeal_sent"))


@mods_help_router.message(F.text.in_([LOCALES["ru"]["btn_help"], LOCALES["be"]["btn_help"], LOCALES["en"]["btn_help"]]))
async def btn_help(message: Message, state: FSMContext):
    if await check_ban_and_block(message):
        return
    await state.clear()
    uid = str(message.from_user.id)
    await message.answer(
        tr(uid, "help_menu"),
        parse_mode="HTML",
        reply_markup=get_help_keyboard(uid),
    )


@mods_help_router.callback_query(F.data == "back_to_help")
async def cb_back_to_help(callback: CallbackQuery):
    uid = str(callback.from_user.id)
    await callback.answer()
    await callback.message.edit_text(
        tr(uid, "help_menu"),
        parse_mode="HTML",
        reply_markup=get_help_keyboard(uid),
    )


@mods_help_router.callback_query(F.data.startswith("help_"))
async def cb_help_any(callback: CallbackQuery):
    uid = str(callback.from_user.id)
    if is_banned(uid)[0]:
        await callback.answer("Вы забанены", show_alert=True)
        return
    await callback.answer()
    key = f"{callback.data}_text"
    back_kb = InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="back_to_help")]]
    )
    await callback.message.edit_text(tr(uid, key), parse_mode="HTML", reply_markup=back_kb)


@mods_help_router.message(F.text.in_([LOCALES["ru"]["btn_misc"], LOCALES["be"]["btn_misc"], LOCALES["en"]["btn_misc"]]))
async def btn_misc(message: Message, state: FSMContext):
    if await check_ban_and_block(message):
        return
    await state.clear()
    uid = str(message.from_user.id)
    await message.answer(
        tr(uid, "misc_menu"),
        parse_mode="HTML",
        reply_markup=get_misc_keyboard(uid),
    )


@mods_help_router.callback_query(F.data == "back_to_misc")
async def cb_back_to_misc(callback: CallbackQuery):
    uid = str(callback.from_user.id)
    await callback.answer()
    await callback.message.edit_text(
        tr(uid, "misc_menu"),
        parse_mode="HTML",
        reply_markup=get_misc_keyboard(uid),
    )


@mods_help_router.callback_query(F.data.startswith("misc_"))
async def cb_misc_any(callback: CallbackQuery):
    uid = str(callback.from_user.id)
    if is_banned(uid)[0]:
        await callback.answer("Вы забанены", show_alert=True)
        return
    await callback.answer()
    back_kb = InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="back_to_misc")]]
    )
    if callback.data == "misc_dev":
        await callback.message.edit_text(tr(uid, "dev_text"), parse_mode="HTML", reply_markup=back_kb)
    elif callback.data == "misc_donate":
        await callback.message.edit_text(tr(uid, "donate_text"), parse_mode="HTML", reply_markup=back_kb)
    elif callback.data == "misc_lang":
        await callback.message.edit_text(tr(uid, "choose_lang"), reply_markup=get_lang_keyboard())
    elif callback.data == "misc_join":
        await callback.message.edit_text(
            tr(uid, "misc_join_text"),
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[
                    [InlineKeyboardButton(text=tr(uid, "apply_team_btn"), callback_data="apply_team")],
                    [InlineKeyboardButton(text="⬅️ Назад", callback_data="back_to_misc")],
                ]
            ),
        )
    else:
        key = f"{callback.data}_text"
        if callback.data == "misc_team":
            await callback.message.edit_text(tr(uid, key), parse_mode="HTML", reply_markup=back_kb)
        else:
            await callback.message.edit_text(tr(uid, key), reply_markup=back_kb)

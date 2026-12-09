import random
from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, Message, ReplyKeyboardMarkup

from config import ADMIN_IDS, EASTER_EGGS, EASTER_EGG_HITS, FALLBACKS, USERS, bot, default_user_data, save_users
from keyboards import get_lang_keyboard, get_main_keyboard
from states import UserState
from utils import add_gold, check_ban_and_block, is_banned, tr

start_router = Router()


@start_router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext):
    if await check_ban_and_block(message):
        return
    await state.clear()
    uid = str(message.from_user.id)
    args = message.text.split()
    is_new = uid not in USERS

    if len(args) > 1 and args[1].startswith("ref_"):
        referrer_id = args[1].replace("ref_", "")
        if referrer_id in USERS and referrer_id != uid and is_new:
            add_gold(referrer_id, 150)
            add_gold(uid, 150)
            try:
                await bot.send_message(int(referrer_id), tr(referrer_id, "ref_bonus"))
            except Exception:
                pass
            await message.answer(tr(uid, "ref_welcome"))

    if is_new:
        USERS[uid] = default_user_data()
        if message.from_user.id in ADMIN_IDS:
            USERS[uid]["rank_id"] = 13
        save_users()

    if not USERS[uid].get("nickname"):
        await state.set_state(UserState.awaiting_nickname)
        await message.answer(
            tr(uid, "nickname_prompt"),
            reply_markup=ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text="/cancel")]], resize_keyboard=True),
        )
        return

    if not USERS[uid].get("lang"):
        await message.answer("Выбери язык / Абяры мову / Choose language:", reply_markup=get_lang_keyboard())
        return

    await message.answer(tr(uid, "start", name=message.from_user.first_name), reply_markup=get_main_keyboard(uid))


@start_router.message(UserState.awaiting_nickname)
async def process_nickname(message: Message, state: FSMContext):
    uid = str(message.from_user.id)
    nick = message.text.strip()
    if len(nick) < 3 or len(nick) > 15 or " " in nick:
        await message.answer(tr(uid, "nickname_invalid"))
        return
    if any((u.get("nickname") or "").lower() == nick.lower() for u in USERS.values()):
        await message.answer(tr(uid, "nickname_taken"))
        return
    USERS[uid]["nickname"] = nick
    save_users()
    await state.clear()
    await message.answer(tr(uid, "nickname_success", nick=nick), parse_mode="HTML", reply_markup=get_main_keyboard(uid))


@start_router.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext):
    if await check_ban_and_block(message):
        return
    uid = str(message.from_user.id)
    if await state.get_state():
        await state.clear()
        await message.answer(tr(uid, "cancel"), reply_markup=get_main_keyboard(uid))
    else:
        await message.answer(tr(uid, "nothing_cancel"), reply_markup=get_main_keyboard(uid))


@start_router.message(Command("lang"))
async def cmd_lang(message: Message, state: FSMContext):
    if await check_ban_and_block(message):
        return
    await state.clear()
    await message.answer(tr(str(message.from_user.id), "choose_lang"), reply_markup=get_lang_keyboard())


@start_router.callback_query(F.data.startswith("set_lang_"))
async def cb_set_lang(callback: CallbackQuery):
    uid = str(callback.from_user.id)
    if is_banned(uid)[0]:
        await callback.answer("Вы забанены", show_alert=True)
        return
    lang = callback.data.split("_")[-1]
    if uid not in USERS:
        USERS[uid] = default_user_data()
    USERS[uid]["lang"] = lang
    save_users()
    await callback.message.delete()
    await callback.message.answer(tr(uid, "lang_changed"), reply_markup=get_main_keyboard(uid))
    await callback.answer()


@start_router.message(F.text)
async def easter_egg_handler(message: Message, state: FSMContext):
    if message.text.startswith("/"):
        return
    if await state.get_state() is not None:
        return
    uid = str(message.from_user.id)
    if is_banned(uid)[0]:
        kb = InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text=tr(uid, "appeal_btn"), callback_data="appeal_ban")]]
        )
        await message.answer(tr(uid, "banned_bot_text"), reply_markup=kb)
        return
    if uid not in USERS or not USERS[uid].get("lang"):
        await cmd_start(message, state)
        return
    text_lower = message.text.strip().lower()
    if text_lower in EASTER_EGGS:
        await message.answer(EASTER_EGGS[text_lower], reply_markup=get_main_keyboard(uid))
        return
    for trigger, reply in EASTER_EGGS.items():
        if len(trigger) >= 3 and trigger in text_lower:
            await message.answer(reply, reply_markup=get_main_keyboard(uid))
            return
    if "сломай" in text_lower or "взломай" in text_lower or "hack" in text_lower or "break" in text_lower:
        hits = EASTER_EGG_HITS.get(uid, 0) + 1
        EASTER_EGG_HITS[uid] = hits
        if hits >= 3:
            await message.answer(tr(uid, "break_hard_text"), reply_markup=get_main_keyboard(uid))
        else:
            await message.answer(tr(uid, "break_soft_text"), reply_markup=get_main_keyboard(uid))
        return
    is_gibberish = False
    if len(text_lower) > 50 and " " not in text_lower:
        is_gibberish = True
    elif len(text_lower) < 3 or text_lower.isdigit() or not any(c.isalpha() for c in text_lower):
        is_gibberish = True
    replies_key = "gibberish" if is_gibberish else "fallback"
    user_lang = USERS.get(uid, {}).get("lang") or "ru"
    lang_fallbacks = FALLBACKS.get(user_lang, FALLBACKS.get("ru", {}))
    replies_list = lang_fallbacks.get(replies_key, ["Ошибка загрузки фраз"])
    await message.answer(random.choice(replies_list), reply_markup=get_main_keyboard(uid))


@start_router.message()
async def unknown_media(message: Message, state: FSMContext):
    from config import GROUP_ID_VALUE

    if await state.get_state() is not None:
        return
    if GROUP_ID_VALUE and str(message.chat.id) == str(GROUP_ID_VALUE):
        return
    uid = str(message.from_user.id)
    if is_banned(uid)[0]:
        return
    if uid not in USERS or not USERS[uid].get("lang"):
        await cmd_start(message, state)
        return
    await message.answer(tr(uid, "unknown_media_text"), reply_markup=get_main_keyboard(uid))

import re
from datetime import datetime
from aiogram import Router, F
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup, ChatMemberUpdated
from aiogram.exceptions import TelegramBadRequest

from texts import LOCALES
from config import ADMIN_IDS, TARGET_CHAT_IDS, GROUP_ID_VALUE
from storage import USERS, BANNED, FILE_IDS, FALLBACKS, save_users, save_banned, save_file_ids, default_user_data, add_xp, tr, unlock_achievement
from constants import RANKS
from events import EVENT_CURRENCY, EVENT_REWARDS, _render_event

router = Router()
USER_ID_RE = re.compile(r"🆔 <code>(\d+)</code>")

# --- ВСПОМОГАТЕЛЬНЫЕ ---
def get_main_keyboard(user_id: str) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=tr(user_id, "btn_mods")), KeyboardButton(text=tr(user_id, "btn_fun"))],
            [KeyboardButton(text=tr(user_id, "btn_profile")), KeyboardButton(text=tr(user_id, "btn_help"))],
            [KeyboardButton(text=tr(user_id, "btn_feedback")), KeyboardButton(text=tr(user_id, "btn_misc"))],
        ], resize_keyboard=True)

# --- КОМАНДЫ ---
@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext):
    from bot import UserState, check_ban_and_block
    if await check_ban_and_block(message): return
    await state.clear()
    uid = str(message.from_user.id)
    args = message.text.split()
    is_new = uid not in USERS
    
    if len(args) > 1 and args[1].startswith("ref_"):
        referrer_id = args[1].replace("ref_", "")
        if referrer_id in USERS and referrer_id != uid and is_new:
            add_xp(referrer_id, 150); add_xp(uid, 150)
            try: await message.bot.send_message(int(referrer_id), tr(referrer_id, "ref_bonus"))
            except: pass
            await message.answer(tr(uid, "ref_welcome"))
    
    if is_new:
        USERS[uid] = default_user_data()
        if message.from_user.id in ADMIN_IDS: USERS[uid]["rank_id"] = 13
        save_users()

    if not USERS[uid].get("nickname"):
        await state.set_state(UserState.awaiting_nickname)
        await message.answer(tr(uid, "nickname_prompt"), reply_markup=ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text="/cancel")]], resize_keyboard=True))
        return

    if not USERS[uid].get("lang"):
        await message.answer("Выбери язык / Абяры мову / Choose language:", reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🇷🇺 Русский", callback_data="set_lang_ru")],
            [InlineKeyboardButton(text="🇧🇾 Беларуская", callback_data="set_lang_be")],
            [InlineKeyboardButton(text="🇬🇧 English", callback_data="set_lang_en")],
        ]))
        return

    await message.answer(tr(uid, "start", name=message.from_user.first_name), reply_markup=get_main_keyboard(uid))

@router.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext):
    from bot import check_ban_and_block
    if await check_ban_and_block(message): return
    uid = str(message.from_user.id)
    if await state.get_state():
        await state.clear()
        await message.answer(tr(uid, "cancel"), reply_markup=get_main_keyboard(uid))
    else: await message.answer(tr(uid, "nothing_cancel"), reply_markup=get_main_keyboard(uid))

@router.message(Command("lang"))
async def cmd_lang(message: Message, state: FSMContext):
    from bot import check_ban_and_block
    if await check_ban_and_block(message): return
    await state.clear()
    await message.answer(tr(str(message.from_user.id), "choose_lang"), reply_markup=InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🇷🇺 Русский", callback_data="set_lang_ru")],
        [InlineKeyboardButton(text="🇧🇾 Беларуская", callback_data="set_lang_be")],
        [InlineKeyboardButton(text="🇬🇧 English", callback_data="set_lang_en")],
    ]))

# --- ИВЕНТ ---
@router.message(Command("testevent"))
async def cmd_test_event(message: Message):
    if message.from_user.id not in ADMIN_IDS: return
    args = message.text.split()
    amount = 255
    if len(args) > 1:
        try: amount = int(args[1])
        except ValueError: return
    uid = str(message.from_user.id)
    if uid in USERS:
        USERS[uid]["event_tokens"] = USERS[uid].get("event_tokens", 0) + amount
        save_users()
        await message.answer(f"✅ Начислено <b>{amount}</b> {EVENT_CURRENCY}. Баланс: {USERS[uid]['event_tokens']}", parse_mode="HTML")

@router.message(Command("reset_event"))
async def cmd_reset_event(message: Message):
    if message.from_user.id not in ADMIN_IDS: return
    uid = str(message.from_user.id)
    if uid in USERS:
        USERS[uid]["event_tokens"] = 0
        USERS[uid]["event_claimed"] = []
        save_users()
        await message.answer("✅ Прогресс ивента сброшен.")

# --- АДМИНСКИЕ (Пример) ---
@router.message(Command("banlist"))
async def cmd_banlist(message: Message):
    if message.from_user.id not in ADMIN_IDS: return
    if not BANNED: await message.answer("Банлист пуст."); return
    lines = [f"• {uid} | до {info.get('until', '?')} | {info.get('reason', '')}" for uid, info in BANNED.items()]
    await message.answer("<b>Банлист:</b>\n" + "\n".join(lines), parse_mode="HTML")

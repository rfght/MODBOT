import asyncio
import json
import logging
import random
import string
import time
from datetime import datetime

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command  # <--- ДОБАВЛЕН ИМПОРТ
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import CallbackQuery, ChatMemberUpdated, InlineKeyboardButton, InlineKeyboardMarkup, Message
from aiogram.exceptions import TelegramBadRequest

# Импортируем всё из наших новых файлов
from config import BOT_TOKEN, CHANNEL_ID, CHANNEL_LINK, TARGET_CHAT_IDS, GROUP_ID_VALUE, ADMIN_IDS
from storage import USERS, BANNED, FILE_IDS, FALLBACKS, TANKS_DB, load_data, save_users, save_banned, save_file_ids, default_user_data, add_xp, unlock_achievement, get_display_name, tr
from constants import RANKS, EASTER_EGGS
from states import UserState
from keyboards import get_main_keyboard, get_feedback_keyboard, get_mods_keyboard, get_mod_info_keyboard
from texts import LOCALES

# Подключаем роутеры
from commands_router import router as commands_router
from events import event_router, EVENT_CURRENCY

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher(storage=MemoryStorage())

# Строгий порядок: Сначала команды, потом ивент, потом всё остальное (кнопки)
dp.include_router(commands_router)
dp.include_router(event_router)

load_data()
ROOMS = {}
EASTER_EGG_HITS = {}

# --- ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ ---
def is_banned(user_id: str) -> tuple[bool, dict]:
    if user_id not in BANNED: return False, {}
    info = BANNED[user_id]
    until_str = info.get("until", "")
    if until_str == "never": return True, info
    try: until = datetime.strptime(until_str, "%Y-%m-%d %H:%M:%S")
    except: return False, {}
    if datetime.now() >= until:
        del BANNED[user_id]; save_banned(); return False, {}
    return True, info

async def check_ban_and_block(message: Message) -> bool:
    uid = str(message.from_user.id)
    banned, info = is_banned(uid)
    if banned:
        kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=tr(uid, "appeal_btn"), callback_data="appeal_ban")]])
        await message.answer(tr(uid, "banned_bot_text"), reply_markup=kb)
        return True
    return False

def get_rank_info(rank_id: int): return RANKS.get(rank_id, RANKS[1])

def check_rank_up(user_id: str):
    data = USERS.get(user_id)
    if not data: return None
    next_id = data["rank_id"] + 1
    if next_id not in RANKS: return None
    _, req_xp, req_ideas, rank_type = RANKS[next_id]
    if rank_type != "user": return None
    if data["xp"] >= req_xp and data["ideas"] >= req_ideas:
        data["rank_id"] = next_id
        save_users()
        return RANKS[next_id][0]
    return None

async def generate_profile_text(uid: str):
    data = USERS.get(uid, default_user_data())
    rank_name, req_xp, req_ideas, _ = get_rank_info(data["rank_id"])
    next_id = data["rank_id"] + 1
    if next_id in RANKS:
        next_name, next_xp, next_ideas, next_type = RANKS[next_id]
        if next_type == "user": progress_text = tr(uid, "profile_next", xp_left=max(0, next_xp-data["xp"]), ideas_left=max(0, next_ideas-data["ideas"]))
        else: progress_text = tr(uid, "profile_next_manual")
    else: progress_text = "Максимальное звание"

    ach_text = tr(uid, "profile_achievements", list="\n".join([f"• {a}" for a in data["achievements"]])) if data["achievements"] else tr(uid, "profile_no_achievements")

    return (
        f"{tr(uid, 'profile_title')}\n{tr(uid, 'profile_nick', nick=data.get('nickname') or 'Не задан')}\n{tr(uid, 'profile_id', uid=uid)}\n\n"
        f"{tr(uid, 'profile_rank', rank=rank_name)}\n{tr(uid, 'profile_xp', xp=data['xp'])}\n"
        f"{tr(uid, 'profile_stats', battles=data.get('battles',0), wins=data.get('wins',0), losses=data.get('losses',0), downloads=data['downloads'], ideas=data['ideas'], questions=data['questions'], bans=data['bans'])}\n"
        f"{tr(uid, 'profile_tank', tank=data.get('selected_tank', 'FV215B 183'))}\n{progress_text}\n\n{ach_text}"
    )

def get_profile_kb(uid: str):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⚔️ Бои", callback_data="battle_menu")],
        [InlineKeyboardButton(text=tr(uid, "shop_btn"), callback_data="shop_menu")],
        [InlineKeyboardButton(text="🎉 Ивент", callback_data="event_menu")],
        [InlineKeyboardButton(text=tr(uid, "btn_friends"), callback_data="friends_menu")],
        [InlineKeyboardButton(text=tr(uid, "btn_invite"), callback_data="invite_friend")]
    ])

# --- ХЕНДЛЕРЫ ПРОФИЛЯ ---
@dp.message(Command("profile"))
async def cmd_profile(message: Message, state: FSMContext):
    await state.clear()
    if await check_ban_and_block(message): return
    uid = str(message.from_user.id)
    if uid not in USERS: return
    await message.answer(await generate_profile_text(uid), parse_mode="HTML", reply_markup=get_profile_kb(uid))

@dp.message(F.text.in_([LOCALES["ru"]["btn_profile"], LOCALES["be"]["btn_profile"], LOCALES["en"]["btn_profile"]]))
async def btn_profile_click(message: Message, state: FSMContext):
    await cmd_profile(message, state)

@dp.callback_query(F.data == "back_to_profile")
async def cb_back_to_profile(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.answer()
    await callback.message.edit_text(await generate_profile_text(str(callback.from_user.id)), parse_mode="HTML", reply_markup=get_profile_kb(str(callback.from_user.id)))

# --- ДРУЗЬЯ ---
@dp.callback_query(F.data == "friends_menu")
async def cb_friends_menu(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    uid = str(callback.from_user.id)
    data = USERS[uid]
    text = tr(uid, "friends_title")
    kb = InlineKeyboardMarkup(inline_keyboard=[])
    if data.get("friend_requests"):
        text += tr(uid, "friends_requests") + "\n"
        for req_uid in data["friend_requests"]:
            kb.inline_keyboard.append([InlineKeyboardButton(text=f"✅ {get_display_name(req_uid)}", callback_data=f"friend_accept_{req_uid}"), InlineKeyboardButton(text="❌", callback_data=f"friend_decline_{req_uid}")])
    text += tr(uid, "friends_list") + "\n"
    if data.get("friends"):
        for f_uid in data["friends"]: kb.inline_keyboard.append([InlineKeyboardButton(text=f"💬 {get_display_name(f_uid)}", callback_data=f"friend_msg_{f_uid}")])
    else: text += tr(uid, "friends_empty")
    kb.inline_keyboard.append([InlineKeyboardButton(text=tr(uid, "btn_back"), callback_data="back_to_profile")])
    await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    await callback.answer()

@dp.callback_query(F.data.startswith("friend_accept_"))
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
        try: await bot.send_message(int(req_uid), f"✅ {get_display_name(uid)} принял твою заявку в друзья!")
        except: pass
    await cb_friends_menu(callback, state)

@dp.callback_query(F.data.startswith("friend_decline_"))
async def cb_friend_decline(callback: CallbackQuery, state: FSMContext):
    uid = str(callback.from_user.id)
    req_uid = callback.data.replace("friend_decline_", "")
    if req_uid in USERS[uid].get("friend_requests", []):
        USERS[uid]["friend_requests"].remove(req_uid)
        save_users()
        await callback.answer(tr(uid, "friend_req_decline"), show_alert=True)
    await cb_friends_menu(callback, state)

@dp.callback_query(F.data.startswith("friend_req_"))
async def cb_friend_req(callback: CallbackQuery):
    sender_uid = str(callback.from_user.id)
    target_uid = callback.data.replace("friend_req_", "")
    if target_uid == sender_uid: await callback.answer("Это ты сам!", show_alert=True); return
    target_data = USERS.get(target_uid)
    if not target_data: await callback.answer("Игрок не найден", show_alert=True); return
    if sender_uid in target_data.get("friends", []): await callback.answer("Вы уже друзья!", show_alert=True); return
    if sender_uid in target_data.get("friend_requests", []): await callback.answer("Заявка уже отправлена!", show_alert=True); return
    target_data.setdefault("friend_requests", []).append(sender_uid)
    save_users()
    try: await bot.send_message(int(target_uid), f"🔔 Тебе пришла заявка в друзья от <b>{get_display_name(sender_uid)}</b>!\nЗайди в Профиль -> Друзья.", parse_mode="HTML")
    except: pass
    await callback.answer(tr(sender_uid, "friend_req_sent"), show_alert=True)

@dp.callback_query(F.data.startswith("friend_msg_"))
async def cb_friend_msg(callback: CallbackQuery, state: FSMContext):
    target_uid = callback.data.replace("friend_msg_", "")
    await state.set_state(UserState.awaiting_friend_msg)
    await state.update_data(friend_target=target_uid)
    await callback.message.answer(tr(str(callback.from_user.id), "friend_msg_prompt", name=get_display_name(target_uid)), parse_mode="HTML")
    await callback.answer()

@dp.message(UserState.awaiting_friend_msg)
async def process_friend_msg(message: Message, state: FSMContext):
    data = await state.get_data()
    target_uid = data.get("friend_target")
    uid = str(message.from_user.id)
    await state.clear()
    if not target_uid: return
    try:
        await bot.send_message(int(target_uid), tr(target_uid, "friend_msg_received", name=get_display_name(uid), text=message.text), parse_mode="HTML")
        await message.answer(tr(uid, "friend_msg_sent"), reply_markup=get_main_keyboard(uid))
        if "social" not in USERS[uid]["achievements"]:
            USERS[uid]["achievements"].append("social"); save_users()
    except:
        await message.answer("Не удалось отправить (возможно, пользователь заблокировал бота).", reply_markup=get_main_keyboard(uid))

# =========================================================
# ВСТАВЬ СЮДА ВСЕ ОСТАЛЬНЫЕ CALLBACK_QUERY И ХЕНДЛЕРЫ
# (Магазин, Контейнеры, Бои, Моды, Помощь, Обратная связь, 
#  Пасхалки, Обработка документов и т.д.)
# Они берут данные из USERS, TANKS_DB, save_users, которые уже импортированы выше.
# =========================================================

# Пример обработки магазина (ты можешь оставить свой старый код, он будет работать):
@dp.callback_query(F.data == "shop_menu")
async def cb_shop_menu(callback: CallbackQuery):
    uid = str(callback.from_user.id)
    data = USERS.get(uid, default_user_data())
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🛒 Танки", callback_data="shop_tanks_menu")],
        [InlineKeyboardButton(text="📦 Контейнеры", callback_data="shop_containers_menu")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_profile")]
    ])
    await callback.message.edit_text(tr(uid, "shop_title", xp=data["xp"]) + "\n\nВыбери раздел:", parse_mode="HTML", reply_markup=kb)
    await callback.answer()

# ... и так далее ...

# --- ПАСХАЛКИ И НЕИЗВЕСТНЫЙ ТЕКСТ ---
@dp.message(F.text)
async def easter_egg_handler(message: Message, state: FSMContext):
    if message.text.startswith("/"): return
    if await state.get_state() is not None: return
    uid = str(message.from_user.id)
    if is_banned(uid)[0]:
        kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=tr(uid, "appeal_btn"), callback_data="appeal_ban")]])
        await message.answer(tr(uid, "banned_bot_text"), reply_markup=kb); return
    if uid not in USERS or not USERS[uid].get("lang"): return
    
    text_lower = message.text.strip().lower()
    if text_lower in EASTER_EGGS: await message.answer(EASTER_EGGS[text_lower], reply_markup=get_main_keyboard(uid)); return
    for trigger, reply in EASTER_EGGS.items():
        if len(trigger) >= 3 and trigger in text_lower:
            await message.answer(reply, reply_markup=get_main_keyboard(uid)); return
            
    if "сломай" in text_lower or "взломай" in text_lower or "hack" in text_lower or "break" in text_lower:
        hits = EASTER_EGG_HITS.get(uid, 0) + 1
        EASTER_EGG_HITS[uid] = hits
        if hits >= 3: await message.answer(tr(uid, "break_hard_text"), reply_markup=get_main_keyboard(uid))
        else: await message.answer(tr(uid, "break_soft_text"), reply_markup=get_main_keyboard(uid))
        return
        
    is_gibberish = False
    if len(text_lower) > 50 and " " not in text_lower: is_gibberish = True
    elif len(text_lower) < 3 or text_lower.isdigit() or not any(c.isalpha() for c in text_lower): is_gibberish = True
    replies_key = "gibberish" if is_gibberish else "fallback"
    user_lang = USERS.get(uid, {}).get("lang") or "ru"
    lang_fallbacks = FALLBACKS.get(user_lang, FALLBACKS.get("ru", {}))
    replies_list = lang_fallbacks.get(replies_key, ["Ошибка загрузки фраз"])
    await message.answer(random.choice(replies_list), reply_markup=get_main_keyboard(uid))

@dp.message()
async def unknown_media(message: Message, state: FSMContext):
    if await state.get_state() is not None: return
    if GROUP_ID_VALUE and str(message.chat.id) == str(GROUP_ID_VALUE): return
    uid = str(message.from_user.id)
    if is_banned(uid)[0]: return
    if uid not in USERS or not USERS[uid].get("lang"): return
    await message.answer(tr(uid, "unknown_media_text"), reply_markup=get_main_keyboard(uid))

async def main():
    logger.info("Bot started")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())

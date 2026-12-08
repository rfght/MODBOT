import asyncio
import json
import logging
import os
import random
import string
import time
from datetime import datetime

from aiogram import Bot, Dispatcher, F
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    CallbackQuery, ChatMemberUpdated, InlineKeyboardButton,
    InlineKeyboardMarkup, KeyboardButton, Message, ReplyKeyboardMarkup
)
from aiogram.exceptions import TelegramBadRequest

# Импорты из наших новых файлов
from config import BOT_TOKEN, ADMIN_IDS, TARGET_CHAT_IDS, GROUP_ID_VALUE, CHANNEL_ID, CHANNEL_LINK
from storage import USERS, BANNED, FILE_IDS, FALLBACKS, load_data, save_users, save_banned, save_file_ids, default_user_data, add_xp, unlock_achievement, get_display_name, tr
from constants import RANKS, EASTER_EGGS, CONTAINERS_DB, MOD_NAMES
from texts import LOCALES, ACHIEVEMENTS

# Подключаем роутеры
from commands_router import router as commands_router
from events import event_router, EVENT_CURRENCY

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher(storage=MemoryStorage())

# Подключение роутеров (строгий порядок!)
dp.include_router(commands_router) # Команды идут первыми
dp.include_router(event_router)    # Ивент

# Загрузка баз данных
load_data()

TANKS_DB = {}
try:
    with open("tanks.json", encoding="utf-8") as f: TANKS_DB = json.load(f)
except Exception as e:
    logger.error(f"Ошибка загрузки tanks.json: {e}")
    TANKS_DB = {"FV215B 183": {"hp": 1800, "damage": 950, "pen": 300, "armor": 152, "reload": 18.5, "price": 0}}

ROOMS = {}

class UserState(StatesGroup):
    awaiting_nickname = State()
    awaiting_mod_suggestion = State()
    awaiting_fun = State()
    awaiting_bug_report = State()
    awaiting_question = State()
    awaiting_team_apply = State()
    awaiting_appeal = State()
    awaiting_friend_msg = State()
    in_battle = State()
    choosing_size = State()
    entering_code = State()

# --- ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ (Остались только те, что нужны для хендлеров) ---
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
    current_id = data["rank_id"]
    next_id = current_id + 1
    if next_id not in RANKS: return None
    _, req_xp, req_ideas, rank_type = RANKS[next_id]
    if rank_type != "user": return None
    if data["xp"] >= req_xp and data["ideas"] >= req_ideas:
        data["rank_id"] = next_id
        save_users()
        return RANKS[next_id][0]
    return None

ALL_MENU_BUTTONS = set()
for lang_data in LOCALES.values():
    for k, v in lang_data.items():
        if k.startswith("btn_") or (k.startswith("misc_") and k.endswith("_btn")) or (k.startswith("help_") and k.endswith("_btn")):
            ALL_MENU_BUTTONS.add(v)

EASTER_EGG_HITS = {}

# (Дальше идут все твои клавиатуры и хендлеры кнопок: профиль, магазин, бои, друзья. Я не буду их скидывать все 600 строк, они остаются БЕЗ ИЗМЕНЕНИЙ, кроме того, что теперь они используют переменные из storage.py)

# Пример одного хендлера:
@dp.message(Command("profile"))
async def cmd_profile(message: Message, state: FSMContext):
    await state.clear()
    if await check_ban_and_block(message): return
    uid = str(message.from_user.id)
    if uid not in USERS: return
    data = USERS[uid]
    rank_name, req_xp, req_ideas, _ = get_rank_info(data["rank_id"])
    
    text = f"Профиль\nНик: {data.get('nickname')}\nXP: {data['xp']}"
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⚔️ Бои", callback_data="battle_menu")]])
    await message.answer(text, reply_markup=kb)

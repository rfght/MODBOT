from datetime import datetime
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message

from config import (
    BANNED,
    CHANNEL_ID,
    FILE_IDS,
    RANKS,
    TARGET_CHAT_IDS,
    USERS,
    bot,
    default_user_data,
    logger,
    save_banned,
    save_users,
)
from texts import ACHIEVEMENTS, LOCALES


def get_rank_info(rank_id: int):
    return RANKS.get(rank_id, RANKS[1])


def check_rank_up(user_id: str):
    data = USERS.get(user_id)
    if not data:
        return None
    current_id = data["rank_id"]
    next_id = current_id + 1
    if next_id not in RANKS:
        return None
    _, req_xp, req_ideas, rank_type = RANKS[next_id]
    if rank_type != "user":
        return None
    if data["xp"] >= req_xp and data["ideas"] >= req_ideas:
        data["rank_id"] = next_id
        save_users()
        return RANKS[next_id][0]
    return None


def add_xp(user_id: str, amount: int):
    if user_id not in USERS:
        USERS[user_id] = default_user_data()
    USERS[user_id]["xp"] += amount
    save_users()


def unlock_achievement(user_id: str, ach_key: str):
    data = USERS.get(user_id)
    if data and ach_key not in data["achievements"]:
        data["achievements"].append(ach_key)
        save_users()
        return ACHIEVEMENTS.get(ach_key)
    return None


def get_display_name(uid: str) -> str:
    user = USERS.get(str(uid), {})
    nick = user.get("nickname")
    if nick:
        return nick
    return f"Танкист_{str(uid)[-4:]}"


def tr(user_id: str, key: str, **kwargs) -> str:
    data = USERS.get(user_id)
    lang = data["lang"] if data and data.get("lang") else "ru"
    text = LOCALES.get(lang, LOCALES["ru"]).get(key, f"[{key}]")
    return text.format(**kwargs) if kwargs else text


def is_banned(user_id: str) -> tuple[bool, dict]:
    if user_id not in BANNED:
        return False, {}
    info = BANNED[user_id]
    until_str = info.get("until", "")
    if until_str == "never":
        return True, info
    try:
        until = datetime.strptime(until_str, "%Y-%m-%d %H:%M:%S")
    except Exception:
        return False, {}
    if datetime.now() >= until:
        del BANNED[user_id]
        save_banned()
        return False, {}
    return True, info


async def check_ban_and_block(message: Message) -> bool:
    uid = str(message.from_user.id)
    banned, _ = is_banned(uid)
    if banned:
        kb = InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text=tr(uid, "appeal_btn"), callback_data="appeal_ban")]]
        )
        await message.answer(tr(uid, "banned_bot_text"), reply_markup=kb)
        return True
    return False


def find_file_id(base_name: str):
    base_lower = base_name.lower()
    if base_name in FILE_IDS:
        return base_name, FILE_IDS[base_name]
    for stored_name, file_id in FILE_IDS.items():
        if stored_name.rsplit(".", 1)[0].lower() == base_lower:
            return stored_name, file_id
    return None


async def check_subscription(user_id: int) -> bool:
    if not CHANNEL_ID:
        return True
    try:
        member = await bot.get_chat_member(chat_id=CHANNEL_ID, user_id=user_id)
        if member.status in ["creator", "administrator", "member"]:
            return True
    except TelegramBadRequest as e:
        logger.error(f"Ошибка проверки подписки: {e}")
    return False


async def send_mod_file(chat_id: int, base_name: str, reply_markup=None):
    result = find_file_id(base_name)
    if not result:
        await bot.send_message(chat_id, tr(str(chat_id), "unavailable_text"))
        return
    _, file_id = result
    await bot.send_document(chat_id, file_id, reply_markup=reply_markup)


async def forward_to_admins(message: Message, header: str):
    if not TARGET_CHAT_IDS:
        return
    for chat_id in TARGET_CHAT_IDS:
        try:
            await bot.send_message(chat_id, header, parse_mode="HTML")
            await message.forward(chat_id)
        except Exception as exc:
            logger.error(f"Не удалось отправить в {chat_id}. Ошибка: {exc}")

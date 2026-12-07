import datetime
import json
import os
import random
from aiogram import Router, F
from aiogram.filters import Command
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup

EVENT_NAME = "Операция «Наследие»"
EVENT_CURRENCY = "Жетоны Наследия"

START_DATE = datetime.datetime.now()
END_DATE = START_DATE + datetime.timedelta(days=25)

EVENT_REWARDS = [
    {"id": 1, "name": "2000 XP", "cost": 20, "type": "xp", "value": 2000},
    {"id": 2, "name": "Контейнер «Хлам»", "cost": 35, "type": "container", "value": "trash"},
    {"id": 3, "name": "3000 XP", "cost": 45, "type": "xp", "value": 3000},
    {"id": 4, "name": "Контейнер «Хлам»", "cost": 55, "type": "container", "value": "trash"},
    {"id": 5, "name": "5000 XP", "cost": 100, "type": "xp", "value": 5000},
    {"id": 6, "name": "Pz.Kpfw. VII", "cost": 250, "type": "tank", "value": "Pz.Kpfw. VII"}
]

TOTAL_COST = sum(r["cost"] for r in EVENT_REWARDS)

USERS_PATH = "users.json"
TANKS_PATH = "tanks.json"
ADMINS_ENV = os.getenv("ADMIN_IDS") or os.getenv("TELEGRAM_ADMIN_ID") or ""


def get_tokens_for_battle(win: bool, damage: int) -> int:
    if win:
        if damage > 1000: return 3
        elif damage > 500: return 2
        else: return 1
    else:
        if damage > 1000: return 1
        return 0


# ---------- работа с users.json напрямую ----------
def _load_users() -> dict:
    if not os.path.exists(USERS_PATH):
        return {}
    try:
        with open(USERS_PATH, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _save_users(users: dict) -> None:
    tmp = USERS_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(users, f, ensure_ascii=False)
    os.replace(tmp, USERS_PATH)


def _load_tanks() -> dict:
    if not os.path.exists(TANKS_PATH):
        return {}
    try:
        with open(TANKS_PATH, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _admin_ids() -> list:
    result = []
    for part in ADMINS_ENV.split(","):
        part = part.strip()
        if part.isdigit():
            result.append(int(part))
    return result


def _ensure_user(users: dict, uid: str) -> dict:
    if uid not in users or not isinstance(users[uid], dict):
        users[uid] = {}
    u = users[uid]
    u.setdefault("event_tokens", 0)
    u.setdefault("event_claimed", [])
    u.setdefault("tanks", ["FV215B 183"])
    u.setdefault("xp", 0)
    return u


# ---------- роутер ----------
event_router = Router()


async def _render_event(callback: CallbackQuery):
    users = _load_users()
    uid = str(callback.from_user.id)
    u = _ensure_user(users, uid)
    _save_users(users)  # чтобы поля точно появились на диске

    tokens = u.get("event_tokens", 0)
    claimed = u.get("event_claimed", [])

    progress_ratio = min(1.0, tokens / TOTAL_COST)
    filled = int(progress_ratio * 10)
    bar = "🟩" * filled + "⬜" * (10 - filled)

    chain_text = "<b>Цепочка наград:</b>\n"
    for i, reward in enumerate(EVENT_REWARDS):
        is_claimed = reward["id"] in claimed
        prefix = "✅" if is_claimed else "▫️"
        status = " (получено)" if is_claimed else f" — {reward['cost']} 🎫"
        chain_text += f"{prefix} {i+1}. {reward['name']}{status}\n"
        if i < len(EVENT_REWARDS) - 1:
            chain_text += "   ⬇️\n"

    kb = InlineKeyboardMarkup(inline_keyboard=[])
    accumulated_cost = 0
    available_to_claim = []

    for reward in EVENT_REWARDS:
        if reward["id"] not in claimed:
            if tokens >= (accumulated_cost + reward["cost"]):
                accumulated_cost += reward["cost"]
                available_to_claim.append(reward["id"])
            else:
                break

    if available_to_claim:
        if len(available_to_claim) > 1:
            kb.inline_keyboard.append([InlineKeyboardButton(
                text=f"🎁 Забрать награды №{available_to_claim[0]}–{available_to_claim[-1]}",
                callback_data="event_claim_all"
            )])
        else:
            kb.inline_keyboard.append([InlineKeyboardButton(
                text=f"🎁 Забрать награду №{available_to_claim[0]}",
                callback_data=f"event_claim_{available_to_claim[0]}"
            )])

    kb.inline_keyboard.append([InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_profile")])

    time_left = END_DATE - datetime.datetime.now()
    days_left = max(0, time_left.days)

    text = (
        f"🏆 <b>{EVENT_NAME}</b>\n"
        f"<i>До конца ивента: {days_left} дней</i>\n\n"
        f"Твои {EVENT_CURRENCY}: <b>{tokens}</b> / {TOTAL_COST}\n"
        f"{bar}  {int(progress_ratio*100)}%\n\n"
        f"{chain_text}\n"
        f"<i>За победу в бою ты получаешь от 1 до 3 {EVENT_CURRENCY}, за поражение 0–1 (зависит от урона).</i>"
    )
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=kb)


@event_router.callback_query(F.data == "event_menu")
async def cb_event_menu(callback: CallbackQuery):
    await _render_event(callback)
    await callback.answer()


@event_router.callback_query(F.data.startswith("event_claim_"))
async def cb_event_claim(callback: CallbackQuery):
    users = _load_users()
    tanks_db = _load_tanks()
    uid = str(callback.from_user.id)
    u = _ensure_user(users, uid)

    target_id = callback.data.replace("event_claim_", "")

    claimed = u.get("event_claimed", [])
    tokens = u.get("event_tokens", 0)
    accumulated_cost = 0

    rewards_to_claim = []
    if target_id == "all":
        for reward in EVENT_REWARDS:
            if reward["id"] not in claimed:
                if tokens >= (accumulated_cost + reward["cost"]):
                    accumulated_cost += reward["cost"]
                    rewards_to_claim.append(reward)
                else:
                    break
    else:
        try:
            tid = int(target_id)
        except ValueError:
            await callback.answer("Некорректная награда.", show_alert=True)
            return
        for reward in EVENT_REWARDS:
            if reward["id"] == tid and tid not in claimed:
                if tokens >= reward["cost"]:
                    accumulated_cost = reward["cost"]
                    rewards_to_claim.append(reward)
                break

    if not rewards_to_claim:
        await callback.answer("Недостаточно жетонов или награда уже получена.", show_alert=True)
        return

    text_parts = []
    for reward in rewards_to_claim:
        u["event_claimed"].append(reward["id"])

        if reward["type"] == "xp":
            u["xp"] = u.get("xp", 0) + reward["value"]
            text_parts.append(f"• +{reward['value']} XP")

        elif reward["type"] == "container":
            low_level_tanks = [
                name for name, stats in tanks_db.items()
                if stats.get("price", 0) < 1000
            ]
            if not low_level_tanks:
                u["xp"] = u.get("xp", 0) + 1000
                text_parts.append("• Контейнер оказался пуст (компенсация +1000 XP)")
            else:
                tank_name = random.choice(low_level_tanks)
                if tank_name in u.get("tanks", []):
                    u["xp"] = u.get("xp", 0) + 300
                    text_parts.append(f"• Из контейнера выпал {tank_name} (уже есть) → +300 XP")
                else:
                    u.setdefault("tanks", []).append(tank_name)
                    text_parts.append(f"• Из контейнера выпал {tank_name}!")

        elif reward["type"] == "tank":
            if reward["value"] in u.get("tanks", []):
                u["xp"] = u.get("xp", 0) + 1000
                text_parts.append(f"• {reward['value']} (уже есть) → +1000 XP")
            else:
                u.setdefault("tanks", []).append(reward["value"])
                text_parts.append(f"• {reward['value']} добавлен в ангар!")

    u["event_tokens"] = max(0, tokens - accumulated_cost)
    _save_users(users)

    await callback.answer("Награды получены!", show_alert=True)

    result_text = "🎉 <b>Награды получены:</b>\n" + "\n".join(text_parts)
    await callback.message.answer(result_text, parse_mode="HTML")

    # перерисовать экран ивента
    await _render_event(callback)


@event_router.message(Command("testevent"))
async def cmd_test_event(message):
    if message.from_user.id not in _admin_ids():
        return

    args = message.text.split()
    amount = 255
    if len(args) > 1:
        try:
            amount = int(args[1])
        except ValueError:
            await message.answer("❌ Использование: `/testevent <количество>`", parse_mode="Markdown")
            return

    users = _load_users()
    uid = str(message.from_user.id)
    u = _ensure_user(users, uid)
    u["event_tokens"] = u.get("event_tokens", 0) + amount
    _save_users(users)

    await message.answer(
        f"✅ Тебе начислено <b>{amount}</b> {EVENT_CURRENCY}.\n"
        f"Твой баланс: <b>{u['event_tokens']}</b>",
        parse_mode="HTML"
    )


@event_router.message(Command("reset_event"))
async def cmd_reset_event(message):
    if message.from_user.id not in _admin_ids():
        return
    users = _load_users()
    uid = str(message.from_user.id)
    u = _ensure_user(users, uid)
    u["event_tokens"] = 0
    u["event_claimed"] = []
    _save_users(users)
    await message.answer("✅ Твой прогресс ивента полностью сброшен.")

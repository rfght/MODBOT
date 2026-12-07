import datetime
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

event_router = Router()

# --- ОТРИСОВКА МЕНЮ ИВЕНТА ---
async def _render_event(callback: CallbackQuery):
    from bot import USERS

    uid = str(callback.from_user.id)
    data = USERS.get(uid, {})

    tokens = data.get("event_tokens", 0)
    claimed = data.get("event_claimed", [])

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
    from bot import USERS, add_xp, TANKS_DB, save_users

    uid = str(callback.from_user.id)
    data = USERS.get(uid, {})
    target_id = callback.data.replace("event_claim_", "")

    claimed = data.get("event_claimed", [])
    tokens = data.get("event_tokens", 0)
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
            target_id = int(target_id)
        except ValueError:
            await callback.answer("Некорректная награда.", show_alert=True)
            return
        for reward in EVENT_REWARDS:
            if reward["id"] == target_id and target_id not in claimed:
                if tokens >= reward["cost"]:
                    accumulated_cost = reward["cost"]
                    rewards_to_claim.append(reward)
                break

    if not rewards_to_claim:
        await callback.answer("Недостаточно жетонов или награда уже получена.", show_alert=True)
        return

    text_parts = []
    for reward in rewards_to_claim:
        data["event_claimed"].append(reward["id"])

        if reward["type"] == "xp":
            add_xp(uid, reward["value"])
            text_parts.append(f"• +{reward['value']} XP")

        elif reward["type"] == "container":
            low_level_tanks = [name for name, stats in TANKS_DB.items() if stats.get("price", 0) < 1000]
            if not low_level_tanks:
                add_xp(uid, 1000)
                text_parts.append("• Контейнер оказался пуст (компенсация +1000 XP)")
            else:
                tank_name = random.choice(low_level_tanks)
                if tank_name in data.get("tanks", []):
                    add_xp(uid, 300)
                    text_parts.append(f"• Из контейнера выпал {tank_name} (уже есть) → +300 XP")
                else:
                    data.setdefault("tanks", []).append(tank_name)
                    text_parts.append(f"• Из контейнера выпал {tank_name}!")

        elif reward["type"] == "tank":
            if reward["value"] in data.get("tanks", []):
                add_xp(uid, 1000)
                text_parts.append(f"• {reward['value']} (уже есть) → +1000 XP")
            else:
                data.setdefault("tanks", []).append(reward["value"])
                text_parts.append(f"• {reward['value']} добавлен в ангар!")

    data["event_tokens"] = max(0, tokens - accumulated_cost)
    save_users()

    await callback.answer("Награды получены!", show_alert=True)

    result_text = "🎉 <b>Награды получены:</b>\n" + "\n".join(text_parts)
    await callback.message.answer(result_text, parse_mode="HTML")
    await _render_event(callback)

# --- КОМАНДЫ (С ИСПРАВЛЕННЫМ ИМПОРТОМ) ---
@event_router.message(Command("testevent"))
async def cmd_test_event(message):
    try:
        from bot import USERS, ADMIN_IDS, save_users
    except Exception as e:
        await message.answer(f"❌ Ошибка импорта из bot.py: {e}")
        return

    if message.from_user.id not in ADMIN_IDS:
        await message.answer(f"⛔ Тебя нет в ADMIN_IDS бота.\nТвой ID: {message.from_user.id}\nСписок админов: {ADMIN_IDS}")
        return

    args = message.text.split()
    amount = 255
    if len(args) > 1:
        try:
            amount = int(args[1])
        except ValueError:
            await message.answer("❌ Использование: `/testevent <количество>`", parse_mode="Markdown")
            return

    uid = str(message.from_user.id)
    if uid not in USERS:
        await message.answer("❌ Тебя нет в базе users.json. Напиши /start")
        return

    USERS[uid]["event_tokens"] = USERS[uid].get("event_tokens", 0) + amount
    save_users()
    await message.answer(f"✅ Тебе начислено <b>{amount}</b> {EVENT_CURRENCY}.\nТвой баланс: <b>{USERS[uid]['event_tokens']}</b>", parse_mode="HTML")

@event_router.message(Command("reset_event"))
async def cmd_reset_event(message):
    try:
        from bot import USERS, ADMIN_IDS, save_users
    except Exception as e:
        await message.answer(f"❌ Ошибка импорта: {e}")
        return

    if message.from_user.id not in ADMIN_IDS:
        return
        
    uid = str(message.from_user.id)
    if uid in USERS:
        USERS[uid]["event_tokens"] = 0
        USERS[uid]["event_claimed"] = []
        save_users()
        await message.answer("✅ Твой прогресс ивента полностью сброшен.")
    else:
        await message.answer("❌ Тебя нет в базе users.json.")

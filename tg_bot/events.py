import datetime
from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup

from config import ADMIN_IDS, CONTAINERS_DB, USERS, default_user_data, save_users
from utils import add_credits, add_gold, add_to_storage

EVENT_NAME = "Операция «Наследие»"
EVENT_CURRENCY = "Жетоны Наследия"

START_DATE = datetime.datetime.now()
END_DATE = START_DATE + datetime.timedelta(days=25)

EVENT_REWARDS = [
    {"id": 1, "name": "150 Золота", "cost": 15, "type": "gold", "value": 150},
    {"id": 2, "name": "🗑 Контейнер «Хлам»", "cost": 25, "type": "container", "value": "trash"},
    {"id": 3, "name": "200 Золота", "cost": 35, "type": "gold", "value": 200},
    {"id": 4, "name": " 2 500 Кредитов", "cost": 45, "type": "credits", "value": 2500},
    {"id": 5, "name": " Контейнер «Резерв»", "cost": 60, "type": "container", "value": "reserve"},
    {"id": 6, "name": "250 Золота", "cost": 75, "type": "gold", "value": 250},
    {"id": 7, "name": " Контейнер «Трофей»", "cost": 95, "type": "container", "value": "trophy"},
    {"id": 8, "name": "300 Золота", "cost": 115, "type": "gold", "value": 300},
    {"id": 9, "name": " Контейнер «Арсенал»", "cost": 140, "type": "container", "value": "arsenal"},
    {"id": 10, "name": "350 Золота + Pz.Kpfw. VII", "cost": 180, "type": "tank_bundle", "value": ("Pz.Kpfw. VII", 350)},
]

TOTAL_COST = sum(r["cost"] for r in EVENT_REWARDS)

CONTAINERS_DB.update({
    "reserve": {
        "name": "📦 Контейнер «Резерв»",
        "tanks": [
            "MS-1", "Pz. II", "M2 Light", "Cruiser II",
            "BT-2", "Pz. III A", "M3 Stuart", "T-26",
        ],
        "weights": {
            "MS-1": 20, "Pz. II": 20, "M2 Light": 20, "Cruiser II": 20,
            "BT-2": 5, "Pz. III A": 5, "M3 Stuart": 5, "T-26": 5,
        },
    },
    "trophy": {
        "name": "📦 Контейнер «Трофей»",
        "tanks": [
            "BT-2", "Pz. III A", "M3 Stuart", "T-26",
            "BT-7", "Pz. III", "M5 Stuart", "SU-76I",
        ],
        "weights": {
            "BT-2": 20, "Pz. III A": 20, "M3 Stuart": 20, "T-26": 20,
            "BT-7": 5, "Pz. III": 5, "M5 Stuart": 5, "SU-76I": 5,
        },
    },
    "arsenal": {
        "name": "📦 Контейнер «Арсенал»",
        "tanks": [
            "MS-1", "Pz. II", "M2 Light", "Cruiser II",
            "BT-2", "Pz. III A", "M3 Stuart", "T-26",
            "BT-7", "Pz. III", "M5 Stuart", "SU-76I",
        ],
        "weights": {
            "MS-1": 10, "Pz. II": 10, "M2 Light": 10, "Cruiser II": 10,
            "BT-2": 15, "Pz. III A": 15, "M3 Stuart": 15, "T-26": 15,
            "BT-7": 3, "Pz. III": 3, "M5 Stuart": 3, "SU-76I": 3,
        },
    },
})

for _r in EVENT_REWARDS:
    if _r["type"] == "container" and _r["value"] not in CONTAINERS_DB:
        raise ValueError(f"Контейнер {_r['value']} не найден в CONTAINERS_DB")

event_router = Router()


async def _render_event(callback: CallbackQuery):
    uid = str(callback.from_user.id)
    data = USERS.get(uid, default_user_data())

    tokens = data.get("event_tokens", 0)
    claimed = data.get("event_claimed") or []

    progress_ratio = min(1.0, tokens / TOTAL_COST)
    filled = int(progress_ratio * 10)
    bar = "🟩" * filled + "⬜" * (10 - filled)

    chain_text = "<b>Цепочка наград:</b>\n"
    for i, reward in enumerate(EVENT_REWARDS):
        is_claimed = reward["id"] in claimed
        prefix = "✅" if is_claimed else "▫️"
        status = " (получено)" if is_claimed else f" — {reward['cost']} 🎫"
        chain_text += f"{prefix} {i + 1}. {reward['name']}{status}\n"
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
            kb.inline_keyboard.append([
                InlineKeyboardButton(
                    text=f"🎁 Забрать награды №{available_to_claim[0]}–{available_to_claim[-1]}",
                    callback_data="event_claim_all",
                )
            ])
        else:
            kb.inline_keyboard.append([
                InlineKeyboardButton(
                    text=f"🎁 Забрать награду №{available_to_claim[0]}",
                    callback_data=f"event_claim_{available_to_claim[0]}",
                )
            ])

    storage = data.get("storage", {})
    total_containers = sum(v for v in storage.values() if v > 0)
    if total_containers > 0:
        kb.inline_keyboard.append([
            InlineKeyboardButton(text=f"📦 Открыть хранилище ({total_containers})", callback_data="storage_menu")
        ])

    kb.inline_keyboard.append([InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_profile")])

    time_left = END_DATE - datetime.datetime.now()
    days_left = max(0, time_left.days)

    text = (
        f"🏆 <b>{EVENT_NAME}</b>\n"
        f"<i>До конца ивента: {days_left} дней</i>\n\n"
        f"Твои {EVENT_CURRENCY}: <b>{tokens}</b> / {TOTAL_COST}\n"
        f"{bar}  {int(progress_ratio * 100)}%\n\n"
        f"{chain_text}\n"
        f"<i>Играй Бои и получай {EVENT_CURRENCY}.</i>"
    )
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=kb)


@event_router.callback_query(F.data == "event_menu")
async def cb_event_menu(callback: CallbackQuery):
    await _render_event(callback)
    await callback.answer()


@event_router.callback_query(F.data.startswith("event_claim_"))
async def cb_event_claim(callback: CallbackQuery):
    uid = str(callback.from_user.id)
    if uid not in USERS:
        USERS[uid] = default_user_data()
    data = USERS[uid]
    target_id = callback.data.replace("event_claim_", "")

    claimed = data.get("event_claimed") or []
    data["event_claimed"] = claimed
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
    got_container = False
    for reward in rewards_to_claim:
        data.setdefault("event_claimed", []).append(reward["id"])

        if reward["type"] == "gold":
            add_gold(uid, reward["value"])
            text_parts.append(f"• +{reward['value']} 🟡 Золота")

        elif reward["type"] == "credits":
            add_credits(uid, reward["value"])
            text_parts.append(f"• +{reward['value']} ⚪ Кредитов")

        elif reward["type"] == "container":
            c_id = reward["value"]
            c_name = CONTAINERS_DB.get(c_id, {}).get("name", "Контейнер")
            add_to_storage(uid, c_id, 1)
            got_container = True
            text_parts.append(f"• {c_name} → отправлен в 📦 <b>Хранилище</b>")

        elif reward["type"] == "tank_bundle":
            tank_name, gold_bonus = reward["value"]
            add_gold(uid, gold_bonus)
            text_parts.append(f"• +{gold_bonus} 🟡 Золота")
            if tank_name in data.get("tanks", []):
                add_gold(uid, 350)
                text_parts.append(f"• {tank_name} (уже в ангаре) → компенсация +350 🟡")
            else:
                data.setdefault("tanks", []).append(tank_name)
                text_parts.append(f"• Танк <b>{tank_name}</b> добавлен в ангар!")

    data["event_tokens"] = max(0, tokens - accumulated_cost)
    save_users()

    await callback.answer("Награды получены!", show_alert=True)
    result_text = "🎉 <b>Награды получены:</b>\n" + "\n".join(text_parts)
    if got_container:
        result_text += "\n\n<i>Открой контейнеры в 📦 Хранилище, чтобы увидеть анимацию и забрать призы!</i>"

    kb = InlineKeyboardMarkup(inline_keyboard=[])
    if got_container:
        kb.inline_keyboard.append([InlineKeyboardButton(text="📦 Перейти в Хранилище", callback_data="storage_menu")])
    kb.inline_keyboard.append([InlineKeyboardButton(text="🔙 К ивенту", callback_data="event_menu")])

    await callback.message.edit_text(result_text, parse_mode="HTML", reply_markup=kb)


@event_router.message(Command("testevent"))
async def cmd_test_event(message):
    if message.from_user.id not in ADMIN_IDS:
        await message.answer(f"⛔ Тебя нет в ADMIN_IDS.\nТвой ID: <code>{message.from_user.id}</code>\nСписок: <code>{ADMIN_IDS}</code>")
        return

    args = message.text.split()
    amount = 800
    if len(args) > 1:
        try:
            amount = int(args[1])
        except ValueError:
            await message.answer("❌ Использование: <code>/testevent &lt;количество&gt;</code>")
            return

    uid = str(message.from_user.id)
    if uid not in USERS:
        USERS[uid] = default_user_data()

    USERS[uid]["event_tokens"] = USERS[uid].get("event_tokens", 0) + amount
    save_users()
    await message.answer(
        f"✅ Тебе начислено <b>{amount}</b> {EVENT_CURRENCY}.\nБаланс: <b>{USERS[uid]['event_tokens']}</b>"
    )


@event_router.message(Command("reset_event"))
async def cmd_reset_event(message):
    if message.from_user.id not in ADMIN_IDS:
        await message.answer(f"⛔ Тебя нет в ADMIN_IDS. Список: <code>{ADMIN_IDS}</code>")
        return

    uid = str(message.from_user.id)
    if uid in USERS:
        USERS[uid]["event_tokens"] = 0
        USERS[uid]["event_claimed"] = []
        save_users()
        await message.answer("✅ Твой прогресс ивента полностью сброшен.")
    else:
        await message.answer("❌ Тебя нет в базе users.json.")

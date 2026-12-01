import datetime
from aiogram import Router, F
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup

# --- НАСТРОЙКИ ИВЕНТА (меняешь только здесь) ---
EVENT_NAME = "Операция «Наследие»"
EVENT_CURRENCY = "Жетоны Наследия"

START_DATE = datetime.datetime.now()
END_DATE = START_DATE + datetime.timedelta(days=25)

# Цепочка наград (сумма cost = 255)
EVENT_REWARDS = [
    {"id": 1, "name": "2000 XP", "cost": 20, "type": "xp", "value": 2000},
    {"id": 2, "name": "Контейнер (шанс танка)", "cost": 35, "type": "container", "value": "premium"},
    {"id": 3, "name": "3000 XP", "cost": 45, "type": "xp", "value": 3000},
    {"id": 4, "name": "Контейнер (шанс танка)", "cost": 55, "type": "container", "value": "premium"},
    {"id": 5, "name": "5000 XP", "cost": 100, "type": "xp", "value": 5000},
    {"id": 6, "name": "Pz.Kpfw. VII", "cost": 0, "type": "tank", "value": "Pz.Kpfw. VII"},
]


# --- НАГРАДЫ ЗА БОЙ ---
def get_tokens_for_battle(win: bool, damage: int) -> int:
    if win:
        if damage > 1000:
            return 3
        elif damage > 500:
            return 2
        else:
            return 1
    else:
        if damage > 1000:
            return 1
        return 0


def _grant_reward(uid: str, data: dict, reward: dict, add_xp) -> None:
    reward_type = reward.get("type")
    value = reward.get("value")

    if reward_type == "xp":
        add_xp(uid, value)
    elif reward_type == "tank":
        data.setdefault("tanks", []).append(value)
    elif reward_type == "container":
        data.setdefault("containers", []).append(value)


# --- РОУТЕР ИВЕНТА ---
event_router = Router(name="events")


@event_router.callback_query(F.data == "event_menu")
async def cb_event_menu(callback: CallbackQuery):
    from bot import USERS

    uid = str(callback.from_user.id)
    data = USERS.setdefault(uid, {})

    claimed = data.setdefault("event_claimed", [])
    tokens = data.get("event_tokens", 0)

    chain_text = "<b>Цепочка наград:</b>\n"
    for i, reward in enumerate(EVENT_REWARDS):
        is_claimed = reward["id"] in claimed
        prefix = "✅" if is_claimed else "▫️"
        chain_text += f"{prefix} {i + 1}. {reward['name']} ({reward['cost']} жетонов)\n"
        if i < len(EVENT_REWARDS) - 1:
            chain_text += "⬇️\n"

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
                    text=f"Забрать №{available_to_claim[0]}-{available_to_claim[-1]}",
                    callback_data="event_claim_all",
                )
            ])
        else:
            kb.inline_keyboard.append([
                InlineKeyboardButton(
                    text=f"Забрать №{available_to_claim[0]}",
                    callback_data=f"event_claim_{available_to_claim[0]}",
                )
            ])

    kb.inline_keyboard.append([InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_profile")])

    time_left = END_DATE - datetime.datetime.now()
    days_left = max(0, time_left.days)

    text = (
        f"🎉 <b>{EVENT_NAME}</b>\n\n"
        f"До конца ивента: {days_left} дней\n"
        f"Твои {EVENT_CURRENCY}: <b>{tokens}</b>\n\n"
        f"{chain_text}\n"
        f"<i>За победу в бою ты получаешь от 1 до 3 {EVENT_CURRENCY}, за поражение 0-1.</i>"
    )
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=kb)
    await callback.answer()


@event_router.callback_query(F.data.startswith("event_claim_"))
async def cb_event_claim(callback: CallbackQuery):
    from bot import USERS, save_users, add_xp

    uid = str(callback.from_user.id)
    data = USERS.setdefault(uid, {})
    claimed = data.setdefault("event_claimed", [])
    tokens = data.get("event_tokens", 0)

    target_id = callback.data.replace("event_claim_", "", 1)

    if target_id == "all":
        accumulated_cost = 0
        claimed_any = False

        for reward in EVENT_REWARDS:
            if reward["id"] not in claimed:
                if tokens >= (accumulated_cost + reward["cost"]):
                    accumulated_cost += reward["cost"]
                    claimed.append(reward["id"])
                    _grant_reward(uid, data, reward, add_xp)
                    claimed_any = True
                else:
                    break

        if claimed_any:
            data["event_tokens"] = max(0, tokens - accumulated_cost)
            save_users()
            await callback.answer("Все доступные награды получены!", show_alert=True)
        else:
            await callback.answer("Нет доступных для получения наград.", show_alert=True)
    else:
        try:
            numeric_id = int(target_id)
        except ValueError:
            await callback.answer("Некорректный ID награды.", show_alert=True)
            return

        for reward in EVENT_REWARDS:
            if reward["id"] == numeric_id and numeric_id not in claimed:
                if tokens >= reward["cost"]:
                    data["event_tokens"] = max(0, tokens - reward["cost"])
                    claimed.append(reward["id"])
                    _grant_reward(uid, data, reward, add_xp)
                    save_users()
                    await callback.answer(f"Награда {reward['name']} получена!", show_alert=True)
                else:
                    await callback.answer("Недостаточно жетонов.", show_alert=True)
                break

    await cb_event_menu(callback)

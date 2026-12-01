import datetime
from aiogram import Router, F
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup

# --- НАСТРОЙКИ ИВЕНТА (меняешь только здесь) ---
EVENT_NAME = "Операция «Наследие»"
EVENT_CURRENCY = "Жетоны Наследия"

# Фиксированные даты ивента (не сбрасываются при перезапуске бота)
START_DATE = datetime.datetime(2026, 12, 1, 0, 0, 0)
END_DATE = START_DATE + datetime.timedelta(days=25)

# Цепочка наград (идут строго по порядку)
EVENT_REWARDS = [
    {"id": 1, "name": "2 000 XP", "cost": 20, "type": "xp", "value": 2000},
    {"id": 2, "name": "Контейнер (шанс танка)", "cost": 35, "type": "container", "value": "premium"},
    {"id": 3, "name": "3 000 XP", "cost": 45, "type": "xp", "value": 3000},
    {"id": 4, "name": "Контейнер (шанс танка)", "cost": 55, "type": "container", "value": "premium"},
    {"id": 5, "name": "5 000 XP", "cost": 100, "type": "xp", "value": 5000},
    {"id": 6, "name": "Pz.Kpfw. VII", "cost": 0, "type": "tank", "value": "Pz.Kpfw. VII"},
]


# --- НАГРАДЫ ЗА БОЙ ---
def get_tokens_for_battle(win: bool, damage: int) -> int:
    if win:
        if damage > 1000:
            return 3
        if damage > 500:
            return 2
        return 1
    if damage > 1000:
        return 1
    return 0


def _progress_bar(current: int, total: int, length: int = 10) -> str:
    if total <= 0:
        return "🟩" * length
    ratio = max(0.0, min(1.0, current / total))
    filled = round(ratio * length)
    return "🟩" * filled + "⬜" * (length - filled)


def _format_time_left(now: datetime.datetime) -> str:
    if now >= END_DATE:
        return "завершён"
    delta = END_DATE - now
    days = delta.days
    hours = delta.seconds // 3600
    if days > 0:
        return f"{days} д. {hours} ч."
    return f"{hours} ч."


def _grant_reward(uid: str, data: dict, reward: dict, add_xp) -> str:
    reward_type = reward.get("type")
    value = reward.get("value")

    if reward_type == "xp":
        add_xp(uid, value)
        return f"+{value} XP"
    if reward_type == "tank":
        tanks = data.setdefault("tanks", [])
        tanks.append(value)
        return f"танк {value}"
    if reward_type == "container":
        containers = data.setdefault("containers", [])
        containers.append(value)
        return f"контейнер ({value})"

    return reward.get("name", "награда")


def _build_event_keyboard(claimed: list[int], tokens: int) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []

    next_reward = None
    for reward in EVENT_REWARDS:
        if reward["id"] not in claimed:
            next_reward = reward
            break

    if next_reward is not None:
        cost = int(next_reward.get("cost", 0))
        if tokens >= cost:
            rows.append([
                InlineKeyboardButton(
                    text=f"🎁 Забрать №{next_reward['id']}: {next_reward['name']} ({cost} жетонов)",
                    callback_data=f"event_claim_{next_reward['id']}",
                )
            ])
        else:
            need = cost - tokens
            rows.append([
                InlineKeyboardButton(
                    text=f"🔒 Нужно ещё {need} жетонов для №{next_reward['id']}",
                    callback_data="event_noop",
                )
            ])

    rows.append([
        InlineKeyboardButton(text="🔄 Обновить", callback_data="event_menu"),
        InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_profile"),
    ])
    return InlineKeyboardMarkup(inline_keyboard=rows)


# --- РОУТЕР ИВЕНТА ---
event_router = Router(name="events")


@event_router.callback_query(F.data == "event_noop")
async def cb_event_noop(callback: CallbackQuery):
    await callback.answer("Копи жетоны в боях, чтобы открыть следующую награду!", show_alert=False)


@event_router.callback_query(F.data == "event_menu")
async def cb_event_menu(callback: CallbackQuery):
    from bot import USERS

    uid = str(callback.from_user.id)
    data = USERS.setdefault(uid, {})

    claimed = data.setdefault("event_claimed", [])
    tokens = int(data.get("event_tokens", 0))

    total_rewards = len(EVENT_REWARDS)
    claimed_count = sum(1 for r in EVENT_REWARDS if r["id"] in claimed)
    bar = _progress_bar(claimed_count, total_rewards)

    next_unclaimed_found = False
    lines = []
    for idx, reward in enumerate(EVENT_REWARDS, start=1):
        rid = reward["id"]
        cost = int(reward.get("cost", 0))
        if rid in claimed:
            status = "✅"
            tail = "<i>получено</i>"
        elif not next_unclaimed_found:
            next_unclaimed_found = True
            if tokens >= cost:
                status = "🟢"
                tail = f"<b>доступно ({cost} жетонов)</b>"
            else:
                status = "🔒"
                tail = f"нужно ещё <b>{cost - tokens}</b> (цена {cost})"
        else:
            status = "🔒"
            tail = f"цена {cost}"

        lines.append(f"{status} <b>{idx}. {reward['name']}</b> — {tail}")

    now = datetime.datetime.now()
    time_left_str = _format_time_left(now)
    tanks_count = len(data.get("tanks", []))
    containers_count = len(data.get("containers", []))

    text = (
        f"🎉 <b>{EVENT_NAME}</b>\n"
        f"⏳ До конца: <b>{time_left_str}</b>\n"
        f"🪙 {EVENT_CURRENCY}: <b>{tokens}</b>\n"
        f"🏆 Прогресс: <b>{claimed_count}/{total_rewards}</b> {bar}\n"
        f"📦 Контейнеров: <b>{containers_count}</b> · 🛡️ Танков: <b>{tanks_count}</b>\n\n"
        f"<b>Цепочка наград:</b>\n"
        + "\n".join(lines)
        + "\n\n"
        f"<i>Как получить жетоны:</i>\n"
        f"• Победа: 1 жетон (2 при уроне > 500, 3 при уроне > 1000)\n"
        f"• Поражение: 0 жетонов (1 при уроне > 1000)"
    )

    kb = _build_event_keyboard(claimed, tokens)
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=kb)
    await callback.answer()


@event_router.callback_query(F.data.startswith("event_claim_"))
async def cb_event_claim(callback: CallbackQuery):
    from bot import USERS, save_users, add_xp

    uid = str(callback.from_user.id)
    data = USERS.setdefault(uid, {})
    claimed = data.setdefault("event_claimed", [])
    tokens = int(data.get("event_tokens", 0))

    raw_id = callback.data.removeprefix("event_claim_")
    try:
        target_id = int(raw_id)
    except ValueError:
        await callback.answer("Некорректный запрос награды.", show_alert=True)
        return

    next_reward = next((r for r in EVENT_REWARDS if r["id"] not in claimed), None)
    if next_reward is None:
        await callback.answer("Все награды ивента уже получены!", show_alert=True)
        await cb_event_menu(callback)
        return

    if next_reward["id"] != target_id:
        await callback.answer("Сначала нужно забрать предыдущую награду в цепочке.", show_alert=True)
        await cb_event_menu(callback)
        return

    cost = int(next_reward.get("cost", 0))
    if tokens < cost:
        await callback.answer(f"Не хватает жетонов: нужно {cost}, у тебя {tokens}.", show_alert=True)
        await cb_event_menu(callback)
        return

    data["event_tokens"] = max(0, tokens - cost)
    claimed.append(target_id)
    granted_desc = _grant_reward(uid, data, next_reward, add_xp)
    save_users()

    await callback.answer(f"Получено: {granted_desc}!", show_alert=True)
    await cb_event_menu(callback)

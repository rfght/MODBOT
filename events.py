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
    {"id": 6, "name": "Pz.Kpfw. VII", "cost": 0, "type": "tank", "value": "Pz.Kpfw. VII"}
]

# --- НАГРАДЫ ЗА БОЙ ---
def get_tokens_for_battle(win: bool, damage: int) -> int:
    if win:
        if damage > 1000: return 3
        elif damage > 500: return 2
        else: return 1
    else:
        if damage > 1000: return 1
        return 0

# --- РОУТЕР ИВЕНТА ---
event_router = Router()

@event_router.callback_query(F.data == "event_menu")
async def cb_event_menu(callback: CallbackQuery):
    from bot import USERS, save_users
    uid = str(callback.from_user.id)
    data = USERS.get(uid, {})
    
    chain_text = "<b>Цепочка наград:</b>\n"
    for i, reward in enumerate(EVENT_REWARDS):
        is_claimed = reward["id"] in data.get("event_claimed", [])
        prefix = "✅" if is_claimed else "▫️"
        chain_text += f"{prefix} {i+1}. {reward['name']} ({reward['cost']} жетонов)\n"
        if i < len(EVENT_REWARDS) - 1:
            chain_text += "⬇️\n"
            
    tokens = data.get("event_tokens", 0)
    claimed = data.get("event_claimed", [])
    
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
            kb.inline_keyboard.append([InlineKeyboardButton(text=f"Забрать №{available_to_claim[0]}-{available_to_claim[-1]}", callback_data="event_claim_all")])
        else:
            kb.inline_keyboard.append([InlineKeyboardButton(text=f"Забрать №{available_to_claim[0]}", callback_data=f"event_claim_{available_to_claim[0]}")])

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
    data = USERS.get(uid, {})
    target_id = callback.data.replace("event_claim_", "")
    
    if target_id == "all":
        claimed = data.get("event_claimed", [])
        tokens = data.get("event_tokens", 0)
        accumulated_cost = 0
        
        for reward in EVENT_REWARDS:
            if reward["id"] not in claimed:
                if tokens >= (accumulated_cost + reward["cost"]):
                    accumulated_cost += reward["cost"]
                    data["event_claimed"].append(reward["id"])
                    
                    if reward["type"] == "xp":
                        add_xp(uid, reward["value"])
                    elif reward["type"] == "tank":
                        data.setdefault("tanks", []).append(reward["value"])
                        save_users()
                else:
                    break
        data["event_tokens"] = max(0, tokens - accumulated_cost)
        save_users()
        await callback.answer("Все доступные награды получены!", show_alert=True)
    else:
        target_id = int(target_id)
        for reward in EVENT_REWARDS:
            if reward["id"] == target_id and target_id not in data.get("event_claimed", []):
                if data.get("event_tokens", 0) >= reward["cost"]:
                    data["event_tokens"] -= reward["cost"]
                    data["event_claimed"].append(reward["id"])
                    
                    if reward["type"] == "xp":
                        add_xp(uid, reward["value"])
                    elif reward["type"] == "tank":
                        data.setdefault("tanks", []).append(reward["value"])
                        save_users()
                    await callback.answer(f"Награда {reward['name']} получена!", show_alert=True)
                break
                
    await cb_event_menu(callback)

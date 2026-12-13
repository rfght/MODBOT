import asyncio
import random
import string
import time
from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from config import ROOMS, TANKS_DB, USERS, bot, default_user_data, save_users
from events import EVENT_CURRENCY
from handlers.profile import cb_back_to_profile
from states import UserState
from utils import add_credits, add_gold, get_display_name, tr, unlock_achievement

battle_router = Router()

STANCE_LABELS = {
    "cover": "🛡 В укрытии",
    "angled": "📐 Ромб (танкование)",
    "open": "🎯 Выкат на позицию",
}

DIFFICULTY_LABELS = {
    "easy": "Простой",
    "medium": "Средний",
    "hard": "Сложный",
}

CRIT_LABELS = {
    "track": "Сбита гусеница (нельзя сменить позицию)",
    "gun": "Повреждено орудие (-25% точности)",
    "ammo": "Повреждена боеукладка (+35% КД)",
}

ROOM_SIZES = {2: "1 на 1", 4: "2 на 2", 6: "3 на 3", 8: "4 на 4", 10: "5 на 5", 12: "6 на 6", 14: "7 на 7"}

PVE_BOT_TASKS: dict[str, asyncio.Task] = {}


def _tank_tier(tank_name: str) -> int:
    return TANKS_DB.get(tank_name, {}).get("tier", 10)


def _tier_ok(a: int, b: int) -> bool:
    return abs(a - b) <= 1


def _pick_bot_tank(player_tank: str) -> str:
    p_tier = _tank_tier(player_tank)
    candidates = [n for n, s in TANKS_DB.items() if n != player_tank and _tier_ok(s.get("tier", 10), p_tier)]
    if candidates:
        return random.choice(candidates)
    same = [n for n, s in TANKS_DB.items() if n != player_tank and s.get("tier") == p_tier]
    return random.choice(same) if same else "ИС-7"


def _hp_bar(current: int, maximum: int, length: int = 10) -> str:
    maximum = max(1, maximum)
    ratio = max(0.0, min(1.0, current / maximum))
    filled = int(round(ratio * length))
    return "🟩" * filled + "⬛" * (length - filled)


def _scale_reload(raw_sec: float, is_intra: bool = False) -> float:
    """Адаптирует реальное КД из Blitz под динамику чат-боя, сохраняя пропорции и разницу между танками."""
    if is_intra:
        return round(max(0.8, min(2.4, raw_sec * 0.65)), 2)
    return round(max(1.8, min(9.5, raw_sec * 0.42)), 2)


def _init_clip_state(stats: dict, prefix: str) -> dict:
    """Инициализирует состояние барабана / дозарядки для игрока ('p') или бота ('e')."""
    clip_type = stats.get("clip_type")  # None | 'clip' | 'autoreload'
    clip_size = int(stats.get("clip_size", 1))
    state = {
        f"{prefix}_clip_type": clip_type,
        f"{prefix}_clip_size": clip_size,
        f"{prefix}_clip_shells": clip_size if clip_type else 1,
        f"{prefix}_clip_reloading": False,
        f"{prefix}_auto_next_at": 0.0,
        f"{prefix}_auto_dur": 0.0,
    }
    return state


def _sync_autoreload(data: dict, prefix: str, now: float | None = None) -> None:
    """Обновляет фоновую дозарядку снарядов (как в Blitz: при дозарядке одного снаряда запускается следующий)."""
    if now is None:
        now = time.time()
    if data.get(f"{prefix}_clip_type") != "autoreload":
        return
    cap = int(data.get(f"{prefix}_clip_size", 3))
    shells = int(data.get(f"{prefix}_clip_shells", cap))
    next_at = float(data.get(f"{prefix}_auto_next_at", 0.0))
    stats = data.get(f"{prefix}_stats", {})
    times = stats.get("autoreload_times") or [8.5, 6.8, 5.4]

    while shells < cap and next_at > 0.0 and now >= next_at:
        shells += 1
        data[f"{prefix}_clip_shells"] = shells
        if shells < cap:
            idx = min(shells, len(times) - 1)
            dur = _scale_reload(times[idx], is_intra=False)
            if data.get(f"{prefix}_crit") == "ammo":
                dur *= 1.35
            if data.get(f"{prefix}_adrenaline"):
                dur *= 0.70
            data[f"{prefix}_auto_dur"] = dur
            next_at += dur
            data[f"{prefix}_auto_next_at"] = next_at
        else:
            data[f"{prefix}_auto_next_at"] = 0.0
            data[f"{prefix}_auto_dur"] = 0.0
            break


def _start_autoreload_timer(data: dict, prefix: str, now: float | None = None) -> float:
    """Запускает/сбрасывает дозарядку следующего снаряда после выстрела (механика дозарядки Blitz)."""
    if now is None:
        now = time.time()
    cap = int(data.get(f"{prefix}_clip_size", 3))
    shells = int(data.get(f"{prefix}_clip_shells", 0))
    if shells >= cap:
        data[f"{prefix}_auto_next_at"] = 0.0
        data[f"{prefix}_auto_dur"] = 0.0
        return 0.0
    stats = data.get(f"{prefix}_stats", {})
    times = stats.get("autoreload_times") or [8.5, 6.8, 5.4]
    idx = min(shells, len(times) - 1)
    dur = _scale_reload(times[idx], is_intra=False)
    if data.get(f"{prefix}_crit") == "ammo":
        dur *= 1.35
    if data.get(f"{prefix}_adrenaline"):
        dur *= 0.70
    data[f"{prefix}_auto_dur"] = dur
    data[f"{prefix}_auto_next_at"] = now + dur
    return dur


def _clip_badge(data: dict, prefix: str, now: float | None = None) -> str:
    """Формирует строку статуса барабана для HUD."""
    if now is None:
        now = time.time()
    _sync_autoreload(data, prefix, now)
    ctype = data.get(f"{prefix}_clip_type")
    if not ctype:
        return ""
    cap = int(data.get(f"{prefix}_clip_size", 3))
    shells = int(data.get(f"{prefix}_clip_shells", cap))
    icons = "🟧" * shells + "⬜" * max(0, cap - shells)
    if ctype == "clip":
        if data.get(f"{prefix}_clip_reloading"):
            rem = max(0.0, data.get(f"{prefix}_reload_ready", 0.0) - now)
            return f" | 🔄 Барабан: {icons} 0/{cap} (КД {rem:.1f}с)"
        return f" | 🔋 Барабан: {icons} {shells}/{cap}"
    # autoreload
    if shells < cap:
        rem = max(0.0, data.get(f"{prefix}_auto_next_at", 0.0) - now)
        return f" | 🔁 Дозарядка: {icons} {shells}/{cap} (+1 через {rem:.1f}с)"
    return f" | 🔁 Дозарядка: {icons} {shells}/{cap}"


async def _safe_edit_or_send(chat_id: int, msg_id: int | None, text: str, reply_markup=None):
    if msg_id:
        try:
            await bot.edit_message_text(
                chat_id=chat_id,
                message_id=msg_id,
                text=text,
                parse_mode="HTML",
                reply_markup=reply_markup,
            )
            return msg_id
        except TelegramBadRequest as e:
            if "message is not modified" in str(e).lower():
                return msg_id
        except Exception:
            pass
    sent = await bot.send_message(chat_id=chat_id, text=text, parse_mode="HTML", reply_markup=reply_markup)
    return sent.message_id


def calculate_blitz_shot(
    attacker_stats,
    target_stats,
    ammo_type,
    attacker_stance="open",
    target_stance="open",
    attacker_crit=None,
    adrenaline_active=False,
    difficulty="medium",
    is_bot_attacker=False,
):
    if attacker_stance == "cover" and target_stance == "cover":
        return 0, None, "Не попал (оба в укрытии)"

    # Базовый шанс промаха: на средней сложности бот стреляет заметно точнее
    if is_bot_attacker:
        if difficulty == "easy":
            miss_chance = 0.24
        elif difficulty == "hard":
            miss_chance = 0.03
        else:  # medium — заметно сложнее и точнее
            miss_chance = 0.05
    else:
        miss_chance = 0.07 if difficulty != "hard" else 0.08

    if attacker_stance == "open":
        miss_chance += 0.03
    elif attacker_stance == "cover":
        miss_chance -= 0.02
    if target_stance == "cover":
        miss_chance += 0.13
    if attacker_crit == "gun":
        miss_chance += 0.18

    if random.random() < max(0.02, min(0.65, miss_chance)):
        return 0, None, "Промах, снаряд прошёл мимо корпуса."

    if is_bot_attacker:
        if difficulty == "easy":
            pen_mult = random.uniform(0.82, 1.00)
        elif difficulty == "hard":
            pen_mult = random.uniform(1.00, 1.18)
        else:  # medium — уверенное пробитие с небольшим плюсом
            pen_mult = random.uniform(0.96, 1.13)
    else:
        pen_mult = random.uniform(0.92, 1.08)

    if ammo_type == "apcr":
        pen_mult *= 1.35

    effective_pen = attacker_stats["pen"] * pen_mult
    armor_mult = 1.0
    if target_stance == "angled":
        armor_mult = 1.40
    elif target_stance == "cover":
        armor_mult = 1.20
    # На средней и высокой сложности бот грамотнее доворачивает корпус
    if not is_bot_attacker and difficulty in ("medium", "hard") and target_stance != "open":
        armor_mult += 0.06 if difficulty == "medium" else 0.10

    effective_armor = target_stats["armor"] * armor_mult

    if is_bot_attacker:
        if difficulty == "easy":
            dmg_mult = random.uniform(0.50, 0.72)
        elif difficulty == "hard":
            dmg_mult = random.uniform(0.98, 1.24)
        else:  # medium — полноценный альфа-урон без порезки
            dmg_mult = random.uniform(0.92, 1.20)
    else:
        dmg_mult = random.uniform(0.82, 1.18)

    if adrenaline_active:
        dmg_mult *= 1.15
    if target_stance == "cover":
        dmg_mult *= 0.85

    new_crit = None
    if ammo_type in ("ap", "apcr"):
        if effective_pen < effective_armor:
            if effective_pen >= effective_armor * 0.85 and random.random() < 0.25:
                return 0, "track", f"Рикошет от брони ({int(effective_armor)} мм), сбита гусеница."
            return 0, None, f"Рикошет / Не пробил, приведённая броня {int(effective_armor)} мм."
        final_dmg = max(25 if (is_bot_attacker and difficulty == "easy") else 55, int(attacker_stats["damage"] * dmg_mult))
        if is_bot_attacker:
            crit_prob = 0.08 if difficulty == "easy" else (0.28 if difficulty == "hard" else 0.22)
        else:
            crit_prob = 0.18
        if random.random() < crit_prob:
            new_crit = random.choice(["track", "gun", "ammo"])
        ammo_name = "БП (Голда)" if ammo_type == "apcr" else "ББ"
        crit_note = f" + {CRIT_LABELS[new_crit]}" if new_crit else ""
        return final_dmg, new_crit, f"Пробитие ({ammo_name}), урон: <b>-{final_dmg}</b>{crit_note}"

    splash_ratio = 0.45 if effective_pen < effective_armor else 0.72
    final_dmg = max(20 if (is_bot_attacker and difficulty == "easy") else 40, int(attacker_stats["damage"] * splash_ratio * dmg_mult))
    if random.random() < 0.25:
        new_crit = random.choice(["track", "gun"])
    crit_note = f" + {CRIT_LABELS[new_crit]}" if new_crit else ""
    return final_dmg, new_crit, f"ОФ накрыл броню, урон: <b>-{final_dmg}</b>{crit_note}"


def _build_pve_keyboard(uid: str, data: dict) -> InlineKeyboardMarkup:
    cons = USERS.get(uid, {}).get("consumables", {})
    gold_shells = cons.get("gold_shells", 0)
    repairs = cons.get("repair", 0)
    adrenalines = cons.get("adrenaline", 0)
    p_crit = data.get("p_crit")
    adr_active = data.get("p_adrenaline", False)
    in_cover = data.get("p_stance") == "cover"
    cover_btn_text = "🎯 Выехать из укрытия" if in_cover else "🛡 В укрытие"

    rows = [
        [
            InlineKeyboardButton(text="ББ", callback_data="pve_shoot_ap"),
            InlineKeyboardButton(text=f"БП Голда ({gold_shells})", callback_data="pve_shoot_apcr"),
            InlineKeyboardButton(text="ОФ", callback_data="pve_shoot_he"),
        ],
        [
            InlineKeyboardButton(text="📐 Ромб", callback_data="pve_stance_angled"),
            InlineKeyboardButton(text=cover_btn_text, callback_data="pve_stance_toggle_cover"),
        ],
        [
            InlineKeyboardButton(text=f"🔧 Ремкомплект ({repairs})" + (" ❗" if p_crit else ""), callback_data="pve_item_repair"),
            InlineKeyboardButton(text=f"⚡ Адреналин ({adrenalines})" + (" ✅" if adr_active else ""), callback_data="pve_item_adrenaline"),
        ],
    ]

    # Кнопка принудительной перезарядки барабана (как клавиша C в Blitz)
    if data.get("p_clip_type") == "clip":
        cap = int(data.get("p_clip_size", 3))
        shells = int(data.get("p_clip_shells", cap))
        if not data.get("p_clip_reloading") and 0 < shells < cap:
            rows.append([InlineKeyboardButton(text=f"🔄 Перезарядить барабан ({shells}/{cap})", callback_data="pve_reload_clip")])

    rows.append([InlineKeyboardButton(text="🏳️ Сдаться", callback_data="pve_surrender")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _render_pve_hud(data: dict, log_lines: list[str], extra_note: str = "") -> str:
    now = time.time()
    _sync_autoreload(data, "p", now)
    _sync_autoreload(data, "e", now)

    p_hp = max(0, data["p_hp"])
    p_max = data["p_max_hp"]
    e_hp = max(0, data["e_hp"])
    e_max = data["e_max_hp"]
    p_stance = STANCE_LABELS.get(data.get("p_stance", "open"), "Позиция")
    e_stance = STANCE_LABELS.get(data.get("e_stance", "open"), "Позиция")
    diff_label = DIFFICULTY_LABELS.get(data.get("difficulty", "medium"), "Средний")

    p_clip_info = _clip_badge(data, "p", now)
    e_clip_info = _clip_badge(data, "e", now)

    status_lines = []
    if data.get("p_crit"):
        status_lines.append(f"⚠️ Твой крит: {CRIT_LABELS[data['p_crit']]}")
    if data.get("p_adrenaline"):
        status_lines.append("⚡ Активен Адреналин (+15% урон, ускорено КД)")
    if data.get("e_crit"):
        status_lines.append(f"Крит врага: {CRIT_LABELS[data['e_crit']]}")

    log_block = "\n".join(log_lines[-6:]) if log_lines else "Бой начался, занимай позицию или стреляй."
    status_block = ("\n" + "\n".join(status_lines)) if status_lines else ""
    note_block = f"\n<i>{extra_note}</i>" if extra_note else ""

    return (
        f"<b>Тактический бой vs Бот ({diff_label})</b>\n\n"
        f"🛡 <b>{data['p_tank']}</b> (Ты){p_clip_info}\n"
        f"{_hp_bar(p_hp, p_max)} <b>{p_hp}/{p_max} HP</b> | {p_stance}\n\n"
        f"🎯 <b>{data['e_tank']}</b> (Противник){e_clip_info}\n"
        f"{_hp_bar(e_hp, e_max)} <b>{e_hp}/{e_max} HP</b> | {e_stance}"
        f"{status_block}\n\n"
        f"<b>События хода:</b>\n{log_block}{note_block}"
    )


def _calc_bot_token_reward(difficulty: str, victory: bool) -> int:
    if not victory:
        return 0
    if difficulty == "hard":
        return 1
    if difficulty == "easy":
        return 1 if random.random() < (1.0 / 15.0) else 0
    return 1 if random.random() < (1.0 / 6.0) else 0


@battle_router.callback_query(F.data == "battle_menu")
async def cb_battle_menu(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    uid = str(callback.from_user.id)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=tr(uid, "battle_bot"), callback_data="battle_vs_bot")],
        [InlineKeyboardButton(text=tr(uid, "battle_create"), callback_data="create_room")],
        [InlineKeyboardButton(text="🤝 Дружеский бой", callback_data="create_friendly_room")],
        [InlineKeyboardButton(text=tr(uid, "battle_join"), callback_data="join_by_code")],
        [InlineKeyboardButton(text=tr(uid, "btn_back"), callback_data="back_to_profile")],
    ])
    await callback.message.edit_text("⚔️ <b>Режимы боя</b>\n\nВыбери тип сражения:", parse_mode="HTML", reply_markup=kb)
    await callback.answer()


@battle_router.callback_query(F.data == "battle_vs_bot")
async def cb_battle_vs_bot(callback: CallbackQuery, state: FSMContext):
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Простой", callback_data="bot_diff_easy")],
        [InlineKeyboardButton(text="Средний", callback_data="bot_diff_medium")],
        [InlineKeyboardButton(text="Сложный", callback_data="bot_diff_hard")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="battle_menu")],
    ])
    await callback.message.edit_text("🤖 <b>Бой с ботом</b>\n\nВыбери уровень сложности противника:", parse_mode="HTML", reply_markup=kb)
    await callback.answer()


@battle_router.callback_query(F.data.startswith("bot_diff_"))
async def cb_bot_diff(callback: CallbackQuery, state: FSMContext):
    uid = str(callback.from_user.id)
    diff = callback.data.replace("bot_diff_", "")
    if diff not in DIFFICULTY_LABELS:
        diff = "medium"
    await state.update_data(bot_difficulty=diff)

    user_tanks = USERS.get(uid, {}).get("tanks", ["FV215B 183"])
    kb = InlineKeyboardMarkup(inline_keyboard=[])
    for tank in user_tanks:
        st = TANKS_DB.get(tank, {})
        tier = st.get("tier", 10)
        ctype = st.get("clip_type")
        tag = f" [Барабан {st.get('clip_size')}]" if ctype == "clip" else (f" [Дозарядка {st.get('clip_size')}]" if ctype == "autoreload" else "")
        kb.inline_keyboard.append([
            InlineKeyboardButton(
                text=f"🚜 {tank} (Ур. {tier}){tag}",
                callback_data=f"start_bot_fight_{diff}_{tank}",
            )
        ])
    kb.inline_keyboard.append([InlineKeyboardButton(text="🔙 Назад", callback_data="battle_vs_bot")])
    await callback.message.edit_text(
        f"<b>Бой с ботом ({DIFFICULTY_LABELS[diff]})</b>\n\nВыбери танк из ангара, противник подбирается по уровню ±1.",
        parse_mode="HTML",
        reply_markup=kb,
    )
    await callback.answer()


@battle_router.callback_query(F.data.startswith("start_bot_fight_"))
async def cb_start_bot_fight(callback: CallbackQuery, state: FSMContext):
    uid = str(callback.from_user.id)
    raw = callback.data.replace("start_bot_fight_", "")
    diff = "medium"
    tank_name = raw
    for d in ("easy", "medium", "hard"):
        prefix = f"{d}_"
        if raw.startswith(prefix):
            diff = d
            tank_name = raw[len(prefix):]
            break

    tank_stats = TANKS_DB.get(tank_name, {"hp": 1800, "damage": 950, "pen": 300, "armor": 152, "reload": 18.5, "tier": 10}).copy()
    bot_tank = _pick_bot_tank(tank_name)
    bot_stats = TANKS_DB.get(bot_tank, {"hp": 2100, "damage": 460, "pen": 260, "armor": 180, "reload": 12.0, "tier": 10}).copy()

    if uid not in USERS:
        USERS[uid] = default_user_data()
    USERS[uid]["selected_tank"] = tank_name
    save_users()

    hud_msg_id = callback.message.message_id
    first_delay = 5.5 if diff == "easy" else (3.0 if diff == "hard" else 3.6)
    battle_data = {
        "is_pve": True,
        "difficulty": diff,
        "p_hp": tank_stats["hp"],
        "p_max_hp": tank_stats["hp"],
        "e_hp": bot_stats["hp"],
        "e_max_hp": bot_stats["hp"],
        "p_tank": tank_name,
        "e_tank": bot_tank,
        "p_reload_ready": 0.0,
        "e_reload_ready": 0.0,
        "p_stats": tank_stats,
        "e_stats": bot_stats,
        "p_stance": "cover",
        "e_stance": "cover",
        "p_crit": None,
        "e_crit": None,
        "p_adrenaline": False,
        "total_damage": 0,
        "shots_fired": 0,
        "logs": ["Разведка обнаружила цель, оба танка в укрытии."],
        "last_hud_msg_id": hud_msg_id,
        "bot_next_attack": time.time() + first_delay,
    }
    battle_data.update(_init_clip_state(tank_stats, "p"))
    battle_data.update(_init_clip_state(bot_stats, "e"))

    await state.set_state(UserState.in_battle)
    await state.update_data(**battle_data)
    text = _render_pve_hud(battle_data, battle_data["logs"])
    await _safe_edit_or_send(callback.message.chat.id, hud_msg_id, text, reply_markup=_build_pve_keyboard(uid, battle_data))
    _schedule_bot_attack(uid, state, callback.message.chat.id)
    await callback.answer()


def _cancel_bot_task(uid: str):
    task = PVE_BOT_TASKS.pop(uid, None)
    if task and not task.done():
        task.cancel()


def _bot_decide_stance(data: dict, diff: str, logs: list[str]):
    if data.get("e_crit") == "track":
        return
    e_ctype = data.get("e_clip_type")
    e_shells = int(data.get("e_clip_shells", 1))
    e_reloading = bool(data.get("e_clip_reloading"))

    if diff == "easy":
        if random.random() < 0.65:
            data["e_stance"] = "cover"
        elif random.random() < 0.5:
            data["e_stance"] = "open"
        else:
            data["e_stance"] = "angled"
        return

    # На средней и высокой сложности бот прячется в укрытие во время КД барабана или при низком HP
    if e_ctype == "clip" and e_reloading and random.random() < (0.80 if diff == "hard" else 0.65):
        if data.get("e_stance") != "cover":
            data["e_stance"] = "cover"
            logs.append("Противник ушёл в укрытие на перезарядку барабана.")
        return

    low_hp_thresh = 0.32 if diff == "hard" else 0.38
    cover_prob = 0.60 if diff == "hard" else 0.52
    angle_prob = 0.52 if diff == "hard" else 0.46

    if data["e_hp"] < data["e_max_hp"] * low_hp_thresh and random.random() < cover_prob:
        if data.get("e_stance") != "cover":
            data["e_stance"] = "cover"
            logs.append("Противник откатился за укрытие.")
    elif e_ctype in ("clip", "autoreload") and e_shells >= 2:
        # Выкатывается раздавать барабан
        data["e_stance"] = "open" if random.random() < 0.65 else "angled"
    elif random.random() < angle_prob:
        data["e_stance"] = "angled"
    else:
        data["e_stance"] = "open"


def _schedule_bot_attack(uid: str, state: FSMContext, chat_id: int):
    _cancel_bot_task(uid)

    async def _attacker():
        try:
            data = await state.get_data()
            if not data.get("is_pve"):
                return
            delay = max(0.0, data.get("bot_next_attack", 0.0) - time.time())
            await asyncio.sleep(delay)

            data = await state.get_data()
            if not data.get("is_pve"):
                return
            if data["p_hp"] <= 0 or data["e_hp"] <= 0:
                return

            now = time.time()
            _sync_autoreload(data, "e", now)
            _sync_autoreload(data, "p", now)

            diff = data.get("difficulty", "medium")
            logs = list(data.get("logs", []))
            msg_id = data.get("last_hud_msg_id")

            # Завершение перезарядки барабана бота
            if data.get("e_clip_type") == "clip" and data.get("e_clip_reloading"):
                if now >= data.get("e_reload_ready", 0.0):
                    data["e_clip_reloading"] = False
                    data["e_clip_shells"] = int(data["e_clip_size"])
                    logs.append(f"🔄 Противник перезарядил барабан ({data['e_clip_size']}/{data['e_clip_size']}).")

            repair_chance = 0.15 if diff == "easy" else (0.80 if diff == "hard" else 0.65)
            if data.get("e_crit") and random.random() < repair_chance:
                data["e_crit"] = None
                logs.append("Противник использовал ремкомплект и починил модуль.")

            _bot_decide_stance(data, diff, logs)

            # Если у бота с дозарядкой 0 снарядов — ждёт первый снаряд
            if data.get("e_clip_type") == "autoreload" and int(data.get("e_clip_shells", 0)) <= 0:
                wait_cd = max(1.2, data.get("e_auto_next_at", now + 2.5) - now)
                data["bot_next_attack"] = now + wait_cd
                data["logs"] = logs[-6:]
                await state.update_data(**data)
                hud_text = _render_pve_hud(data, data["logs"], f"Противник дозаряжает кассету (~{wait_cd:.1f} сек.).")
                new_msg_id = await _safe_edit_or_send(chat_id, msg_id, hud_text, reply_markup=_build_pve_keyboard(uid, data))
                if new_msg_id != msg_id:
                    data["last_hud_msg_id"] = new_msg_id
                    await state.update_data(last_hud_msg_id=new_msg_id)
                _schedule_bot_attack(uid, state, chat_id)
                return

            # Выбор снаряда ботом (на средней сложности бот тоже использует голду против брони/ромба)
            p_armor = data["p_stats"].get("armor", 100)
            e_pen = data["e_stats"].get("pen", 200)
            need_gold = (data.get("p_stance") == "angled" and p_armor * 1.4 > e_pen * 0.95) or (p_armor > e_pen * 0.92)

            if diff == "hard":
                if need_gold and random.random() < 0.72:
                    bot_ammo = "apcr"
                elif data.get("p_stance") == "angled" and random.random() < 0.35:
                    bot_ammo = "he"
                else:
                    bot_ammo = random.choices(["ap", "apcr", "he"], weights=[0.65, 0.25, 0.10])[0]
            elif diff == "medium":
                if need_gold and random.random() < 0.45:
                    bot_ammo = "apcr"
                elif data.get("p_stance") == "angled" and random.random() < 0.40:
                    bot_ammo = "he"
                else:
                    bot_ammo = random.choices(["ap", "apcr", "he"], weights=[0.72, 0.16, 0.12])[0]
            else:
                bot_ammo = random.choices(["ap", "he"], weights=[0.85, 0.15])[0]

            b_dmg, b_crit, b_msg = calculate_blitz_shot(
                data["e_stats"],
                data["p_stats"],
                bot_ammo,
                attacker_stance=data["e_stance"],
                target_stance=data.get("p_stance", "open"),
                attacker_crit=data.get("e_crit"),
                difficulty=diff,
                is_bot_attacker=True,
            )
            data["p_hp"] -= b_dmg
            if b_crit and not data.get("p_crit"):
                data["p_crit"] = b_crit

            # Учёт расхода снаряда барабана / дозарядки у бота
            e_ctype = data.get("e_clip_type")
            if e_ctype == "clip":
                shells_left = max(0, int(data.get("e_clip_shells", 1)) - 1)
                data["e_clip_shells"] = shells_left
                cap = int(data.get("e_clip_size", 3))
                if shells_left > 0:
                    intra = _scale_reload(data["e_stats"].get("intra_clip", 2.5), is_intra=True)
                    base_bot_cd = intra if diff != "easy" else intra * 1.35
                    logs.append(f"Враг [{shells_left}/{cap}]: {b_msg}")
                else:
                    raw_full = data["e_stats"].get("clip_reload", data["e_stats"].get("reload", 16.0))
                    full_cd = _scale_reload(raw_full, is_intra=False)
                    if data.get("e_crit") == "ammo":
                        full_cd *= 1.35
                    if diff == "hard":
                        full_cd *= 0.88
                    elif diff == "easy":
                        full_cd *= 1.25
                    data["e_clip_reloading"] = True
                    data["e_reload_ready"] = now + full_cd
                    base_bot_cd = full_cd
                    logs.append(f"Враг [0/{cap}, ушёл на КД барабана]: {b_msg}")
            elif e_ctype == "autoreload":
                shells_left = max(0, int(data.get("e_clip_shells", 1)) - 1)
                data["e_clip_shells"] = shells_left
                cap = int(data.get("e_clip_size", 3))
                auto_dur = _start_autoreload_timer(data, "e", now)
                intra = _scale_reload(data["e_stats"].get("intra_clip", 2.5), is_intra=True)
                if shells_left > 0 and (diff in ("medium", "hard") and random.random() < 0.65):
                    base_bot_cd = intra
                else:
                    base_bot_cd = max(intra, auto_dur * (0.85 if diff == "hard" else (0.95 if diff == "medium" else 1.20)))
                logs.append(f"Враг [{shells_left}/{cap}]: {b_msg}")
            else:
                logs.append(f"Враг: {b_msg}")
                raw_rel = data["e_stats"].get("reload", 10.0)
                if diff == "easy":
                    base_bot_cd = min(9.0, max(4.5, raw_rel * 0.52))
                elif diff == "hard":
                    base_bot_cd = min(6.2, max(2.4, raw_rel * 0.30))
                else:  # medium — быстрее стреляет (было 0.40 и мин 3.0)
                    base_bot_cd = min(6.8, max(2.6, raw_rel * 0.34))
                if data.get("e_crit") == "ammo":
                    base_bot_cd *= 1.35

            data["logs"] = logs[-6:]
            data["bot_next_attack"] = time.time() + base_bot_cd

            if data["p_hp"] <= 0:
                total_damage = data.get("total_damage", 0)
                tokens = _calc_bot_token_reward(diff, False)
                credits_reward = 120 + int(total_damage * 0.1)
                add_credits(uid, credits_reward)
                USERS[uid]["losses"] += 1
                USERS[uid]["battles"] += 1
                if tokens:
                    USERS[uid]["event_tokens"] = USERS[uid].get("event_tokens", 0) + tokens
                save_users()
                await state.clear()
                summary = (
                    _render_pve_hud(data, data["logs"])
                    + f"\n\n<b>ПОРАЖЕНИЕ</b>, твой танк подбит.\n\n"
                    f"📊 Нанесено урона: <b>{total_damage}</b>\n"
                    f"⚪ Кредиты: <b>+{credits_reward}</b>"
                )
                kb = InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="🔄 Ещё бой", callback_data="battle_vs_bot")],
                    [InlineKeyboardButton(text="🔙 В меню боёв", callback_data="battle_menu")],
                ])
                await _safe_edit_or_send(chat_id, msg_id, summary, reply_markup=kb)
                return

            await state.update_data(**data)
            hud_text = _render_pve_hud(data, data["logs"], f"Следующее действие бота через ~{base_bot_cd:.1f} сек.")
            new_msg_id = await _safe_edit_or_send(chat_id, msg_id, hud_text, reply_markup=_build_pve_keyboard(uid, data))
            if new_msg_id != msg_id:
                data["last_hud_msg_id"] = new_msg_id
                await state.update_data(last_hud_msg_id=new_msg_id)

            _schedule_bot_attack(uid, state, chat_id)
        except asyncio.CancelledError:
            return
        except Exception:
            return

    task = asyncio.create_task(_attacker())
    PVE_BOT_TASKS[uid] = task


async def _finish_pve_battle(callback: CallbackQuery, state: FSMContext, uid: str, data: dict, victory: bool, log_lines: list[str]):
    _cancel_bot_task(uid)
    diff = data.get("difficulty", "medium")
    total_damage = data.get("total_damage", 0)
    tokens = _calc_bot_token_reward(diff, victory)

    if victory:
        gold_reward = 3 + int(min(total_damage, 1200) / 1200 * 7)
        if diff == "hard":
            gold_reward += 4
        elif diff == "medium":
            gold_reward += 2
        elif diff == "easy":
            gold_reward = max(2, gold_reward - 2)
        credits_reward = random.randint(350, 650) + int(total_damage * 0.25)
        add_gold(uid, gold_reward)
        add_credits(uid, credits_reward)
        USERS[uid]["wins"] += 1
        USERS[uid]["battles"] += 1
        if tokens:
            USERS[uid]["event_tokens"] = USERS[uid].get("event_tokens", 0) + tokens
        save_users()
        unlock_achievement(uid, "first_win")
        summary = (
            f"<b>ПОБЕДА</b>, вражеский <b>{data['e_tank']}</b> уничтожен.\n\n"
            f"📊 Нанесено урона: <b>{total_damage}</b>\n"
            f"🟡 Золото: <b>+{gold_reward}</b>\n"
            f"⚪ Кредиты: <b>+{credits_reward}</b>"
        )
    else:
        credits_reward = 120 + int(total_damage * 0.1)
        add_credits(uid, credits_reward)
        USERS[uid]["losses"] += 1
        USERS[uid]["battles"] += 1
        if tokens:
            USERS[uid]["event_tokens"] = USERS[uid].get("event_tokens", 0) + tokens
        save_users()
        summary = (
            f"<b>ПОРАЖЕНИЕ</b>, твой танк подбит.\n\n"
            f"📊 Нанесено урона: <b>{total_damage}</b>\n"
            f"⚪ Кредиты: <b>+{credits_reward}</b>"
        )

    full_text = "\n".join(log_lines[-6:]) + "\n\n" + summary
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔄 Ещё бой", callback_data="battle_vs_bot")],
        [InlineKeyboardButton(text="🔙 В меню боёв", callback_data="battle_menu")],
    ])
    msg_id = data.get("last_hud_msg_id") or callback.message.message_id
    await _safe_edit_or_send(callback.message.chat.id, msg_id, full_text, reply_markup=kb)
    await state.clear()


@battle_router.callback_query(F.data == "pve_reload_clip", UserState.in_battle)
async def cb_pve_reload_clip(callback: CallbackQuery, state: FSMContext):
    uid = str(callback.from_user.id)
    data = await state.get_data()
    if not data.get("is_pve") or data.get("p_clip_type") != "clip":
        await callback.answer()
        return
    cap = int(data.get("p_clip_size", 3))
    shells = int(data.get("p_clip_shells", cap))
    if data.get("p_clip_reloading") or shells >= cap:
        await callback.answer("Барабан уже полон или перезаряжается.", show_alert=True)
        return

    raw_full = data["p_stats"].get("clip_reload", data["p_stats"].get("reload", 16.0))
    full_cd = _scale_reload(raw_full, is_intra=False)
    if data.get("p_crit") == "ammo":
        full_cd *= 1.35
    if data.get("p_adrenaline"):
        full_cd *= 0.70
        data["p_adrenaline"] = False

    now = time.time()
    data["p_clip_shells"] = 0
    data["p_clip_reloading"] = True
    data["p_reload_ready"] = now + full_cd

    logs = list(data.get("logs", []))
    logs.append(f"🔄 Принудительная перезарядка барабана ({full_cd:.1f} сек.).")
    data["logs"] = logs[-6:]
    data["last_hud_msg_id"] = callback.message.message_id
    await state.update_data(**data)
    await callback.answer(f"🔄 Перезарядка барабана: {full_cd:.1f} сек.")
    text = _render_pve_hud(data, data["logs"], f"⏱ Полная перезарядка барабана: {full_cd:.1f} сек.")
    await _safe_edit_or_send(callback.message.chat.id, data["last_hud_msg_id"], text, reply_markup=_build_pve_keyboard(uid, data))


@battle_router.callback_query(F.data.startswith("pve_item_"), UserState.in_battle)
async def cb_pve_item(callback: CallbackQuery, state: FSMContext):
    uid = str(callback.from_user.id)
    data = await state.get_data()
    if not data.get("is_pve"):
        await callback.answer()
        return
    item = callback.data.replace("pve_item_", "")
    cons = USERS.get(uid, {}).setdefault("consumables", {"repair": 0, "adrenaline": 0, "gold_shells": 0})
    logs = list(data.get("logs", []))

    if item == "repair":
        if not data.get("p_crit"):
            await callback.answer("Модули целы, ремонт не требуется.", show_alert=True)
            return
        if cons.get("repair", 0) <= 0:
            await callback.answer("Ремкомплекты закончились.", show_alert=True)
            return
        cons["repair"] -= 1
        save_users()
        data["p_crit"] = None
        logs.append("Ты использовал Ремкомплект и починил модули.")
        data["logs"] = logs[-6:]
        data["last_hud_msg_id"] = callback.message.message_id
        await state.update_data(**data)
        await callback.answer("🔧 Модули отремонтированы")
        text = _render_pve_hud(data, data["logs"], "Ход продолжается, стреляй или меняй позицию.")
        await _safe_edit_or_send(callback.message.chat.id, data["last_hud_msg_id"], text, reply_markup=_build_pve_keyboard(uid, data))
        return

    if item == "adrenaline":
        if data.get("p_adrenaline"):
            await callback.answer("Адреналин уже активирован.", show_alert=True)
            return
        if cons.get("adrenaline", 0) <= 0:
            await callback.answer("Адреналин закончился.", show_alert=True)
            return
        cons["adrenaline"] -= 1
        save_users()
        now = time.time()
        _sync_autoreload(data, "p", now)
        data["p_adrenaline"] = True
        data["p_reload_ready"] = 0.0
        if data.get("p_clip_type") == "clip" and data.get("p_clip_reloading"):
            data["p_clip_reloading"] = False
            data["p_clip_shells"] = int(data.get("p_clip_size", 3))
        elif data.get("p_clip_type") == "autoreload":
            cap = int(data.get("p_clip_size", 3))
            if int(data.get("p_clip_shells", 0)) < cap:
                data["p_clip_shells"] = int(data.get("p_clip_shells", 0)) + 1
                _start_autoreload_timer(data, "p", now)
        logs.append("⚡ Активирован Адреналин: орудие заряжено (+15% урона).")
        data["logs"] = logs[-6:]
        data["last_hud_msg_id"] = callback.message.message_id
        await state.update_data(**data)
        await callback.answer("⚡ Адреналин активирован")
        text = _render_pve_hud(data, data["logs"])
        await _safe_edit_or_send(callback.message.chat.id, data["last_hud_msg_id"], text, reply_markup=_build_pve_keyboard(uid, data))


@battle_router.callback_query(F.data.startswith("pve_stance_"), UserState.in_battle)
async def cb_pve_stance(callback: CallbackQuery, state: FSMContext):
    uid = str(callback.from_user.id)
    data = await state.get_data()
    if not data.get("is_pve"):
        await callback.answer()
        return
    if data.get("p_crit") == "track":
        await callback.answer("💥 Гусеница сбита, сначала нужен ремкомплект.", show_alert=True)
        return

    action = callback.data.replace("pve_stance_", "")
    if action == "toggle_cover":
        if data.get("p_stance") == "cover":
            stance = "open"
            log_line = "Ты выехал из укрытия."
        else:
            stance = "cover"
            log_line = "Ты спрятался в укрытие."
    else:
        stance = action
        log_line = f"Ты сменил позицию: <b>{STANCE_LABELS.get(stance, stance)}</b>."

    data["p_stance"] = stance
    logs = list(data.get("logs", []))
    logs.append(log_line)
    data["logs"] = logs[-6:]
    data["last_hud_msg_id"] = callback.message.message_id
    await state.update_data(**data)
    await callback.answer(STANCE_LABELS.get(stance, stance))

    text = _render_pve_hud(data, data["logs"])
    await _safe_edit_or_send(callback.message.chat.id, data["last_hud_msg_id"], text, reply_markup=_build_pve_keyboard(uid, data))
    _schedule_bot_attack(uid, state, callback.message.chat.id)


@battle_router.callback_query(F.data.startswith("pve_shoot_"), UserState.in_battle)
async def cb_pve_shoot(callback: CallbackQuery, state: FSMContext):
    uid = str(callback.from_user.id)
    data = await state.get_data()
    if not data.get("is_pve"):
        await callback.answer()
        return

    now = time.time()
    _sync_autoreload(data, "p", now)
    p_ctype = data.get("p_clip_type")

    # Если закончилось полное КД классического барабана — заполняем кассету
    if p_ctype == "clip" and data.get("p_clip_reloading") and now >= data.get("p_reload_ready", 0.0):
        data["p_clip_reloading"] = False
        data["p_clip_shells"] = int(data.get("p_clip_size", 3))

    rem = data.get("p_reload_ready", 0.0) - now
    if rem > 0:
        label = "Перезарядка барабана" if (p_ctype == "clip" and data.get("p_clip_reloading")) else (
            "КД внутри барабана" if p_ctype in ("clip", "autoreload") else "Перезарядка"
        )
        await callback.answer(f"⏱ {label}: ещё {rem:.1f} сек.", show_alert=True)
        return

    if p_ctype == "autoreload" and int(data.get("p_clip_shells", 0)) <= 0:
        auto_rem = max(0.2, data.get("p_auto_next_at", 0.0) - now)
        await callback.answer(f"🔁 Кассета пуста! Первый снаряд дозарядится через {auto_rem:.1f} сек.", show_alert=True)
        return

    ammo = callback.data.replace("pve_shoot_", "")
    if ammo == "apcr":
        cons = USERS.get(uid, {}).setdefault("consumables", {"repair": 0, "adrenaline": 0, "gold_shells": 0})
        if cons.get("gold_shells", 0) <= 0:
            await callback.answer("🔥 Голдовые снаряды закончились.", show_alert=True)
            return
        cons["gold_shells"] -= 1
        save_users()

    await callback.answer()
    diff = data.get("difficulty", "medium")
    logs = list(data.get("logs", []))

    dmg, crit, msg = calculate_blitz_shot(
        data["p_stats"],
        data["e_stats"],
        ammo,
        attacker_stance=data.get("p_stance", "open"),
        target_stance=data.get("e_stance", "open"),
        attacker_crit=data.get("p_crit"),
        adrenaline_active=data.get("p_adrenaline", False),
        difficulty=diff,
        is_bot_attacker=False,
    )
    data["e_hp"] -= dmg
    data["total_damage"] = data.get("total_damage", 0) + dmg
    data["shots_fired"] = data.get("shots_fired", 0) + 1
    if crit and not data.get("e_crit"):
        data["e_crit"] = crit

    # Расчёт перезарядки после выстрела (обычное орудие / барабан / дозарядка)
    adr_used = bool(data.get("p_adrenaline"))
    if adr_used:
        data["p_adrenaline"] = False

    if p_ctype == "clip":
        cap = int(data.get("p_clip_size", 3))
        shells_left = max(0, int(data.get("p_clip_shells", cap)) - 1)
        data["p_clip_shells"] = shells_left
        if shells_left > 0:
            cd = _scale_reload(data["p_stats"].get("intra_clip", 2.5), is_intra=True)
            if adr_used:
                cd *= 0.80
            data["p_reload_ready"] = now + cd
            logs.append(f"Ты [{shells_left}/{cap} в барабане]: {msg}")
            cd_note = f"⏱ КД внутри барабана: {cd:.1f} сек. (осталось {shells_left}/{cap} сн.)"
        else:
            raw_full = data["p_stats"].get("clip_reload", data["p_stats"].get("reload", 16.0))
            cd = _scale_reload(raw_full, is_intra=False)
            if data.get("p_crit") == "ammo":
                cd *= 1.35
            if adr_used:
                cd *= 0.70
            data["p_clip_reloading"] = True
            data["p_reload_ready"] = now + cd
            logs.append(f"Ты [0/{cap}, ушёл на КД барабана]: {msg}")
            cd_note = f"🔄 Барабан разряжен! Полная перезарядка: {cd:.1f} сек."
    elif p_ctype == "autoreload":
        cap = int(data.get("p_clip_size", 3))
        shells_left = max(0, int(data.get("p_clip_shells", cap)) - 1)
        data["p_clip_shells"] = shells_left
        # Выстрел сбрасывает текущий прогресс дозарядки следующего снаряда (как в Blitz!)
        auto_dur = _start_autoreload_timer(data, "p", now)
        if shells_left > 0:
            cd = _scale_reload(data["p_stats"].get("intra_clip", 2.5), is_intra=True)
            if adr_used:
                cd *= 0.80
            data["p_reload_ready"] = now + cd
            logs.append(f"Ты [{shells_left}/{cap} в кассете]: {msg}")
            cd_note = f"⏱ КД внутри кассеты: {cd:.1f} сек. | 🔁 Дозарядка сн. #{shells_left + 1}: {auto_dur:.1f} сек."
        else:
            data["p_reload_ready"] = now + auto_dur
            logs.append(f"Ты [0/{cap}, кассета пуста]: {msg}")
            cd_note = f"🔁 Кассета пуста! Первый снаряд дозарядится через {auto_dur:.1f} сек."
    else:
        logs.append(f"Ты: {msg}")
        cd = min(6.5, max(2.0, data["p_stats"].get("reload", 10.0) * 0.36))
        if data.get("p_crit") == "ammo":
            cd *= 1.35
        if adr_used:
            cd *= 0.70
        data["p_reload_ready"] = now + cd
        cd_note = f"⏱ Перезарядка орудия: {cd:.1f} сек."

    data["logs"] = logs[-6:]
    data["last_hud_msg_id"] = callback.message.message_id

    if data["e_hp"] <= 0:
        await _finish_pve_battle(callback, state, uid, data, True, data["logs"])
        return

    _cancel_bot_task(uid)

    await state.update_data(**data)
    text = _render_pve_hud(data, data["logs"], cd_note)
    await _safe_edit_or_send(callback.message.chat.id, data["last_hud_msg_id"], text, reply_markup=_build_pve_keyboard(uid, data))
    _schedule_bot_attack(uid, state, callback.message.chat.id)


@battle_router.callback_query(F.data == "pve_surrender", UserState.in_battle)
async def cb_pve_surrender(callback: CallbackQuery, state: FSMContext):
    _cancel_bot_task(str(callback.from_user.id))
    await callback.answer("Ты сдался")
    uid = str(callback.from_user.id)
    USERS[uid]["losses"] += 1
    USERS[uid]["battles"] += 1
    save_users()
    await state.clear()
    await callback.message.edit_text("🏳️ Ты вышел из боя.", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🔙 В меню", callback_data="battle_menu")]]))


# ----------------------- PvP -----------------------

@battle_router.callback_query(F.data == "create_room")
async def cb_create_room(callback: CallbackQuery, state: FSMContext):
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="1 на 1", callback_data="create_2")],
        [InlineKeyboardButton(text="2 на 2", callback_data="create_4")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="battle_menu")],
    ])
    await state.set_state(UserState.choosing_size)
    await callback.message.edit_text("Выбери формат:", reply_markup=kb)
    await callback.answer()


@battle_router.callback_query(F.data == "create_friendly_room")
async def cb_create_friendly_room(callback: CallbackQuery, state: FSMContext):
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="1 на 1", callback_data="create_fr_2")],
        [InlineKeyboardButton(text="2 на 2", callback_data="create_fr_4")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="battle_menu")],
    ])
    await state.set_state(UserState.choosing_size)
    await callback.message.edit_text("Дружеский бой. Выбери формат:", reply_markup=kb)
    await callback.answer()


@battle_router.callback_query(UserState.choosing_size, F.data.startswith("create_"))
async def cb_create_room_size(callback: CallbackQuery, state: FSMContext):
    raw = callback.data.replace("create_", "")
    is_friendly = False
    if raw.startswith("fr_"):
        is_friendly = True
        raw = raw.replace("fr_", "")

    max_players = int(raw)
    uid = str(callback.from_user.id)
    if uid not in USERS:
        USERS[uid] = default_user_data()
        save_users()

    code = "".join(random.choices(string.ascii_uppercase + string.digits, k=6))
    ROOMS[code] = {
        "host": uid,
        "max_players": max_players,
        "players": [uid],
        "tanks": {},
        "hp": {},
        "max_hp": {},
        "stats": {},
        "stance": {},
        "turn_index": 0,
        "status": "waiting",
        "is_friendly": is_friendly,
    }
    await state.clear()

    mode_str = "🤝 Дружеский бой" if is_friendly else "⚔️ Рейтинговый бой"
    text = (
        f"{mode_str} ({ROOM_SIZES.get(max_players, f'{max_players} игроков')})\n"
        f"Код комнаты: <code>{code}</code>\n\n"
        f"Игроков: <b>1/{max_players}</b>\n"
        f"• {get_display_name(uid)}"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="❌ Отменить комнату", callback_data=f"cancel_room_{code}")],
    ])
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=kb)
    await callback.answer()


@battle_router.callback_query(F.data.startswith("cancel_room_"))
async def cb_cancel_room(callback: CallbackQuery):
    code = callback.data.replace("cancel_room_", "")
    if code in ROOMS:
        del ROOMS[code]
    await callback.message.edit_text("❌ Комната распущена.", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🔙 В меню", callback_data="battle_menu")]]))
    await callback.answer()


@battle_router.callback_query(F.data == "join_by_code")
async def cb_join_by_code(callback: CallbackQuery, state: FSMContext):
    await state.set_state(UserState.entering_room_code)
    await callback.message.edit_text(
        "Введи 6-значный код комнаты:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🔙 Отмена", callback_data="battle_menu")]]),
    )
    await callback.answer()


@battle_router.message(UserState.entering_room_code)
async def msg_room_code(message: Message, state: FSMContext):
    code = message.text.strip().upper()
    uid = str(message.from_user.id)
    if code not in ROOMS:
        await message.answer("❌ Комната с таким кодом не найдена.")
        return
    room = ROOMS[code]
    if room["status"] != "waiting":
        await message.answer("❌ Бой в этой комнате уже начался.")
        return
    if uid in room["players"]:
        await message.answer("⚠️ Ты уже в этой комнате.")
        return
    if len(room["players"]) >= room["max_players"]:
        await message.answer("❌ Комната заполнена.")
        return

    room["players"].append(uid)
    await state.clear()
    await message.answer(f"✅ Ты вошёл в комнату <code>{code}</code>! Ожидаем остальных игроков...", parse_mode="HTML")

    if len(room["players"]) == room["max_players"]:
        room["status"] = "picking"
        for p_uid in room["players"]:
            user_tanks = USERS.get(p_uid, {}).get("tanks", ["FV215B 183"])
            kb = InlineKeyboardMarkup(inline_keyboard=[])
            for t in user_tanks:
                kb.inline_keyboard.append([InlineKeyboardButton(text=f"🚜 {t}", callback_data=f"pvp_pick_{code}_{t}")])
            try:
                await bot.send_message(int(p_uid), f"⚔️ Комната <code>{code}</code> собрана! Выбери танк для боя:", parse_mode="HTML", reply_markup=kb)
            except Exception:
                pass


@battle_router.callback_query(F.data.startswith("pvp_pick_"))
async def cb_pvp_pick(callback: CallbackQuery):
    raw = callback.data.replace("pvp_pick_", "")
    code, tank_name = raw.split("_", 1)
    uid = str(callback.from_user.id)
    if code not in ROOMS:
        await callback.answer("Комната закрыта.", show_alert=True)
        return
    room = ROOMS[code]
    room["tanks"][uid] = tank_name
    await callback.message.edit_text(f"✅ Выбран танк: <b>{tank_name}</b>. Ждём соперников...", parse_mode="HTML")
    await callback.answer()

    if len(room["tanks"]) == len(room["players"]):
        await _start_pvp_battle(code)


def _pvp_action_kb(code: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="ББ", callback_data=f"pvp_shoot_ap_{code}"),
            InlineKeyboardButton(text="БП (Голда)", callback_data=f"pvp_shoot_apcr_{code}"),
            InlineKeyboardButton(text="ОФ", callback_data=f"pvp_shoot_he_{code}"),
        ],
        [
            InlineKeyboardButton(text="📐 Ромб", callback_data=f"pvp_stance_angled_{code}"),
            InlineKeyboardButton(text="🛡 Укрытие", callback_data=f"pvp_stance_toggle_cover_{code}"),
        ],
    ])


async def _start_pvp_battle(code: str):
    room = ROOMS[code]
    room["status"] = "battle"
    room["turn_index"] = 0
    text = f"🔥 <b>PvP Бой начался!</b> (Комната <code>{code}</code>)\n\n"
    for uid in room["players"]:
        tank_name = room["tanks"][uid]
        stats = TANKS_DB.get(tank_name, {"hp": 1800, "damage": 400, "pen": 250, "armor": 150, "reload": 10.0}).copy()
        room["hp"][uid] = stats["hp"]
        room["max_hp"][uid] = stats["hp"]
        room["stance"][uid] = "open"
        room["stats"][uid] = stats
        text += f"👤 <b>{get_display_name(uid)}</b>, {tank_name} (HP: {stats['hp']})\n"
    first_uid = room["players"][0]
    text += f"\nХод игрока: <b>{get_display_name(first_uid)}</b>"
    for uid in room["players"]:
        try:
            kb = _pvp_action_kb(code) if uid == first_uid else None
            await bot.send_message(int(uid), text, parse_mode="HTML", reply_markup=kb)
        except Exception:
            pass


@battle_router.callback_query(F.data.startswith("pvp_stance_"))
async def cb_pvp_stance(callback: CallbackQuery):
    parts = callback.data.split("_")
    action = parts[2]
    code = parts[-1]
    uid = str(callback.from_user.id)
    if code not in ROOMS or ROOMS[code]["status"] != "battle":
        return
    room = ROOMS[code]
    if uid != room["players"][room["turn_index"]]:
        await callback.answer("Не твой ход.", show_alert=True)
        return

    if action == "toggle" and len(parts) >= 5 and parts[3] == "cover":
        stance = "open" if room["stance"].get(uid) == "cover" else "cover"
    else:
        stance = action

    room["stance"][uid] = stance
    room["turn_index"] = (room["turn_index"] + 1) % len(room["players"])
    next_uid = room["players"][room["turn_index"]]
    await callback.answer(STANCE_LABELS.get(stance, stance))
    text = (
        f"🚜 <b>{get_display_name(uid)}</b> сменил позицию: <b>{STANCE_LABELS.get(stance, stance)}</b>.\n\n"
        f"Следующий ход: <b>{get_display_name(next_uid)}</b>"
    )
    for p in room["players"]:
        try:
            kb = _pvp_action_kb(code) if p == next_uid else None
            await bot.send_message(int(p), text, parse_mode="HTML", reply_markup=kb)
        except Exception:
            pass


@battle_router.callback_query(F.data.startswith("pvp_shoot_"))
async def cb_pvp_shoot(callback: CallbackQuery):
    parts = callback.data.split("_")
    ammo = parts[2]
    code = parts[3]
    uid = str(callback.from_user.id)
    if code not in ROOMS or ROOMS[code]["status"] != "battle":
        return
    room = ROOMS[code]
    if uid != room["players"][room["turn_index"]]:
        await callback.answer("Не твой ход.", show_alert=True)
        return
    if ammo == "apcr":
        cons = USERS.get(uid, {}).setdefault("consumables", {"repair": 0, "adrenaline": 0, "gold_shells": 0})
        if cons.get("gold_shells", 0) <= 0:
            await callback.answer("🔥 Голдовые снаряды закончились.", show_alert=True)
            return
    enemies = [p for p in room["players"] if p != uid]
    kb = InlineKeyboardMarkup(inline_keyboard=[])
    for enemy in enemies:
        kb.inline_keyboard.append([
            InlineKeyboardButton(text=f"🎯 Цель: {get_display_name(enemy)}", callback_data=f"pvp_target_{code}_{enemy}_{ammo}")
        ])
    await callback.message.edit_text("Выбери цель:", reply_markup=kb)
    await callback.answer()


@battle_router.callback_query(F.data.startswith("pvp_target_"))
async def cb_pvp_target(callback: CallbackQuery):
    parts = callback.data.split("_")
    code = parts[2]
    target_id = parts[3]
    ammo = parts[4]
    uid = str(callback.from_user.id)
    if code not in ROOMS or ROOMS[code]["status"] != "battle":
        return
    room = ROOMS[code]
    if uid != room["players"][room["turn_index"]]:
        return

    if ammo == "apcr":
        cons = USERS.get(uid, {}).setdefault("consumables", {"repair": 0, "adrenaline": 0, "gold_shells": 0})
        if cons.get("gold_shells", 0) <= 0:
            await callback.answer("🔥 Голдовые снаряды закончились.", show_alert=True)
            return
        cons["gold_shells"] -= 1

    damage, _, msg = calculate_blitz_shot(
        room["stats"][uid],
        room["stats"][target_id],
        ammo,
        attacker_stance=room["stance"].get(uid, "open"),
        target_stance=room["stance"].get(target_id, "open"),
    )
    room["hp"][target_id] -= damage
    rem_hp = max(0, room["hp"][target_id])
    text = (
        f"💥 <b>{get_display_name(uid)}</b> -> <b>{get_display_name(target_id)}</b>\n{msg}\n"
        f"❤️ У {get_display_name(target_id)} осталось <b>{rem_hp}/{room['max_hp'][target_id]} HP</b>."
    )

    if room["hp"][target_id] <= 0:
        text += f"\n\n💀 <b>{get_display_name(target_id)}</b> уничтожен."
        room["players"].remove(target_id)
        if room["turn_index"] >= len(room["players"]):
            room["turn_index"] = 0

        USERS[target_id]["losses"] += 1
        USERS[target_id]["battles"] += 1
        add_credits(target_id, 150)

        if len(room["players"]) == 1:
            winner = room["players"][0]
            gold_reward = random.randint(35, 60)
            credits_reward = random.randint(500, 900)
            add_gold(winner, gold_reward)
            add_credits(winner, credits_reward)
            USERS[winner]["wins"] += 1
            USERS[winner]["battles"] += 1
            if not room.get("is_friendly"):
                USERS[winner]["event_tokens"] = USERS[winner].get("event_tokens", 0) + 3
            unlock_achievement(winner, "first_win")
            text += (
                f"\n\n🏆 <b>Победитель: {get_display_name(winner)}</b>\n"
                f"🟡 +{gold_reward} Золота | ⚪ +{credits_reward} Кредитов"
            )
            save_users()

            kb_winner = InlineKeyboardMarkup(
                inline_keyboard=[[InlineKeyboardButton(text="🤝 Добавить в друзья", callback_data=f"friend_req_{target_id}")]]
            )
            kb_loser = InlineKeyboardMarkup(
                inline_keyboard=[[InlineKeyboardButton(text="🤝 Добавить в друзья", callback_data=f"friend_req_{winner}")]]
            )

            try:
                await bot.send_message(int(winner), text, parse_mode="HTML", reply_markup=kb_winner)
            except Exception:
                pass
            try:
                await bot.send_message(int(target_id), text, parse_mode="HTML", reply_markup=kb_loser)
            except Exception:
                pass
            del ROOMS[code]
            return

    room["turn_index"] = (room["turn_index"] + 1) % len(room["players"])
    next_uid = room["players"][room["turn_index"]]
    save_users()

    for p in room["players"]:
        try:
            msg_text = text + f"\n\nСледующий ход: <b>{get_display_name(next_uid)}</b>"
            kb = _pvp_action_kb(code) if p == next_uid else None
            await bot.send_message(int(p), msg_text, parse_mode="HTML", reply_markup=kb)
        except Exception:
            pass
    await callback.answer()

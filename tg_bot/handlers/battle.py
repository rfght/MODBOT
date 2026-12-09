import random
import string
import time
from aiogram import F, Router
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

CRIT_LABELS = {
    "track": "Сбита гусеница (нельзя сменить позицию)",
    "gun": "Повреждено орудие (-25% точности)",
    "ammo": "Повреждена боеукладка (+35% КД)",
}


def _tank_tier(tank_name: str) -> int:
    return TANKS_DB.get(tank_name, {}).get("tier", 10)


def _tier_ok(tier_a: int, tier_b: int) -> bool:
    """Разрешённые пары: разница уровней не больше 1."""
    return abs(tier_a - tier_b) <= 1


def _pick_bot_tank(player_tank: str) -> str:
    """Подбирает танк бота в диапазоне уровней игрока ±1."""
    p_tier = _tank_tier(player_tank)
    candidates = [
        name for name, stats in TANKS_DB.items()
        if name != player_tank and _tier_ok(stats.get("tier", 10), p_tier)
    ]
    if candidates:
        return random.choice(candidates)
    # fallback: любой танк того же уровня
    same_tier = [n for n, s in TANKS_DB.items() if n != player_tank and s.get("tier") == p_tier]
    return random.choice(same_tier) if same_tier else "ИС-7"


def _hp_bar(current: int, maximum: int, length: int = 10) -> str:
    maximum = max(1, maximum)
    ratio = max(0.0, min(1.0, current / maximum))
    filled = int(round(ratio * length))
    return "🟩" * filled + "⬛" * (length - filled)


def calculate_blitz_shot(
    attacker_stats: dict,
    target_stats: dict,
    ammo_type: str,
    attacker_stance: str = "open",
    target_stance: str = "open",
    attacker_crit: str | None = None,
    adrenaline_active: bool = False,
):
    miss_chance = 0.08
    if attacker_stance == "open":
        miss_chance += 0.04
    elif attacker_stance == "cover":
        miss_chance -= 0.03
    if target_stance == "cover":
        miss_chance += 0.14
    if attacker_crit == "gun":
        miss_chance += 0.18

    if random.random() < max(0.03, min(0.55, miss_chance)):
        return 0, None, "Промах! Снаряд прошёл мимо корпуса."

    pen_mult = random.uniform(0.92, 1.08)
    if ammo_type == "apcr":
        pen_mult *= 1.35
    effective_pen = attacker_stats["pen"] * pen_mult

    armor_mult = 1.0
    if target_stance == "angled":
        armor_mult = 1.38
    elif target_stance == "cover":
        armor_mult = 1.18
    effective_armor = target_stats["armor"] * armor_mult

    dmg_mult = random.uniform(0.80, 1.20)
    if adrenaline_active:
        dmg_mult *= 1.15
    if target_stance == "cover":
        dmg_mult *= 0.85

    new_crit = None
    if ammo_type in ("ap", "apcr"):
        if effective_pen < effective_armor:
            if effective_pen >= effective_armor * 0.85 and random.random() < 0.25:
                new_crit = "track"
                return 0, new_crit, f"Рикошет от брони ({int(effective_armor)} мм), но сбита гусеница!"
            return 0, None, f"Рикошет / Не пробил! Приведённая броня {int(effective_armor)} мм."

        final_dmg = max(50, int(attacker_stats["damage"] * dmg_mult))
        if random.random() < 0.18:
            new_crit = random.choice(["track", "gun", "ammo"])
        ammo_name = "БП (Голда)" if ammo_type == "apcr" else "ББ"
        crit_note = f" + {CRIT_LABELS[new_crit]}" if new_crit else ""
        return final_dmg, new_crit, f"Пробитие ({ammo_name})! Урон: <b>-{final_dmg}</b>{crit_note}"

    # ОФ (фугас)
    splash_ratio = 0.45 if effective_pen < effective_armor else 0.72
    final_dmg = max(35, int(attacker_stats["damage"] * splash_ratio * dmg_mult))
    if random.random() < 0.28:
        new_crit = random.choice(["track", "gun"])
    crit_note = f" + {CRIT_LABELS[new_crit]}" if new_crit else ""
    return final_dmg, new_crit, f"ОФ накрыл броню! Урон: <b>-{final_dmg}</b>{crit_note}"


def _build_pve_keyboard(uid: str, data: dict) -> InlineKeyboardMarkup:
    cons = USERS.get(uid, {}).get("consumables", {})
    gold_shells = cons.get("gold_shells", 0)
    repairs = cons.get("repair", 0)
    adrenalines = cons.get("adrenaline", 0)
    p_crit = data.get("p_crit")
    adr_active = data.get("p_adrenaline", False)

    rows = [
        [
            InlineKeyboardButton(text="ББ", callback_data="pve_shoot_ap"),
            InlineKeyboardButton(text=f"БП Голда ({gold_shells})", callback_data="pve_shoot_apcr"),
            InlineKeyboardButton(text="ОФ", callback_data="pve_shoot_he"),
        ],
        [
            InlineKeyboardButton(text="📐 Ромб", callback_data="pve_stance_angled"),
            InlineKeyboardButton(text="🛡 В укрытие", callback_data="pve_stance_cover"),
        ],
        [
            InlineKeyboardButton(
                text=f"🔧 Ремкомплект ({repairs})" + (" ❗" if p_crit else ""),
                callback_data="pve_item_repair",
            ),
            InlineKeyboardButton(
                text=f"⚡ Адреналин ({adrenalines})" + (" ✅" if adr_active else ""),
                callback_data="pve_item_adrenaline",
            ),
        ],
        [InlineKeyboardButton(text="🏳️ Сдаться", callback_data="pve_surrender")],
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _render_pve_hud(data: dict, log_lines: list[str], extra_note: str = "") -> str:
    p_hp = max(0, data["p_hp"])
    p_max = data["p_max_hp"]
    e_hp = max(0, data["e_hp"])
    e_max = data["e_max_hp"]
    p_stance = STANCE_LABELS.get(data.get("p_stance", "open"), "Позиция")
    e_stance = STANCE_LABELS.get(data.get("e_stance", "open"), "Позиция")
    p_crit = data.get("p_crit")
    e_crit = data.get("e_crit")

    status_lines = []
    if p_crit:
        status_lines.append(f"⚠️ Твой крит: {CRIT_LABELS[p_crit]}")
    if data.get("p_adrenaline"):
        status_lines.append("⚡ Активен Адреналин (+15% урон, ускорено КД)")
    if e_crit:
        status_lines.append(f"Крит врага: {CRIT_LABELS[e_crit]}")

    log_block = "\n".join(log_lines) if log_lines else "Бой начался! Занимай позицию или открывай огонь."
    status_block = ("\n" + "\n".join(status_lines)) if status_lines else ""
    note_block = f"\n<i>{extra_note}</i>" if extra_note else ""

    return (
        f"<b>Тактический бой vs Бот</b>\n\n"
        f"🛡 <b>{data['p_tank']}</b> (Ты)\n"
        f"{_hp_bar(p_hp, p_max)} <b>{p_hp}/{p_max} HP</b> | {p_stance}\n\n"
        f"🎯 <b>{data['e_tank']}</b> (Противник)\n"
        f"{_hp_bar(e_hp, e_max)} <b>{e_hp}/{e_max} HP</b> | {e_stance}"
        f"{status_block}\n\n"
        f"<b>События хода:</b>\n{log_block}{note_block}"
    )


@battle_router.callback_query(F.data == "battle_menu")
async def cb_battle_menu(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    uid = str(callback.from_user.id)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=tr(uid, "battle_bot"), callback_data="battle_vs_bot")],
        [InlineKeyboardButton(text=tr(uid, "battle_create"), callback_data="create_room")],
        [InlineKeyboardButton(text="Дружеский бой", callback_data="create_friendly_room")],
        [InlineKeyboardButton(text=tr(uid, "battle_join"), callback_data="join_by_code")],
        [InlineKeyboardButton(text=tr(uid, "battle_list"), callback_data="list_rooms")],
        [InlineKeyboardButton(text=tr(uid, "battle_back"), callback_data="back_to_profile")],
    ])
    await callback.message.edit_text(
        tr(uid, "battle_desc") + "\n\n" + tr(uid, "battle_choose"),
        parse_mode="HTML",
        reply_markup=kb,
    )
    await callback.answer()


@battle_router.callback_query(F.data == "battle_vs_bot")
async def cb_battle_vs_bot(callback: CallbackQuery, state: FSMContext):
    uid = str(callback.from_user.id)
    data = USERS.get(uid, default_user_data())
    owned_tanks = data.get("tanks", ["FV215B 183"])

    kb = InlineKeyboardMarkup(inline_keyboard=[])
    for tank in owned_tanks[:10]:
        st = TANKS_DB.get(tank, {})
        tier = st.get("tier", "?")
        label = f"{tank} (T{tier} | HP:{st.get('hp', '?')} | Урон:{st.get('damage', '?')})"
        kb.inline_keyboard.append([InlineKeyboardButton(text=label, callback_data=f"start_bot_fight_{tank}")])
    kb.inline_keyboard.append([InlineKeyboardButton(text="🔙 Назад", callback_data="battle_menu")])

    await callback.message.edit_text(
        "<b>Бой с ботом</b>\n\nВыбери танк из своего ангара. Противник будет подобран в диапазоне твоего уровня ±1.",
        parse_mode="HTML",
        reply_markup=kb,
    )
    await callback.answer()


@battle_router.callback_query(F.data.startswith("start_bot_fight_"))
async def cb_start_bot_fight(callback: CallbackQuery, state: FSMContext):
    uid = str(callback.from_user.id)
    tank_name = callback.data.replace("start_bot_fight_", "")

    tank_stats = TANKS_DB.get(tank_name, {"hp": 1800, "damage": 950, "pen": 300, "armor": 152, "reload": 18.5, "tier": 10}).copy()
    bot_tank_name = _pick_bot_tank(tank_name)
    bot_stats = TANKS_DB.get(bot_tank_name, {"hp": 2100, "damage": 460, "pen": 260, "armor": 180, "reload": 12.0, "tier": 10}).copy()

    if uid not in USERS:
        USERS[uid] = default_user_data()
    USERS[uid]["selected_tank"] = tank_name
    save_users()

    battle_data = {
        "is_pve": True,
        "p_hp": tank_stats["hp"],
        "p_max_hp": tank_stats["hp"],
        "e_hp": bot_stats["hp"],
        "e_max_hp": bot_stats["hp"],
        "p_tank": tank_name,
        "e_tank": bot_tank_name,
        "p_reload_ready": 0.0,
        "p_stats": tank_stats,
        "e_stats": bot_stats,
        "p_stance": "cover",
        "e_stance": random.choice(["cover", "angled"]),
        "p_crit": None,
        "e_crit": None,
        "p_adrenaline": False,
        "total_damage": 0,
        "shots_fired": 0,
    }

    await state.set_state(UserState.in_battle)
    await state.update_data(**battle_data)

    text = _render_pve_hud(battle_data, ["Разведка обнаружила цель! Твой танк стартует в укрытии."])
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=_build_pve_keyboard(uid, battle_data))
    await callback.answer()


async def _run_bot_turn(uid: str, data: dict) -> list[str]:
    logs = []
    e_stats = data["e_stats"]
    p_stats = data["p_stats"]

    if data.get("e_crit") and random.random() < 0.45:
        data["e_crit"] = None
        logs.append("Противник использовал ремкомплект и починил модуль!")

    if data["e_hp"] < data["e_max_hp"] * 0.35 and random.random() < 0.45:
        data["e_stance"] = "cover"
        logs.append("Враг откатился за укрытие, но ведёт ответный огонь!")
    elif random.random() < 0.35:
        data["e_stance"] = "angled"
    else:
        data["e_stance"] = "open"

    bot_ammo = "he" if data.get("p_stance") == "angled" and random.random() < 0.45 else random.choices(["ap", "he"], weights=[0.82, 0.18])[0]
    b_dmg, b_crit, b_msg = calculate_blitz_shot(
        e_stats,
        p_stats,
        bot_ammo,
        attacker_stance=data["e_stance"],
        target_stance=data.get("p_stance", "open"),
        attacker_crit=data.get("e_crit"),
    )
    data["p_hp"] -= b_dmg
    if b_crit and not data.get("p_crit"):
        data["p_crit"] = b_crit
    logs.append(f"Враг: {b_msg}")
    return logs


async def _finish_pve_battle(callback: CallbackQuery, state: FSMContext, uid: str, data: dict, victory: bool, log_lines: list[str]):
    total_damage = data.get("total_damage", 0)
    if victory:
        gold_reward = random.randint(25, 45) + (15 if total_damage >= 1200 else 0)
        credits_reward = random.randint(350, 650) + int(total_damage * 0.25)
        tokens = 3 if total_damage >= 1000 else (2 if total_damage >= 450 else 1)
        add_gold(uid, gold_reward)
        add_credits(uid, credits_reward)
        USERS[uid]["wins"] += 1
        USERS[uid]["battles"] += 1
        USERS[uid]["event_tokens"] = USERS[uid].get("event_tokens", 0) + tokens
        save_users()
        unlock_achievement(uid, "first_win")
        summary = (
            f"<b>ПОБЕДА!</b> Вражеский <b>{data['e_tank']}</b> уничтожен.\n\n"
            f"📊 Нанесено урона: <b>{total_damage}</b>\n"
            f"🟡 Золото: <b>+{gold_reward}</b>\n"
            f"⚪ Кредиты: <b>+{credits_reward}</b>\n"
            f"🎫 {EVENT_CURRENCY}: <b>+{tokens}</b>"
        )
    else:
        credits_reward = 120 + int(total_damage * 0.1)
        tokens = 1 if total_damage >= 800 else 0
        add_credits(uid, credits_reward)
        USERS[uid]["losses"] += 1
        USERS[uid]["battles"] += 1
        USERS[uid]["event_tokens"] = USERS[uid].get("event_tokens", 0) + tokens
        save_users()
        summary = (
            f"<b>ПОРАЖЕНИЕ!</b> Твой танк подбит.\n\n"
            f"📊 Нанесено урона: <b>{total_damage}</b>\n"
            f"⚪ Кредиты: <b>+{credits_reward}</b>\n"
            f"🎫 {EVENT_CURRENCY}: <b>+{tokens}</b>"
        )

    full_text = "\n".join(log_lines) + "\n\n" + summary
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔄 Ещё бой", callback_data="battle_vs_bot")],
        [InlineKeyboardButton(text="🔙 В меню боёв", callback_data="battle_menu")],
    ])
    await callback.message.edit_text(full_text, parse_mode="HTML", reply_markup=kb)
    await state.clear()


@battle_router.callback_query(F.data.startswith("pve_item_"), UserState.in_battle)
async def cb_pve_item(callback: CallbackQuery, state: FSMContext):
    uid = str(callback.from_user.id)
    data = await state.get_data()
    if not data.get("is_pve"):
        await callback.answer()
        return

    item = callback.data.replace("pve_item_", "")
    cons = USERS.get(uid, {}).setdefault("consumables", {"repair": 0, "adrenaline": 0, "gold_shells": 0})

    if item == "repair":
        if not data.get("p_crit"):
            await callback.answer("Модули целы — ремонт не требуется!", show_alert=True)
            return
        if cons.get("repair", 0) <= 0:
            await callback.answer("Ремкомплекты закончились! Купи в Магазине за кредиты.", show_alert=True)
            return
        cons["repair"] -= 1
        save_users()
        data["p_crit"] = None
        await state.update_data(**data)
        await callback.answer("🔧 Модули отремонтированы!")
        text = _render_pve_hud(data, ["Ты использовал Ремкомплект — все повреждения устранены!"], "Ход продолжается, стреляй или меняй позицию.")
        await callback.message.edit_text(text, parse_mode="HTML", reply_markup=_build_pve_keyboard(uid, data))
        return

    if item == "adrenaline":
        if data.get("p_adrenaline"):
            await callback.answer("Адреналин уже активирован на этот залп!", show_alert=True)
            return
        if cons.get("adrenaline", 0) <= 0:
            await callback.answer("Адреналин закончился! Купи в Магазине за кредиты.", show_alert=True)
            return
        cons["adrenaline"] -= 1
        save_users()
        data["p_adrenaline"] = True
        data["p_reload_ready"] = 0.0
        await state.update_data(**data)
        await callback.answer("⚡ Адреналин активирован!")
        text = _render_pve_hud(data, ["Активирован Адреналин! Орудие заряжено мгновенно (+15% урона)."])
        await callback.message.edit_text(text, parse_mode="HTML", reply_markup=_build_pve_keyboard(uid, data))


@battle_router.callback_query(F.data.startswith("pve_stance_"), UserState.in_battle)
async def cb_pve_stance(callback: CallbackQuery, state: FSMContext):
    uid = str(callback.from_user.id)
    data = await state.get_data()
    if not data.get("is_pve"):
        await callback.answer()
        return

    if data.get("p_crit") == "track":
        await callback.answer("💥 Гусеница сбита! Сначала почини ремкомплектом.", show_alert=True)
        return

    stance = callback.data.replace("pve_stance_", "")
    data["p_stance"] = stance
    await callback.answer(f"Позиция: {STANCE_LABELS.get(stance, stance)}")

    logs = [f"Ты сменил позицию: <b>{STANCE_LABELS.get(stance, stance)}</b>."]
    logs.extend(await _run_bot_turn(uid, data))

    if data["p_hp"] <= 0:
        await _finish_pve_battle(callback, state, uid, data, False, logs)
        return

    await state.update_data(**data)
    text = _render_pve_hud(data, logs)
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=_build_pve_keyboard(uid, data))


@battle_router.callback_query(F.data.startswith("pve_shoot_"), UserState.in_battle)
async def cb_pve_shoot(callback: CallbackQuery, state: FSMContext):
    uid = str(callback.from_user.id)
    data = await state.get_data()
    if not data.get("is_pve"):
        await callback.answer()
        return

    now = time.time()
    rem_cd = data.get("p_reload_ready", 0.0) - now
    if rem_cd > 0:
        await callback.answer(f"⏱ Перезарядка: ещё {rem_cd:.1f} сек.!", show_alert=True)
        return

    ammo = callback.data.replace("pve_shoot_", "")
    if ammo == "apcr":
        cons = USERS.get(uid, {}).setdefault("consumables", {"repair": 0, "adrenaline": 0, "gold_shells": 0})
        if cons.get("gold_shells", 0) <= 0:
            await callback.answer("🔥 Голдовые снаряды закончились! Купи в Магазине за кредиты.", show_alert=True)
            return
        cons["gold_shells"] -= 1
        save_users()

    await callback.answer()
    if data.get("p_stance") == "cover":
        data["p_stance"] = "open"

    dmg, crit, msg = calculate_blitz_shot(
        data["p_stats"],
        data["e_stats"],
        ammo,
        attacker_stance=data.get("p_stance", "open"),
        target_stance=data.get("e_stance", "open"),
        attacker_crit=data.get("p_crit"),
        adrenaline_active=data.get("p_adrenaline", False),
    )
    data["e_hp"] -= dmg
    data["total_damage"] = data.get("total_damage", 0) + dmg
    data["shots_fired"] = data.get("shots_fired", 0) + 1
    if crit and not data.get("e_crit"):
        data["e_crit"] = crit

    logs = [f"Ты: {msg}"]

    if data["e_hp"] <= 0:
        await _finish_pve_battle(callback, state, uid, data, True, logs)
        return

    logs.extend(await _run_bot_turn(uid, data))

    if data["p_hp"] <= 0:
        await _finish_pve_battle(callback, state, uid, data, False, logs)
        return

    base_cd = min(6.0, max(2.0, data["p_stats"].get("reload", 10.0) * 0.35))
    if data.get("p_crit") == "ammo":
        base_cd *= 1.35
    if data.get("p_adrenaline"):
        base_cd *= 0.70
        data["p_adrenaline"] = False

    data["p_reload_ready"] = time.time() + base_cd
    await state.update_data(**data)

    text = _render_pve_hud(data, logs, f"⏱ Перезарядка орудия: {base_cd:.1f} сек.")
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=_build_pve_keyboard(uid, data))


@battle_router.callback_query(F.data == "pve_surrender", UserState.in_battle)
async def cb_pve_surrender(callback: CallbackQuery, state: FSMContext):
    await callback.answer("Ты сдался")
    uid = str(callback.from_user.id)
    USERS[uid]["losses"] += 1
    USERS[uid]["battles"] += 1
    save_users()
    await state.clear()
    await callback.message.edit_text(
        "🏳️ Ты вышел из боя.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="В меню", callback_data="battle_menu")]]),
    )


# --- PvP комнаты ---

async def _create_room_common(callback: CallbackQuery, state: FSMContext, friendly: bool):
    uid = str(callback.from_user.id)
    player_tank = USERS.get(uid, {}).get("selected_tank", "FV215B 183")
    player_tier = _tank_tier(player_tank)

    code = "".join(random.choices(string.ascii_uppercase + string.digits, k=4))
    ROOMS[code] = {
        "players": [uid],
        "max_players": 2,
        "is_private": False,
        "status": "waiting",
        "friendly": friendly,
        "host_tier": player_tier,
        "host_tank": player_tank,
        "hp": {},
        "max_hp": {},
        "tank": {},
        "stats": {},
        "stance": {},
        "reload": {},
    }

    prefix = "🤝 Дружеская комната" if friendly else "🏠 Комната"
    await state.clear()
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔒 Скрыть комнату", callback_data=f"hide_{code}")],
        [InlineKeyboardButton(text="⚔️ Начать бой", callback_data=f"start_battle_{code}")],
        [InlineKeyboardButton(text="🚪 Выйти", callback_data=f"leave_{code}")],
    ])
    await callback.message.edit_text(
        f"{prefix}: <code>{code}</code>\n"
        f"Игроков: 1/2\n"
        f"Твой танк: <b>{player_tank}</b> (T{player_tier})\n\n"
        f"<i>В комнату может зайти только танк уровня {player_tier - 1}–{player_tier + 1}.</i>",
        parse_mode="HTML",
        reply_markup=kb,
    )
    await callback.answer()


@battle_router.callback_query(F.data == "create_room")
async def cb_create_room(callback: CallbackQuery, state: FSMContext):
    uid = str(callback.from_user.id)
    owned_tanks = USERS.get(uid, default_user_data()).get("tanks", ["FV215B 183"])
    if not owned_tanks:
        await callback.answer("У тебя нет танков в ангаре.", show_alert=True)
        return
    kb = InlineKeyboardMarkup(inline_keyboard=[])
    for tank in owned_tanks[:10]:
        st = TANKS_DB.get(tank, {})
        tier = st.get("tier", "?")
        kb.inline_keyboard.append([
            InlineKeyboardButton(text=f"{tank} (T{tier})", callback_data=f"pick_room_tank_{tank}")
        ])
    kb.inline_keyboard.append([InlineKeyboardButton(text="🔙 Назад", callback_data="battle_menu")])
    await state.set_state(UserState.choosing_size)
    await callback.message.edit_text(
        "<b>Создание комнаты</b>\n\nВыбери танк, на котором будешь играть:",
        parse_mode="HTML",
        reply_markup=kb,
    )
    await callback.answer()


@battle_router.callback_query(F.data.startswith("pick_room_tank_"))
async def cb_pick_room_tank(callback: CallbackQuery, state: FSMContext):
    uid = str(callback.from_user.id)
    tank = callback.data.replace("pick_room_tank_", "")
    USERS.setdefault(uid, default_user_data())["selected_tank"] = tank
    save_users()
    await _create_room_common(callback, state, friendly=False)


@battle_router.callback_query(F.data == "create_friendly_room")
async def cb_create_friendly_room(callback: CallbackQuery, state: FSMContext):
    uid = str(callback.from_user.id)
    owned_tanks = USERS.get(uid, default_user_data()).get("tanks", ["FV215B 183"])
    if not owned_tanks:
        await callback.answer("У тебя нет танков в ангаре.", show_alert=True)
        return
    kb = InlineKeyboardMarkup(inline_keyboard=[])
    for tank in owned_tanks[:10]:
        st = TANKS_DB.get(tank, {})
        tier = st.get("tier", "?")
        kb.inline_keyboard.append([
            InlineKeyboardButton(text=f"{tank} (T{tier})", callback_data=f"pick_friendly_tank_{tank}")
        ])
    kb.inline_keyboard.append([InlineKeyboardButton(text="🔙 Назад", callback_data="battle_menu")])
    await state.set_state(UserState.choosing_size)
    await callback.message.edit_text(
        "<b>Дружеский бой</b>\n\nВыбери танк, на котором будешь играть:",
        parse_mode="HTML",
        reply_markup=kb,
    )
    await callback.answer()


@battle_router.callback_query(F.data.startswith("pick_friendly_tank_"))
async def cb_pick_friendly_tank(callback: CallbackQuery, state: FSMContext):
    uid = str(callback.from_user.id)
    tank = callback.data.replace("pick_friendly_tank_", "")
    USERS.setdefault(uid, default_user_data())["selected_tank"] = tank
    save_users()
    await _create_room_common(callback, state, friendly=True)


@battle_router.callback_query(F.data.startswith("hide_"))
async def cb_hide_room(callback: CallbackQuery):
    code = callback.data.replace("hide_", "")
    if code in ROOMS:
        ROOMS[code]["is_private"] = True
        await callback.message.edit_text(callback.message.text + "\n🔒 Скрыто", parse_mode="HTML")
    await callback.answer()


@battle_router.callback_query(F.data.startswith("leave_"))
async def cb_leave_room(callback: CallbackQuery, state: FSMContext):
    code = callback.data.replace("leave_", "")
    if code in ROOMS:
        del ROOMS[code]
    await callback.answer("Вышел")
    await cb_back_to_profile(callback, state)


@battle_router.callback_query(F.data == "join_by_code")
async def cb_join_by_code(callback: CallbackQuery, state: FSMContext):
    await state.set_state(UserState.entering_code)
    await callback.message.edit_text("Введи код комнаты:")
    await callback.answer()


@battle_router.message(UserState.entering_code)
async def process_code(message: Message, state: FSMContext):
    code = message.text.strip().upper()
    await state.clear()
    uid = str(message.from_user.id)
    if code not in ROOMS:
        await message.answer("❌ Комната не найдена.")
        return
    room = ROOMS[code]
    if room["status"] != "waiting" or len(room["players"]) >= room["max_players"]:
        await message.answer("❌ Нельзя зайти.")
        return
    if uid in room["players"]:
        await message.answer("Ты уже тут.")
        return

    my_tank = USERS.get(uid, {}).get("selected_tank", "FV215B 183")
    my_tier = _tank_tier(my_tank)

    if not room.get("friendly"):
        host_tier = room.get("host_tier", my_tier)
        if not _tier_ok(my_tier, host_tier):
            await message.answer(
                f"❌ Твой танк <b>{my_tank}</b> (T{my_tier}) не подходит: "
                f"в комнате допускаются уровни {host_tier - 1}–{host_tier + 1}.\n"
                f"<i>Хочешь на разных уровнях — создай Дружеский бой.</i>",
                parse_mode="HTML",
            )
            return

    room["players"].append(uid)
    if len(room["players"]) == room["max_players"]:
        await start_room_battle(code)
    else:
        await message.answer(f"✅ В комнате {code}. Ждём ({len(room['players'])}/{room['max_players']}).")


@battle_router.callback_query(F.data == "list_rooms")
async def cb_list_rooms(callback: CallbackQuery):
    open_rooms = {k: v for k, v in ROOMS.items() if v["status"] == "waiting" and not v["is_private"]}
    if not open_rooms:
        await callback.answer("Нет открытых комнат.", show_alert=True)
        return
    lines = ["<b>Открытые комнаты:</b>"]
    for c, r in open_rooms.items():
        kind = "🤝" if r.get("friendly") else "⚔️"
        host_tier = r.get("host_tier", "?")
        lines.append(f"{kind} <code>{c}</code> | {len(r['players'])}/{r['max_players']} | T{host_tier}±1")
    await callback.message.edit_text(
        "\n".join(lines),
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🔙 Назад", callback_data="battle_menu")]]),
    )
    await callback.answer()


@battle_router.callback_query(F.data.startswith("start_battle_"))
async def cb_start_battle_manual(callback: CallbackQuery):
    code = callback.data.replace("start_battle_", "")
    if code in ROOMS and len(ROOMS[code]["players"]) >= 2:
        await callback.message.edit_text("⚔️ Бой начинается...")
        await start_room_battle(code)
    else:
        await callback.answer("Нужно минимум 2 игрока в комнате!", show_alert=True)


def _pvp_turn_kb(code: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="ББ", callback_data=f"pvp_shoot_ap_{code}"),
            InlineKeyboardButton(text="БП (Голда)", callback_data=f"pvp_shoot_apcr_{code}"),
            InlineKeyboardButton(text="ОФ", callback_data=f"pvp_shoot_he_{code}"),
        ],
        [
            InlineKeyboardButton(text="📐 Ромб", callback_data=f"pvp_stance_angled_{code}"),
            InlineKeyboardButton(text="🛡 Укрытие", callback_data=f"pvp_stance_cover_{code}"),
        ],
    ])


async def start_room_battle(code: str):
    room = ROOMS[code]
    room["status"] = "battle"
    room["turn_index"] = 0
    room["reload"] = {p: 0 for p in room["players"]}
    room["stance"] = {p: "cover" for p in room["players"]}
    text = "<b>PvP Бой начался!</b>\n\n"
    if room.get("friendly"):
        text = "<b>Дружеский бой начался!</b>\n\n"
    for uid in room["players"]:
        tank_name = USERS.get(uid, {}).get("selected_tank", "FV215B 183")
        stats = TANKS_DB.get(tank_name, {"hp": 1800, "damage": 950, "pen": 300, "armor": 152, "reload": 18.5, "tier": 10}).copy()
        room["hp"][uid] = stats["hp"]
        room["max_hp"][uid] = stats["hp"]
        room["tank"][uid] = tank_name
        room["stats"][uid] = stats
        text += f"{get_display_name(uid)} — {tank_name} (T{stats.get('tier', '?')}, HP: {stats['hp']})\n"
    first_uid = room["players"][0]
    text += f"\nХод игрока: <b>{get_display_name(first_uid)}</b>"
    for uid in room["players"]:
        try:
            kb = _pvp_turn_kb(code) if uid == first_uid else None
            await bot.send_message(int(uid), text, parse_mode="HTML", reply_markup=kb)
        except Exception:
            pass


@battle_router.callback_query(F.data.startswith("pvp_stance_"))
async def cb_pvp_stance(callback: CallbackQuery):
    parts = callback.data.split("_")
    stance = parts[2]
    code = parts[3]
    uid = str(callback.from_user.id)
    if code not in ROOMS or ROOMS[code]["status"] != "battle":
        return
    room = ROOMS[code]
    if uid != room["players"][room["turn_index"]]:
        await callback.answer("Не твой ход!", show_alert=True)
        return
    room["stance"][uid] = stance
    room["turn_index"] = (room["turn_index"] + 1) % len(room["players"])
    next_uid = room["players"][room["turn_index"]]
    await callback.answer(f"Позиция: {STANCE_LABELS.get(stance, stance)}")
    text = (
        f"{get_display_name(uid)} занял позицию: <b>{STANCE_LABELS.get(stance, stance)}</b>.\n\n"
        f"Следующий ход: <b>{get_display_name(next_uid)}</b>"
    )
    for p in room["players"]:
        try:
            kb = _pvp_turn_kb(code) if p == next_uid else None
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
        await callback.answer("Не твой ход!", show_alert=True)
        return
    if ammo == "apcr" and not room.get("friendly"):
        cons = USERS.get(uid, {}).setdefault("consumables", {"repair": 0, "adrenaline": 0, "gold_shells": 0})
        if cons.get("gold_shells", 0) <= 0:
            await callback.answer("🔥 Голдовые снаряды закончились!", show_alert=True)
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

    friendly = room.get("friendly", False)

    if ammo == "apcr" and not friendly:
        cons = USERS.get(uid, {}).setdefault("consumables", {"repair": 0, "adrenaline": 0, "gold_shells": 0})
        if cons.get("gold_shells", 0) <= 0:
            await callback.answer("🔥 Голдовые снаряды закончились!", show_alert=True)
            return
        cons["gold_shells"] -= 1

    if room["stance"].get(uid) == "cover":
        room["stance"][uid] = "open"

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
        f"<b>{get_display_name(uid)}</b> → <b>{get_display_name(target_id)}</b>\n{msg}\n"
        f"У {get_display_name(target_id)} осталось <b>{rem_hp}/{room['max_hp'][target_id]} HP</b>."
    )

    if room["hp"][target_id] <= 0:
        text += f"\n\n<b>{get_display_name(target_id)}</b> уничтожен!"
        room["players"].remove(target_id)
        if room["turn_index"] >= len(room["players"]):
            room["turn_index"] = 0

        USERS[target_id]["losses"] += 1
        USERS[target_id]["battles"] += 1
        if not friendly:
            add_credits(target_id, 150)

        if len(room["players"]) == 1:
            winner = room["players"][0]
            if not friendly:
                gold_reward = random.randint(35, 60)
                credits_reward = random.randint(500, 900)
                add_gold(winner, gold_reward)
                add_credits(winner, credits_reward)
                USERS[winner]["event_tokens"] = USERS[winner].get("event_tokens", 0) + 3
                text += (
                    f"\n\n<b>Победитель: {get_display_name(winner)}!</b>\n"
                    f"🟡 +{gold_reward} Золота | ⚪ +{credits_reward} Кредитов | 🎫 +3 {EVENT_CURRENCY}"
                )
            else:
                text += f"\n\n<b>Победитель: {get_display_name(winner)}!</b>"
            USERS[winner]["wins"] += 1
            USERS[winner]["battles"] += 1
            if not friendly:
                unlock_achievement(winner, "first_win")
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
            kb = _pvp_turn_kb(code) if p == next_uid else None
            await bot.send_message(int(p), msg_text, parse_mode="HTML", reply_markup=kb)
        except Exception:
            pass
    await callback.answer()

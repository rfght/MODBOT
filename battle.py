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
from utils import add_xp, get_display_name, tr, unlock_achievement

battle_router = Router()


@battle_router.callback_query(F.data == "battle_menu")
async def cb_battle_menu(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    uid = str(callback.from_user.id)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=tr(uid, "battle_bot"), callback_data="battle_vs_bot")],
        [InlineKeyboardButton(text=tr(uid, "battle_create"), callback_data="create_room")],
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


def calculate_shot(attacker_stats, target_stats, ammo_type):
    if random.random() < 0.10:
        return 0, "Промах! Снаряд ушел мимо."
    pen_variance = random.uniform(0.95, 1.05)
    effective_pen = attacker_stats["pen"] * pen_variance
    target_armor = target_stats["armor"]
    dmg_variance = random.uniform(0.75, 1.25)
    if ammo_type == "ap":
        if effective_pen < target_armor:
            return 0, f"Рикошет! Броня {target_armor} мм выдержала удар."
        final_dmg = int(attacker_stats["damage"] * dmg_variance)
        return final_dmg, f"Пробитие! Урон: {final_dmg}"
    else:
        base_he = attacker_stats["damage"] * 0.5
        final_dmg = int(base_he * dmg_variance)
        return final_dmg, f"ОФ попал! Урон: {final_dmg}"


@battle_router.callback_query(F.data == "battle_vs_bot")
async def cb_battle_vs_bot(callback: CallbackQuery, state: FSMContext):
    uid = str(callback.from_user.id)
    data = USERS.get(uid, default_user_data())
    owned_tanks = data.get("tanks", ["FV215B 183"])

    kb = InlineKeyboardMarkup(inline_keyboard=[])
    for tank in owned_tanks[:10]:
        kb.inline_keyboard.append([InlineKeyboardButton(text=tank, callback_data=f"start_bot_fight_{tank}")])
    kb.inline_keyboard.append([InlineKeyboardButton(text="🔙 Назад", callback_data="battle_menu")])

    await callback.message.edit_text("🤖 <b>Бой с ботом</b>\n\nВыбери танк из своего ангара:", parse_mode="HTML", reply_markup=kb)
    await callback.answer()


@battle_router.callback_query(F.data.startswith("start_bot_fight_"))
async def cb_start_bot_fight(callback: CallbackQuery, state: FSMContext):
    uid = str(callback.from_user.id)
    tank_name = callback.data.replace("start_bot_fight_", "")

    tank_stats = TANKS_DB.get(tank_name, {"hp": 1800, "damage": 950, "pen": 300, "armor": 152, "reload": 18.5}).copy()
    bot_tank_name = random.choice([n for n in TANKS_DB if n != tank_name])
    bot_stats = TANKS_DB[bot_tank_name].copy()

    USERS[uid]["selected_tank"] = tank_name
    save_users()

    await state.set_state(UserState.in_battle)
    await state.update_data(
        is_pve=True,
        p_hp=tank_stats["hp"],
        e_hp=bot_stats["hp"],
        p_tank=tank_name,
        e_tank=bot_tank_name,
        p_reload_ready=0,
        p_stats=tank_stats,
        e_stats=bot_stats,
    )

    text = f"🤖 <b>Бой против бота</b>\n\nТвой танк: <b>{tank_name}</b> (HP: {tank_stats['hp']})\nТанк врага: <b>Неизвестно</b>\n\nТвой ход!"
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💥 Выстрел (ББ)", callback_data="pve_shoot_ap")],
        [InlineKeyboardButton(text="💥 Выстрел (ОФ)", callback_data="pve_shoot_he")],
        [InlineKeyboardButton(text="🏳️ Сдаться", callback_data="pve_surrender")],
    ])
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=kb)
    await callback.answer()


@battle_router.callback_query(F.data.startswith("pve_shoot_"), UserState.in_battle)
async def cb_pve_shoot(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    if not data.get("is_pve"):
        await callback.answer()
        return

    if time.time() < data.get("p_reload_ready", 0):
        await callback.answer("Орудие перезаряжается!", show_alert=True)
        return

    await callback.answer()
    ammo = callback.data.replace("pve_shoot_", "")
    p_stats, e_stats = data["p_stats"], data["e_stats"]
    p_hp, e_hp = data["p_hp"], data["e_hp"]

    damage, msg = calculate_shot(p_stats, e_stats, ammo)
    e_hp -= damage
    total_damage = data.get("total_damage", 0) + damage
    text = f"Ты выстрелил ({'ББ' if ammo == 'ap' else 'ОФ'}): {msg}\n"

    if e_hp <= 0:
        xp_reward = random.randint(50, 100)
        uid = str(callback.from_user.id)
        add_xp(uid, xp_reward)
        USERS[uid]["wins"] += 1
        USERS[uid]["battles"] += 1
        tokens = 3 if total_damage > 1000 else (2 if total_damage > 500 else 1)
        USERS[uid]["event_tokens"] += tokens
        save_users()
        unlock_achievement(uid, "first_win")
        text += (
            f"\n💀 <b>Враг уничтожен!</b>\n🏆 Победа! +{xp_reward} XP.\n"
            f"🎫 +{tokens} {EVENT_CURRENCY}.\n\n👀 Танк врага: <b>{data['e_tank']}</b>"
        )
        await callback.message.edit_text(
            text,
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="В меню", callback_data="battle_menu")]]),
        )
        await state.clear()
        return

    bot_ammo = random.choices(["ap", "he"], weights=[0.8, 0.2])[0]
    b_damage, b_msg = calculate_shot(e_stats, p_stats, bot_ammo)
    p_hp -= b_damage
    text += f"🔫 Враг выстрелил ({'ББ' if bot_ammo == 'ap' else 'ОФ'}): {b_msg}\n"

    if p_hp <= 0:
        uid = str(callback.from_user.id)
        USERS[uid]["losses"] += 1
        USERS[uid]["battles"] += 1
        tokens = 1 if total_damage > 1000 else 0
        USERS[uid]["event_tokens"] += tokens
        save_users()
        text += f"\n💀 <b>Ты уничтожен!</b>\n🎫 +{tokens} {EVENT_CURRENCY}.\nТанк врага: <b>{data['e_tank']}</b>"
        await callback.message.edit_text(
            text,
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="В меню", callback_data="battle_menu")]]),
        )
        await state.clear()
        return

    p_reload_ready = time.time() + p_stats["reload"]
    text += f"\n❤️ HP: {p_hp}\n💀 HP врага: {e_hp}\n⏱ Перезарядка: {p_stats['reload']}с\n\nТвой ход:"
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💥 Выстрел (ББ)", callback_data="pve_shoot_ap")],
        [InlineKeyboardButton(text="💥 Выстрел (ОФ)", callback_data="pve_shoot_he")],
        [InlineKeyboardButton(text="🏳️ Сдаться", callback_data="pve_surrender")],
    ])
    await state.update_data(p_hp=p_hp, e_hp=e_hp, p_reload_ready=p_reload_ready, total_damage=total_damage)
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=kb)


@battle_router.callback_query(F.data == "pve_surrender", UserState.in_battle)
async def cb_pve_surrender(callback: CallbackQuery, state: FSMContext):
    await callback.answer("Ты сдался")
    uid = str(callback.from_user.id)
    USERS[uid]["losses"] += 1
    USERS[uid]["battles"] += 1
    save_users()
    await state.clear()
    await callback.message.edit_text(
        "🏳️ Ты сдался.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="В меню", callback_data="battle_menu")]]),
    )


@battle_router.callback_query(F.data == "create_room")
async def cb_create_room(callback: CallbackQuery, state: FSMContext):
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="1 на 1", callback_data="create_2")],
        [InlineKeyboardButton(text="2 на 2", callback_data="create_4")],
    ])
    await state.set_state(UserState.choosing_size)
    await callback.message.edit_text("Выбери формат:", reply_markup=kb)
    await callback.answer()


@battle_router.callback_query(UserState.choosing_size, F.data.startswith("create_"))
async def cb_create_size(callback: CallbackQuery, state: FSMContext):
    max_players = int(callback.data.replace("create_", ""))
    await state.clear()
    uid = str(callback.from_user.id)
    code = "".join(random.choices(string.ascii_uppercase + string.digits, k=4))
    ROOMS[code] = {
        "players": [uid],
        "max_players": max_players,
        "is_private": False,
        "status": "waiting",
        "hp": {},
        "tank": {},
        "stats": {},
        "reload": {},
    }
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Скрыть", callback_data=f"hide_{code}")],
        [InlineKeyboardButton(text="Начать бой", callback_data=f"start_battle_{code}")],
        [InlineKeyboardButton(text="Выйти", callback_data=f"leave_{code}")],
    ])
    await callback.message.edit_text(f"🏠 Комната: <code>{code}</code>\nИгроков: 1/{max_players}", parse_mode="HTML", reply_markup=kb)
    await callback.answer()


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
    room["players"].append(uid)
    if len(room["players"]) == room["max_players"]:
        await start_room_battle(code)
    else:
        await message.answer(f"✅ В комнате {code}. Ждем ({len(room['players'])}/{room['max_players']}).")


@battle_router.callback_query(F.data == "list_rooms")
async def cb_list_rooms(callback: CallbackQuery):
    open_rooms = {k: v for k, v in ROOMS.items() if v["status"] == "waiting" and not v["is_private"]}
    if not open_rooms:
        await callback.answer("Нет комнат.", show_alert=True)
        return
    lines = ["<b>Комнаты:</b>"] + [f"<code>{c}</code> | {len(r['players'])}/{r['max_players']}" for c, r in open_rooms.items()]
    await callback.message.edit_text(
        "\n".join(lines),
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="Назад", callback_data="battle_menu")]]),
    )
    await callback.answer()


@battle_router.callback_query(F.data.startswith("start_battle_"))
async def cb_start_battle_manual(callback: CallbackQuery):
    code = callback.data.replace("start_battle_", "")
    if code in ROOMS and ROOMS[code]["max_players"] == 2 and len(ROOMS[code]["players"]) >= 1:
        await callback.message.edit_text("⚔️ Бой начинается...")
        await start_room_battle(code)


async def start_room_battle(code: str):
    room = ROOMS[code]
    room["status"] = "battle"
    room["turn_index"] = 0
    room["reload"] = {p: 0 for p in room["players"]}
    text = "⚔️ <b>Бой начался!</b>\n\n"
    for uid in room["players"]:
        tank_name = USERS.get(uid, {}).get("selected_tank", "FV215B 183")
        stats = TANKS_DB.get(tank_name, {"hp": 1800, "damage": 950, "pen": 300, "armor": 152, "reload": 18.5}).copy()
        room["hp"][uid] = stats["hp"]
        room["tank"][uid] = tank_name
        room["stats"][uid] = stats
        text += f"👤 <b>{get_display_name(uid)}</b> — {tank_name} (HP: {stats['hp']})\n"
    text += "\nХод первого игрока!"
    for uid in room["players"]:
        try:
            kb = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="💥 Выстрел (ББ)", callback_data=f"pvp_shoot_ap_{code}")],
                [InlineKeyboardButton(text="💥 Выстрел (ОФ)", callback_data=f"pvp_shoot_he_{code}")],
            ])
            await bot.send_message(int(uid), text, parse_mode="HTML", reply_markup=kb)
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
    if time.time() < room["reload"].get(uid, 0):
        await callback.answer("Перезарядка!", show_alert=True)
        return
    enemies = [p for p in room["players"] if p != uid]
    kb = InlineKeyboardMarkup(inline_keyboard=[])
    for enemy in enemies:
        kb.inline_keyboard.append([
            InlineKeyboardButton(text=f"Цель: {get_display_name(enemy)}", callback_data=f"pvp_target_{code}_{enemy}_{ammo}")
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

    damage, msg = calculate_shot(room["stats"][uid], room["stats"][target_id], ammo)
    room["hp"][target_id] -= damage
    text = f"💥 <b>{get_display_name(uid)}</b> выстрелил в <b>{get_display_name(target_id)}</b> ({'ББ' if ammo == 'ap' else 'ОФ'})!\n{msg}\n"
    text += f"❤️ У {get_display_name(target_id)} осталось {max(0, room['hp'][target_id])} HP."

    if room["hp"][target_id] <= 0:
        text += f"\n\n💀 <b>{get_display_name(target_id)}</b> уничтожен!"
        room["players"].remove(target_id)
        if room["turn_index"] >= len(room["players"]):
            room["turn_index"] = 0

        USERS[target_id]["losses"] += 1
        USERS[target_id]["battles"] += 1
        if len(room["players"]) == 1:
            winner = room["players"][0]
            xp_reward = random.randint(50, 100)
            add_xp(winner, xp_reward)
            USERS[winner]["wins"] += 1
            USERS[winner]["battles"] += 1
            USERS[winner]["event_tokens"] += 3
            unlock_achievement(winner, "first_win")
            text += f"\n\n🏆 <b>Победитель: {get_display_name(winner)}!</b>\n💰 +{xp_reward} XP\n🎫 +3 {EVENT_CURRENCY}"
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
    room["reload"][uid] = time.time() + room["stats"][uid]["reload"]
    save_users()

    for p in room["players"]:
        try:
            msg_text = text + f"\n\nСледующий ход: <b>{get_display_name(next_uid)}</b>"
            kb = None
            if p == next_uid:
                kb = InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="💥 Выстрел (ББ)", callback_data=f"pvp_shoot_ap_{code}")],
                    [InlineKeyboardButton(text="💥 Выстрел (ОФ)", callback_data=f"pvp_shoot_he_{code}")],
                ])
            await bot.send_message(int(p), msg_text, parse_mode="HTML", reply_markup=kb)
        except Exception:
            pass
    await callback.answer()

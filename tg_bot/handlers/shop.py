import asyncio
import random

from aiogram import F, Router
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from config import (
    CONSUMABLE_PACKS,
    CONTAINERS_DB,
    FILE_IDS,
    GOLD_EXCHANGE_OFFERS,
    TANKS_DB,
    USERS,
    bot,
    default_user_data,
    logger,
    save_users,
)
from utils import add_credits, add_gold, tr, unlock_achievement

shop_router = Router()


async def safe_edit(callback: CallbackQuery, text: str, reply_markup=None):
    """Безопасное редактирование сообщения: не падает на 'message is not modified'."""
    try:
        await callback.message.edit_text(text, parse_mode="HTML", reply_markup=reply_markup)
    except Exception as e:
        logger.debug("safe_edit failed: %s", e)


@shop_router.callback_query(F.data == "shop_menu")
async def cb_shop_menu(callback: CallbackQuery):
    await callback.answer()
    uid = str(callback.from_user.id)
    data = USERS.get(uid, default_user_data())
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Техника (за Золото)", callback_data="shop_tanks_menu")],
        [InlineKeyboardButton(text="Контейнеры (за Золото)", callback_data="shop_containers_menu")],
        [InlineKeyboardButton(text="Обмен золота на кредиты", callback_data="shop_exchange_menu")],
        [InlineKeyboardButton(text="Снаряжение и БК (за Кредиты)", callback_data="shop_consumables_menu")],
        [InlineKeyboardButton(text="Назад", callback_data="back_to_profile")],
    ])
    await safe_edit(
        callback,
        tr(uid, "shop_title", gold=data.get("gold", 0), credits=data.get("credits", 0)) + "\n\nВыбери раздел:",
        kb,
    )


@shop_router.callback_query(F.data == "shop_tanks_menu")
async def cb_shop_tanks_menu(callback: CallbackQuery):
    await callback.answer()
    uid = str(callback.from_user.id)
    data = USERS.get(uid, default_user_data())
    owned = data.get("tanks", [])
    available = {
        name: stats for name, stats in TANKS_DB.items()
        if name not in owned and not stats.get("exclusive", False)
    }
    lvl_tanks = [(name, stats) for name, stats in available.items() if stats["price"] < 4000]

    if not lvl_tanks:
        await callback.answer("Все обычные танки скуплены!", show_alert=True)
        return

    kb = InlineKeyboardMarkup(inline_keyboard=[])
    for name, stats in lvl_tanks[:8]:
        kb.inline_keyboard.append([
            InlineKeyboardButton(text=f"{name} ({stats['price']} 🟡)", callback_data=f"shop_view_{name}")
        ])
    kb.inline_keyboard.append([InlineKeyboardButton(text="Назад", callback_data="shop_menu")])
    await safe_edit(
        callback,
        f"<b>Техника в продаже</b>\n\nЗолото: <b>{data.get('gold', 0)} 🟡</b>\nВыбери танк:",
        kb,
    )


@shop_router.callback_query(F.data == "shop_exchange_menu")
async def cb_shop_exchange_menu(callback: CallbackQuery):
    await callback.answer()
    uid = str(callback.from_user.id)
    data = USERS.get(uid, default_user_data())
    kb = InlineKeyboardMarkup(inline_keyboard=[])
    for offer_id, offer in GOLD_EXCHANGE_OFFERS.items():
        kb.inline_keyboard.append([
            InlineKeyboardButton(
                text=f"{offer['name']} — {offer['gold_cost']} 🟡",
                callback_data=f"buy_exchange_{offer_id}",
            )
        ])
    kb.inline_keyboard.append([InlineKeyboardButton(text="Назад", callback_data="shop_menu")])
    text = (
        f"<b>Обмен золота на кредиты</b>\n\n"
        f"Золото: <b>{data.get('gold', 0)} 🟡</b>\n"
        f"Кредиты: <b>{data.get('credits', 0)} ⚪</b>\n\n"
        f"<i>Кредиты нужны для покупки ремкомплектов, адреналина и голдовых снарядов в бою.</i>"
    )
    await safe_edit(callback, text, kb)


@shop_router.callback_query(F.data.startswith("buy_exchange_"))
async def cb_buy_exchange(callback: CallbackQuery):
    uid = str(callback.from_user.id)
    offer_id = callback.data.replace("buy_exchange_", "")
    offer = GOLD_EXCHANGE_OFFERS.get(offer_id)
    if not offer:
        await callback.answer("Предложение не найдено", show_alert=True)
        return
    data = USERS.get(uid, default_user_data())
    if data.get("gold", 0) < offer["gold_cost"]:
        await callback.answer(f"Нужно {offer['gold_cost']} 🟡 золота!", show_alert=True)
        return
    add_gold(uid, -offer["gold_cost"])
    add_credits(uid, offer["credits"])
    await callback.answer(f"Обменяно! +{offer['credits']} ⚪ кредитов", show_alert=True)
    await cb_shop_exchange_menu(callback)


@shop_router.callback_query(F.data == "shop_consumables_menu")
async def cb_shop_consumables_menu(callback: CallbackQuery):
    await callback.answer()
    uid = str(callback.from_user.id)
    data = USERS.get(uid, default_user_data())
    cons = data.setdefault("consumables", {"repair": 2, "adrenaline": 2, "gold_shells": 5})
    kb = InlineKeyboardMarkup(inline_keyboard=[])
    for pack_id, pack in CONSUMABLE_PACKS.items():
        kb.inline_keyboard.append([
            InlineKeyboardButton(
                text=f"{pack['name']} — {pack['price_credits']} ⚪",
                callback_data=f"buy_cons_{pack_id}",
            )
        ])
    kb.inline_keyboard.append([InlineKeyboardButton(text="Назад", callback_data="shop_menu")])
    text = (
        f"<b>Боевое снаряжение и БК</b>\n\n"
        f"Твои кредиты: <b>{data.get('credits', 0)} ⚪</b>\n\n"
        f"<b>На складе сейчас:</b>\n"
        f"• Ремкомплекты: <b>{cons.get('repair', 0)} шт.</b>\n"
        f"• Адреналин: <b>{cons.get('adrenaline', 0)} шт.</b>\n"
        f"• Подкалиберные БП: <b>{cons.get('gold_shells', 0)} шт.</b>"
    )
    await safe_edit(callback, text, kb)


@shop_router.callback_query(F.data.startswith("buy_cons_"))
async def cb_buy_consumable(callback: CallbackQuery):
    uid = str(callback.from_user.id)
    pack_id = callback.data.replace("buy_cons_", "")
    pack = CONSUMABLE_PACKS.get(pack_id)
    if not pack:
        await callback.answer("Товар не найден", show_alert=True)
        return
    data = USERS.get(uid, default_user_data())
    if data.get("credits", 0) < pack["price_credits"]:
        await callback.answer(f"Нужно {pack['price_credits']} ⚪ кредитов!", show_alert=True)
        return
    add_credits(uid, -pack["price_credits"])
    cons = data.setdefault("consumables", {"repair": 0, "adrenaline": 0, "gold_shells": 0})
    if pack["key"] == "bundle":
        cons["repair"] = cons.get("repair", 0) + 3
        cons["adrenaline"] = cons.get("adrenaline", 0) + 3
        cons["gold_shells"] = cons.get("gold_shells", 0) + 6
    else:
        cons[pack["key"]] = cons.get(pack["key"], 0) + pack["amount"]
    save_users()
    await callback.answer(f"Куплено: {pack['name']}", show_alert=True)
    await cb_shop_consumables_menu(callback)


@shop_router.callback_query(F.data == "shop_containers_menu")
async def cb_shop_containers_menu(callback: CallbackQuery):
    await callback.answer()
    uid = str(callback.from_user.id)
    data = USERS.get(uid, default_user_data())
    kb = InlineKeyboardMarkup(inline_keyboard=[])
    for c_id, c_data in CONTAINERS_DB.items():
        if c_data.get("shop", True) is False:
            continue
        kb.inline_keyboard.append([
            InlineKeyboardButton(
                text=f"{c_data['name']} ({c_data['price']} 🟡)",
                callback_data=f"shop_container_view_{c_id}",
            )
        ])
    kb.inline_keyboard.append([InlineKeyboardButton(text="Назад", callback_data="shop_menu")])
    await safe_edit(
        callback,
        f"<b>Контейнеры</b>\n\nТвоё золото: <b>{data.get('gold', 0)} 🟡</b>\nВыбери контейнер:",
        kb,
    )


@shop_router.callback_query(F.data.startswith("shop_container_view_"))
async def cb_shop_container_view(callback: CallbackQuery):
    await callback.answer()
    c_id = callback.data.replace("shop_container_view_", "")
    c_data = CONTAINERS_DB.get(c_id)
    if not c_data:
        await callback.answer("Контейнер не найден", show_alert=True)
        return
    text = f"<b>{c_data['name']}</b>\n\nЦена: <b>{c_data['price']} 🟡</b>\n\n<b>Возможные танки:</b>\n"
    text += "\n".join([f"• {t}" for t in c_data["tanks"]])
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Купить и открыть", callback_data=f"buy_container_{c_id}")],
        [InlineKeyboardButton(text="Назад", callback_data="shop_containers_menu")],
    ])
    await safe_edit(callback, text, kb)


@shop_router.callback_query(F.data.startswith("buy_container_"))
async def cb_buy_container(callback: CallbackQuery):
    await callback.answer()
    uid = str(callback.from_user.id)
    c_id = callback.data.replace("buy_container_", "")
    c_data = CONTAINERS_DB.get(c_id)
    if not c_data:
        await callback.answer("Контейнер не найден", show_alert=True)
        return
    data = USERS.get(uid, default_user_data())
    if data.get("gold", 0) < c_data["price"]:
        await callback.answer("Недостаточно золота!", show_alert=True)
        return
    add_gold(uid, -c_data["price"])
    # убираем кнопку "Купить и открыть", чтобы нельзя было нажать дважды
    try:
        await callback.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass
    await open_container(callback.message, uid, c_id, source="shop")


@shop_router.callback_query(F.data == "storage_menu")
async def cb_storage_menu(callback: CallbackQuery):
    await callback.answer()
    uid = str(callback.from_user.id)
    data = USERS.get(uid, default_user_data())
    storage = data.get("storage", {})
    items = [(c_id, count) for c_id, count in storage.items() if count > 0 and c_id in CONTAINERS_DB]

    kb = InlineKeyboardMarkup(inline_keyboard=[])
    if not items:
        text = "<b>Хранилище</b>\n\nЗдесь пока пусто."
    else:
        text = "<b>Хранилище</b>\n\nВыбери контейнер для открытия:\n"
        for c_id, count in items:
            c_name = CONTAINERS_DB[c_id]["name"]
            kb.inline_keyboard.append([
                InlineKeyboardButton(
                    text=f"Открыть: {c_name} ({count} шт.)",
                    callback_data=f"storage_open_{c_id}",
                )
            ])

    kb.inline_keyboard.append([InlineKeyboardButton(text="В профиль", callback_data="back_to_profile")])
    await safe_edit(callback, text, kb)


@shop_router.callback_query(F.data.startswith("storage_open_"))
async def cb_storage_open(callback: CallbackQuery):
    await callback.answer()
    uid = str(callback.from_user.id)
    c_id = callback.data.replace("storage_open_", "")
    data = USERS.get(uid, default_user_data())
    storage = data.get("storage", {})
    if storage.get(c_id, 0) <= 0 or c_id not in CONTAINERS_DB:
        await callback.answer("Таких контейнеров в хранилище больше нет!", show_alert=True)
        await cb_storage_menu(callback)
        return

    storage[c_id] -= 1
    if storage[c_id] <= 0:
        del storage[c_id]
    save_users()
    await open_container(callback.message, uid, c_id, source="storage")


async def open_container(message: Message, uid: str, c_id: str, source: str = "shop"):
    data = USERS.get(uid, default_user_data())
    c_data = CONTAINERS_DB.get(c_id)
    if not c_data:
        logger.error(f"open_container: контейнер {c_id} не найден")
        return

    if data.get("last_anim_msg"):
        try:
            await bot.delete_message(chat_id=message.chat.id, message_id=data["last_anim_msg"])
        except Exception:
            pass

    gif_id = FILE_IDS.get("container_open.gif")
    if gif_id:
        try:
            anim_msg = await bot.send_animation(
                chat_id=message.chat.id,
                animation=gif_id,
                caption=f"Открываем {c_data['name']}...",
            )
            data["last_anim_msg"] = anim_msg.message_id
            save_users()
        except Exception as e:
            logger.error(f"Ошибка отправки гифки: {e}")

    await asyncio.sleep(2.5)
    tank_name = random.choice(c_data["tanks"])
    stats = TANKS_DB.get(tank_name, {})

    if tank_name in data.get("tanks", []):
        compensation = 200
        bonus_credits = 1000
        add_gold(uid, compensation)
        add_credits(uid, bonus_credits)
        result_text = (
            f"Из <b>{c_data['name']}</b> выпал <b>{tank_name}</b>, но он у тебя уже есть в ангаре.\n"
            f"Компенсация: <b>+{compensation} 🟡 Золота</b> и <b>+{bonus_credits} ⚪ Кредитов</b>."
        )
    else:
        data.setdefault("tanks", []).append(tank_name)
        save_users()
        stats_line = (
            tr(uid, "tank_stats", **{k: v for k, v in stats.items() if k in ("hp", "damage", "pen", "armor", "reload")})
            if stats else ""
        )
        result_text = (
            f"<b>Поздравляю!</b>\nИз <b>{c_data['name']}</b> выпал новый танк: <b>{tank_name}</b>!\n\n"
            + stats_line
        )

    kb = InlineKeyboardMarkup(inline_keyboard=[])
    if source == "storage":
        rem = data.get("storage", {}).get(c_id, 0)
        if rem > 0:
            kb.inline_keyboard.append([
                InlineKeyboardButton(text=f"Открыть ещё ({rem} шт.)", callback_data=f"storage_open_{c_id}")
            ])
        kb.inline_keyboard.append([InlineKeyboardButton(text="В хранилище", callback_data="storage_menu")])
    else:
        kb.inline_keyboard.append([InlineKeyboardButton(text="Открыть ещё", callback_data="shop_containers_menu")])
    kb.inline_keyboard.append([InlineKeyboardButton(text="В профиль", callback_data="back_to_profile")])

    # убираем исходное сообщение с кнопкой "Купить и открыть", чтобы не оставалось активных кнопок
    try:
        await bot.delete_message(chat_id=message.chat.id, message_id=message.message_id)
    except Exception:
        pass

    await bot.send_message(chat_id=message.chat.id, text=result_text, parse_mode="HTML", reply_markup=kb)


@shop_router.callback_query(F.data.startswith("shop_view_"))
async def cb_shop_view(callback: CallbackQuery):
    await callback.answer()
    uid = str(callback.from_user.id)
    tank_name = callback.data.replace("shop_view_", "")
    stats = TANKS_DB.get(tank_name)
    if not stats:
        await callback.answer("Танк не найден", show_alert=True)
        return
    data = USERS.get(uid, default_user_data())
    is_owned = tank_name in data.get("tanks", [])
    text = f"<b>{tank_name}</b>\n\n" + tr(
        uid, "tank_stats", **{k: v for k, v in stats.items() if k in ("hp", "damage", "pen", "armor", "reload")}
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[])
    if is_owned:
        if data.get("selected_tank") == tank_name:
            kb.inline_keyboard.append([InlineKeyboardButton(text="Выбран", callback_data="noop")])
        else:
            kb.inline_keyboard.append([
                InlineKeyboardButton(text=tr(uid, "shop_select"), callback_data=f"shop_select_{tank_name}")
            ])
    else:
        kb.inline_keyboard.append([
            InlineKeyboardButton(text=tr(uid, "shop_buy", price=stats["price"]), callback_data=f"shop_buy_{tank_name}")
        ])
    kb.inline_keyboard.append([InlineKeyboardButton(text="Назад", callback_data="shop_tanks_menu")])
    await safe_edit(callback, text, kb)


@shop_router.callback_query(F.data.startswith("shop_buy_"))
async def cb_shop_buy(callback: CallbackQuery):
    uid = str(callback.from_user.id)
    tank_name = callback.data.replace("shop_buy_", "")
    stats = TANKS_DB.get(tank_name)
    if not stats:
        await callback.answer("Танк не найден", show_alert=True)
        return
    data = USERS.get(uid, default_user_data())
    if stats.get("exclusive", False):
        await callback.answer("Этот танк нельзя купить!", show_alert=True)
        return
    if data.get("gold", 0) < stats["price"]:
        await callback.answer(tr(uid, "shop_not_enough", price=stats["price"]), show_alert=True)
        return
    add_gold(uid, -stats["price"])
    data.setdefault("tanks", []).append(tank_name)
    data["selected_tank"] = tank_name
    save_users()
    unlock_achievement(uid, "tank_buyer")
    await callback.answer(tr(uid, "shop_bought", tank=tank_name), show_alert=True)
    await cb_shop_view(callback)


@shop_router.callback_query(F.data.startswith("shop_select_"))
async def cb_shop_select(callback: CallbackQuery):
    uid = str(callback.from_user.id)
    tank_name = callback.data.replace("shop_select_", "")
    data = USERS.get(uid, default_user_data())
    if tank_name in data.get("tanks", []):
        data["selected_tank"] = tank_name
        save_users()
        await callback.answer(tr(uid, "shop_selected", tank=tank_name), show_alert=True)
    else:
        await callback.answer()
    await cb_shop_view(callback)


@shop_router.callback_query(F.data == "noop")
async def cb_noop(callback: CallbackQuery):
    await callback.answer()

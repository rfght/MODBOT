import asyncio
import random
from aiogram import F, Router
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from config import CONTAINERS_DB, FILE_IDS, TANKS_DB, USERS, bot, default_user_data, logger, save_users
from utils import add_xp, tr, unlock_achievement

shop_router = Router()


@shop_router.callback_query(F.data == "shop_menu")
async def cb_shop_menu(callback: CallbackQuery):
    uid = str(callback.from_user.id)
    data = USERS.get(uid, default_user_data())
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🛒 Танки", callback_data="shop_tanks_menu")],
        [InlineKeyboardButton(text="📦 Контейнеры", callback_data="shop_containers_menu")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_profile")],
    ])
    await callback.message.edit_text(
        tr(uid, "shop_title", xp=data["xp"]) + "\n\nВыбери раздел:",
        parse_mode="HTML",
        reply_markup=kb,
    )
    await callback.answer()


@shop_router.callback_query(F.data == "shop_tanks_menu")
async def cb_shop_tanks_menu(callback: CallbackQuery):
    uid = str(callback.from_user.id)
    data = USERS.get(uid, default_user_data())
    owned = data.get("tanks", [])
    available = {name: stats for name, stats in TANKS_DB.items() if name not in owned and not stats.get("exclusive", False)}
    lvl_tanks = [(name, stats) for name, stats in available.items() if stats["price"] < 4000]

    if not lvl_tanks:
        await callback.answer("Все обычные танки скуплены!", show_alert=True)
        return

    kb = InlineKeyboardMarkup(inline_keyboard=[])
    for name, stats in lvl_tanks[:6]:
        kb.inline_keyboard.append([
            InlineKeyboardButton(text=f"{name} ({stats['price']} XP)", callback_data=f"shop_view_{name}")
        ])
    kb.inline_keyboard.append([InlineKeyboardButton(text="🔙 Назад", callback_data="shop_menu")])
    await callback.message.edit_text("🛒 <b>Магазин танков (V-VII ур.)</b>\n\nВыбери танк:", parse_mode="HTML", reply_markup=kb)
    await callback.answer()


@shop_router.callback_query(F.data == "shop_containers_menu")
async def cb_shop_containers_menu(callback: CallbackQuery):
    uid = str(callback.from_user.id)
    data = USERS.get(uid, default_user_data())
    kb = InlineKeyboardMarkup(inline_keyboard=[])
    for c_id, c_data in CONTAINERS_DB.items():
        kb.inline_keyboard.append([
            InlineKeyboardButton(text=f"{c_data['name']} ({c_data['price']} XP)", callback_data=f"shop_container_view_{c_id}")
        ])
    kb.inline_keyboard.append([InlineKeyboardButton(text="🔙 Назад", callback_data="shop_menu")])
    await callback.message.edit_text(
        f"📦 <b>Контейнеры</b>\n\nТвой баланс: <b>{data['xp']} XP</b>\nВыбери контейнер:",
        parse_mode="HTML",
        reply_markup=kb,
    )
    await callback.answer()


@shop_router.callback_query(F.data.startswith("shop_container_view_"))
async def cb_shop_container_view(callback: CallbackQuery):
    c_id = callback.data.replace("shop_container_view_", "")
    c_data = CONTAINERS_DB.get(c_id)
    if not c_data:
        return
    text = f"<b>{c_data['name']}</b>\n\nЦена: <b>{c_data['price']} XP</b>\n\n<b>Возможные танки:</b>\n"
    text += "\n".join([f"• {t}" for t in c_data["tanks"]])
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Купить и открыть", callback_data=f"buy_container_{c_id}")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="shop_containers_menu")],
    ])
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=kb)
    await callback.answer()


@shop_router.callback_query(F.data.startswith("buy_container_"))
async def cb_buy_container(callback: CallbackQuery):
    uid = str(callback.from_user.id)
    c_id = callback.data.replace("buy_container_", "")
    c_data = CONTAINERS_DB.get(c_id)
    data = USERS.get(uid, default_user_data())
    if data["xp"] < c_data["price"]:
        await callback.answer("Недостаточно XP!", show_alert=True)
        return
    data["xp"] -= c_data["price"]
    save_users()
    await open_container(callback.message, uid, c_id)


async def open_container(message: Message, uid: str, c_id: str):
    data = USERS.get(uid, default_user_data())
    c_data = CONTAINERS_DB.get(c_id)

    if data.get("last_anim_msg"):
        try:
            await bot.delete_message(chat_id=message.chat.id, message_id=data["last_anim_msg"])
        except Exception:
            pass

    gif_id = FILE_IDS.get("container_open.gif")
    if gif_id:
        try:
            anim_msg = await bot.send_animation(chat_id=message.chat.id, animation=gif_id, caption="Открываем контейнер...")
            data["last_anim_msg"] = anim_msg.message_id
            save_users()
        except Exception as e:
            logger.error(f"Ошибка отправки гифки: {e}")

    await asyncio.sleep(2.5)
    tank_name = random.choice(c_data["tanks"])
    stats = TANKS_DB.get(tank_name, {})

    if tank_name in data.get("tanks", []):
        compensation = 500
        add_xp(uid, compensation)
        result_text = (
            f"🎁 Из контейнера выпал <b>{tank_name}</b>, но он у тебя уже есть!\n"
            f"💰 Ты получаешь компенсацию: <b>+{compensation} XP</b>."
        )
    else:
        data.setdefault("tanks", []).append(tank_name)
        save_users()
        result_text = (
            f"🎉 <b>Поздравляю!</b>\nИз контейнера выпал новый танк: <b>{tank_name}</b>!\n\n"
            + tr(uid, "tank_stats", **stats)
        )

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📦 Открыть еще", callback_data="shop_containers_menu")],
        [InlineKeyboardButton(text="🔙 В профиль", callback_data="back_to_profile")],
    ])
    await bot.send_message(chat_id=message.chat.id, text=result_text, parse_mode="HTML", reply_markup=kb)


@shop_router.callback_query(F.data.startswith("shop_view_"))
async def cb_shop_view(callback: CallbackQuery):
    uid = str(callback.from_user.id)
    tank_name = callback.data.replace("shop_view_", "")
    stats = TANKS_DB.get(tank_name)
    if not stats:
        await callback.answer("Танк не найден")
        return
    data = USERS.get(uid, default_user_data())
    is_owned = tank_name in data.get("tanks", [])
    text = f"<b>{tank_name}</b>\n\n" + tr(uid, "tank_stats", **stats)
    kb = InlineKeyboardMarkup(inline_keyboard=[])
    if is_owned:
        if data.get("selected_tank") == tank_name:
            kb.inline_keyboard.append([InlineKeyboardButton(text="✅ Выбран", callback_data="noop")])
        else:
            kb.inline_keyboard.append([
                InlineKeyboardButton(text=tr(uid, "shop_select"), callback_data=f"shop_select_{tank_name}")
            ])
    else:
        kb.inline_keyboard.append([
            InlineKeyboardButton(text=tr(uid, "shop_buy", price=stats["price"]), callback_data=f"shop_buy_{tank_name}")
        ])
    kb.inline_keyboard.append([InlineKeyboardButton(text="🔙 Назад", callback_data="shop_tanks_menu")])
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=kb)
    await callback.answer()


@shop_router.callback_query(F.data.startswith("shop_buy_"))
async def cb_shop_buy(callback: CallbackQuery):
    uid = str(callback.from_user.id)
    tank_name = callback.data.replace("shop_buy_", "")
    stats = TANKS_DB.get(tank_name)
    data = USERS.get(uid, default_user_data())
    if stats.get("exclusive", False):
        await callback.answer("Этот танк нельзя купить!", show_alert=True)
        return
    if data["xp"] < stats["price"]:
        await callback.answer(tr(uid, "shop_not_enough", price=stats["price"]), show_alert=True)
        return
    data["xp"] -= stats["price"]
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
    await cb_shop_view(callback)

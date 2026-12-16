from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup

from config import RANKS, USERS, default_user_data
from texts import ACHIEVEMENTS
from utils import get_rank_info, tr


def get_main_keyboard(user_id: str) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=tr(user_id, "btn_mods")), KeyboardButton(text=tr(user_id, "btn_fun"))],
            [KeyboardButton(text=tr(user_id, "btn_profile")), KeyboardButton(text=tr(user_id, "btn_help"))],
            [KeyboardButton(text=tr(user_id, "btn_feedback")), KeyboardButton(text=tr(user_id, "btn_misc"))],
        ],
        resize_keyboard=True,
    )


def get_feedback_keyboard(user_id: str) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=tr(user_id, "btn_suggest"))],
            [KeyboardButton(text=tr(user_id, "btn_bug")), KeyboardButton(text=tr(user_id, "btn_question"))],
            [KeyboardButton(text=tr(user_id, "btn_back"))],
        ],
        resize_keyboard=True,
    )


def get_mods_keyboard(user_id: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Старый шрифт (v1.0)", callback_data="mod_old_font")],
        [InlineKeyboardButton(text="Старые медали (v1.0)", callback_data="mod_old_medals")],
        [InlineKeyboardButton(text="Старый UI ангара (v3.0)", callback_data="mod_old_ui")],
        [InlineKeyboardButton(text="Старые Бустеры (v1.0)", callback_data="mod_old_boosters")],
    ])


def get_font_info_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="Подробнее", callback_data="mod_old_font_info")]]
    )


def get_medals_info_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="Подробнее", callback_data="mod_old_medals_info")]]
    )


def get_mod_info_keyboard(user_id: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text=tr(user_id, "btn_info"), callback_data="mod_old_ui_info")]]
    )


def get_boosters_info_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="📖 Инструкция", callback_data="mod_old_boosters_info")]]
    )


def get_help_keyboard(user_id: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=tr(user_id, "help_install_btn"), callback_data="help_install")],
        [InlineKeyboardButton(text=tr(user_id, "help_install_boosters_btn"), callback_data="help_install_boosters")],
        [InlineKeyboardButton(text=tr(user_id, "help_remove_btn"), callback_data="help_remove")],
        [InlineKeyboardButton(text=tr(user_id, "help_why_btn"), callback_data="help_why")],
        [InlineKeyboardButton(text=tr(user_id, "help_time_btn"), callback_data="help_time")],
        [InlineKeyboardButton(text=tr(user_id, "help_why_old_btn"), callback_data="help_why_old")],
    ])


def get_misc_keyboard(user_id: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=tr(user_id, "btn_dev"), callback_data="misc_dev")],
        [InlineKeyboardButton(text=tr(user_id, "btn_donate"), callback_data="misc_donate")],
        [InlineKeyboardButton(text=tr(user_id, "btn_lang"), callback_data="misc_lang")],
        [InlineKeyboardButton(text=tr(user_id, "misc_team_btn"), callback_data="misc_team")],
        [InlineKeyboardButton(text=tr(user_id, "misc_join_btn"), callback_data="misc_join")],
        [
            InlineKeyboardButton(
                text=tr(user_id, "misc_share_btn"),
                url="https://t.me/share/url?url=https://t.me/ModRak1_bot&text=Глянь бота с модами для танкистов",
            )
        ],
    ])


def get_lang_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🇷🇺 Русский", callback_data="set_lang_ru")],
        [InlineKeyboardButton(text="🇧🇾 Беларуская", callback_data="set_lang_be")],
        [InlineKeyboardButton(text="🇬🇧 English", callback_data="set_lang_en")],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="back_to_misc")],
    ])


async def generate_profile_text(uid: str) -> str:
    data = USERS.get(uid, default_user_data())
    rank_name, _, _, _ = get_rank_info(data["rank_id"])
    gold = data.get("gold", 0)
    credits = data.get("credits", 0)
    next_id = data["rank_id"] + 1
    if next_id in RANKS:
        _, next_gold, next_ideas, next_type = RANKS[next_id]
        if next_type == "user":
            progress_text = tr(
                uid,
                "profile_next",
                xp_left=max(0, next_gold - gold),
                ideas_left=max(0, next_ideas - data["ideas"]),
            )
        else:
            progress_text = tr(uid, "profile_next_manual")
    else:
        progress_text = "Максимальное звание"

    ach_text = (
        tr(uid, "profile_achievements", list="\n".join([f"• {ACHIEVEMENTS.get(a, a)}" for a in data["achievements"]]))
        if data["achievements"]
        else tr(uid, "profile_no_achievements")
    )

    storage = data.get("storage", {})
    total_containers = sum(v for v in storage.values() if v > 0)

    return (
        f"{tr(uid, 'profile_title')}\n{tr(uid, 'profile_nick', nick=data.get('nickname') or 'Не задан')}\n{tr(uid, 'profile_id', uid=uid)}\n\n"
        f"{tr(uid, 'profile_rank', rank=rank_name)}\n{tr(uid, 'profile_xp', gold=gold, credits=credits)}\n"
        f"📦 Контейнеров в хранилище: <b>{total_containers}</b>\n"
        f"{tr(uid, 'profile_stats', battles=data.get('battles', 0), wins=data.get('wins', 0), losses=data.get('losses', 0), downloads=data['downloads'], ideas=data['ideas'], questions=data['questions'], bans=data['bans'])}\n"
        f"{tr(uid, 'profile_tank', tank=data.get('selected_tank', 'FV215B 183'))}\n{progress_text}\n\n{ach_text}"
    )


def get_profile_kb(uid: str) -> InlineKeyboardMarkup:
    data = USERS.get(uid, default_user_data())
    storage = data.get("storage", {})
    total_containers = sum(v for v in storage.values() if v > 0)
    storage_label = f"📦 Хранилище ({total_containers})" if total_containers else "📦 Хранилище"
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⚔️ Бои", callback_data="battle_menu")],
        [InlineKeyboardButton(text=tr(uid, "shop_btn"), callback_data="shop_menu"), InlineKeyboardButton(text=storage_label, callback_data="storage_menu")],
        [InlineKeyboardButton(text="🎉 Ивент", callback_data="event_menu")],
        [InlineKeyboardButton(text=tr(uid, "btn_friends"), callback_data="friends_menu"), InlineKeyboardButton(text=tr(uid, "btn_invite"), callback_data="invite_friend")],
        [InlineKeyboardButton(text="📜 Команды", callback_data="admin_commands_info")],
    ])

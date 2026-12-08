import json
import os
from datetime import datetime
from texts import LOCALES, ACHIEVEMENTS
from config import USERS_PATH, BANNED_PATH, FILE_IDS_PATH, FALLBACKS_PATH

USERS = {}
BANNED = {}
FILE_IDS = {}
FALLBACKS = {}

def default_user_data():
    return {
        "lang": None, "nickname": None, "xp": 0, "rank_id": 1, "downloads": 0, "ideas": 0, "questions": 0, "bans": 0,
        "achievements": [], "registered": datetime.now().strftime("%Y-%m-%d"), "appeal_pending": False,
        "tanks": ["FV215B 183"], "selected_tank": "FV215B 183", "battles": 0, "wins": 0, "losses": 0,
        "friends": [], "friend_requests": [], "last_anim_msg": None, "containers": 0,
        "event_tokens": 0, "event_claimed": []
    }

def save_users():
    with open(USERS_PATH, "w") as f: json.dump(USERS, f, ensure_ascii=False)

def save_banned():
    with open(BANNED_PATH, "w") as f: json.dump(BANNED, f)

def save_file_ids():
    with open(FILE_IDS_PATH, "w") as f: json.dump(FILE_IDS, f)

def load_data():
    global FILE_IDS, USERS, BANNED, FALLBACKS
    FILE_IDS = {
        "old_font.rar": "BQACAgIAAyEFAASo0DuCAAPRaudEoy_WaUJytv6Ax-5vHj49Zk8AAqqZAAJuI4FJZH-8dxswqq09BA",
        "old_medals.zip": "BQACAgIAAyEFAASo0DuCAAPQaudEo89jj1q6kdFa5l4mjYzZCmoAAqmZAAJuI4FJly1Z9B-lN4E9BA",
        "old_ui.rar": "BQACAgIAAyEFAASo0DuCAAPSaudEozVgaEGz-USX1kCO8mw9czsAAp-qAAJqFCBLsufG1Xs4z3E9BA",
        "container_open.gif": "CgACAgIAAxkBAAEkuYhq_rVAcm5eopqKZ30jCMZM1yKjfQACDZoAAuC5MEvOX4UijG052z0E"
    }
    try:
        with open(FILE_IDS_PATH) as f: FILE_IDS.update(json.load(f))
    except: pass
    try:
        with open(USERS_PATH) as f:
            raw = json.load(f)
            for uid, val in raw.items():
                if isinstance(val, str):
                    new_data = default_user_data(); new_data["lang"] = val; USERS[uid] = new_data
                else:
                    base = default_user_data(); base.update(val)
                    if "lang" not in val or val["lang"] not in ["ru", "be", "en"]: base["lang"] = None
                    USERS[uid] = base
    except: pass
    try:
        with open(BANNED_PATH) as f: BANNED.update(json.load(f))
    except: pass
    try:
        with open(FALLBACKS_PATH, encoding="utf-8") as f: FALLBACKS.update(json.load(f))
    except: pass

def tr(user_id: str, key: str, **kwargs) -> str:
    data = USERS.get(user_id)
    lang = data["lang"] if data and data.get("lang") else "ru"
    text = LOCALES.get(lang, LOCALES["ru"]).get(key, f"[{key}]")
    return text.format(**kwargs) if kwargs else text

def add_xp(user_id: str, amount: int):
    if user_id not in USERS: USERS[user_id] = default_user_data()
    USERS[user_id]["xp"] += amount
    save_users()

def unlock_achievement(user_id: str, ach_key: str):
    data = USERS.get(user_id)
    if data and ach_key not in data["achievements"]:
        data["achievements"].append(ach_key)
        save_users()
        return ACHIEVEMENTS.get(ach_key)
    return None

def get_display_name(uid: str):
    user = USERS.get(str(uid), {})
    nick = user.get("nickname")
    if nick: return nick
    return f"Танкист_{str(uid)[-4:]}"

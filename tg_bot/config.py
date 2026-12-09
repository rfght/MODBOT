import json
import logging
import os
from datetime import datetime
from dotenv import load_dotenv
from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from texts import LOCALES

load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

BOT_TOKEN = os.getenv("BOT_TOKEN") or os.getenv("TELEGRAM_BOT_TOKEN")
if not BOT_TOKEN:
    raise RuntimeError("Missing required environment variable: BOT_TOKEN")

CHANNEL_ID_VALUE = os.getenv("CHANNEL_ID")
ADMIN_IDS_VALUE = os.getenv("ADMIN_IDS") or os.getenv("TELEGRAM_ADMIN_ID")
GROUP_ID_VALUE = os.getenv("GROUP_ID", "-1002832219010")
CHANNEL_LINK = os.getenv("CHANNEL_LINK", "https://t.me/MOD_rak")

CHANNEL_ID = None
if CHANNEL_ID_VALUE:
    try:
        CHANNEL_ID = int(CHANNEL_ID_VALUE)
    except ValueError:
        CHANNEL_ID = CHANNEL_ID_VALUE

ADMIN_IDS = []
if ADMIN_IDS_VALUE:
    try:
        ADMIN_IDS = [int(a.strip()) for a in ADMIN_IDS_VALUE.split(",") if a.strip()]
    except ValueError:
        raise RuntimeError("ADMIN_IDS must contain numeric Telegram IDs")

TARGET_CHAT_IDS = []
if GROUP_ID_VALUE:
    try:
        TARGET_CHAT_IDS.append(int(GROUP_ID_VALUE))
    except ValueError:
        TARGET_CHAT_IDS.append(GROUP_ID_VALUE)

bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(BASE_DIR)


def _resolve_read_path(filename: str) -> str:
    cwd_path = os.path.abspath(filename)
    if os.path.exists(cwd_path):
        return cwd_path
    local_path = os.path.join(BASE_DIR, filename)
    if os.path.exists(local_path):
        return local_path
    return os.path.join(ROOT_DIR, filename)


FILE_IDS_PATH = "file_ids.json"
USERS_PATH = "users.json"
BANNED_PATH = "banned.json"
FALLBACKS_PATH = _resolve_read_path("fallbacks.json")
TANKS_PATH = _resolve_read_path("tanks.json")

FILE_IDS: dict = {}
USERS: dict = {}
BANNED: dict = {}
FALLBACKS: dict = {}
TANKS_DB: dict = {}
ROOMS: dict = {}
EASTER_EGG_HITS: dict = {}

MOD_NAMES = {
    "old_font": {"ru": "Старый шрифт", "be": "Стары шрыфт", "en": "Old Font"},
    "old_medals": {"ru": "Старые медали", "be": "Старыя медалі", "en": "Old Medals"},
    "old_ui": {"ru": "Старый UI ангара", "be": "Стары UI ангара", "en": "Old Hangar UI"},
    "old_boosters": {"ru": "Старые Бустеры", "be": "Старыя Бустэры", "en": "Old Boosters"},
}

OLD_BOOSTERS_GUIDE_RU = (
    "<b>Установка ДАННОГО мода для ПК</b> <i>(для других модов это не распространяется)</i>:\n"
    "• Нужно открыть папку кэша игры\n"
    "  Обычно это <code>Документы/TanksBlitz</code>\n"
    "• Закинуть туда папку <code>image_cache</code> из архива с заменой"
)

RANKS = {
    1: ("Новичок", 0, 0, "user"), 2: ("Гость", 100, 0, "user"), 3: ("Освоившийся", 300, 0, "user"),
    4: ("Постоянный", 700, 0, "user"), 5: ("Ветеран", 1500, 0, "user"), 6: ("Активный", 3000, 0, "user"),
    7: ("Знаток", 6000, 0, "user"), 8: ("Эксперт", 12000, 0, "user"), 9: ("Гуру", 24000, 0, "user"),
    10: ("Легенда", 48000, 0, "user"), 11: ("Идейный", 0, 1, "modder"), 12: ("Юный мододел", 0, 3, "modder"),
    13: ("Мододел", 0, 5, "modder"), 14: ("Старший мододел", 0, 10, "modder"), 15: ("Мастер модов", 0, 20, "modder"),
    16: ("Тестер", 0, 0, "staff"), 17: ("Младший модератор", 0, 0, "staff"), 18: ("Модератор", 0, 0, "staff"),
    19: ("Администратор", 0, 0, "staff"), 20: ("Вице-владелец", 0, 0, "staff"), 21: ("Владелец", 0, 0, "staff"),
}

CONTAINERS_DB = {
    "trash": {
        "name": "🗑 Контейнер «Хлам»", "price": 200,
        "tanks": ["MS-1", "Pz. II", "M2 Light", "Cruiser II", "BT-2", "T-26"],
    },
    "ussr": {
        "name": "📦 Контейнер СССР", "price": 1200,
        "tanks": ["Т-62А", "Об. 907", "Об. 140", "Т-22 ср.", "Об. 430Б", "ИС-7", "ИС-4", "ИС-3", "КВ-4", "Т-54"],
    },
    "germany": {
        "name": "📦 Контейнер Германии", "price": 1200,
        "tanks": ["Leopard 1", "E 50 M", "Kpz 50 t", "Maus", "E 100", "E 75", "VK 45.02 B", "Tiger II", "Panther II", "JgPz E 100"],
    },
    "usa": {
        "name": "📦 Контейнер США", "price": 1200,
        "tanks": ["M48 Patton", "M60", "T110E5", "T57 Heavy", "T29", "T32", "T34", "Pershing", "T69", "T95E2"],
    },
    "uk": {
        "name": "📦 Контейнер Британии", "price": 1200,
        "tanks": ["FV4202", "FV4005", "FV215b (183)", "Conway", "Cromwell", "Centurion 7/1", "AT 15", "Charioteer", "Black Prince", "Tortoise"],
    },
    "france": {
        "name": "📦 Контейнер Франции", "price": 1200,
        "tanks": ["AMX 50 B", "AMX M4 54", "Foch B", "Batchat 25t", "AMX 13 90", "AMX 50 100", "Lorraine 40 t", "AMX 13 75", "BDR G1 B", "ARL 44"],
    },
    "asia": {
        "name": "📦 Контейнер Азии", "price": 1200,
        "tanks": ["Type 5 Heavy", "STB-1", "WZ-121", "121B", "Type 61", "WZ-120", "Chi-To", "Chi-Ri", "Type 58", "Type 97 Chi-Ha"],
    },
    "europe": {
        "name": "📦 Контейнер Европы", "price": 1200,
        "tanks": ["Progetto 65", "TVP T 50/51", "CS-63", "Carro 45t", "Lion", "Object 263", "T110E3", "T110E4", "FV217 Badger", "Object 705A"],
    },
    "premium": {
        "name": "💎 Премиум контейнер", "price": 3500,
        "tanks": ["Object 277", "Object 907", "M60", "121B", "Carro 45t", "T95E2", "IS-6", "T26E4 SuperPershing", "Type 59", "T-34-85 Рыжий"],
    },
    "top": {
        "name": "🏆 Топовый контейнер (10 лвл)", "price": 6500, "shop": False,
        "tanks": ["ИС-7", "Маус", "E 100", "T110E5", "T57 Heavy", "FV215B 183", "FV4005", "Object 268", "Leopard 1", "AMX 50 B"],
    },
    "secret": {
        "name": "🕶 Секретный контейнер", "price": 8000, "shop": False,
        "tanks": ["Type 5 Heavy", "FV4005", "Object 277", "Kpz 50 t"],
    },
    # Ивентовые контейнеры (не в магазине)
    "reserve": {
        "name": "📦 Контейнер «Резерв»", "shop": False,
        "tanks": ["MS-1", "Pz. II", "M2 Light", "Cruiser II", "BT-2", "Pz. III A", "M3 Stuart", "T-26"],
        "weights": {
            "MS-1": 20, "Pz. II": 20, "M2 Light": 20, "Cruiser II": 20,
            "BT-2": 5, "Pz. III A": 5, "M3 Stuart": 5, "T-26": 5,
        },
    },
    "trophy": {
        "name": "📦 Контейнер «Трофей»", "shop": False,
        "tanks": ["BT-2", "Pz. III A", "M3 Stuart", "T-26", "BT-7", "Pz. III", "M5 Stuart", "SU-76I"],
        "weights": {
            "BT-2": 20, "Pz. III A": 20, "M3 Stuart": 20, "T-26": 20,
            "BT-7": 5, "Pz. III": 5, "M5 Stuart": 5, "SU-76I": 5,
        },
    },
    "arsenal": {
        "name": "📦 Контейнер «Арсенал»", "shop": False,
        "tanks": ["MS-1", "Pz. II", "M2 Light", "Cruiser II", "BT-2", "Pz. III A", "M3 Stuart", "T-26",
                  "BT-7", "Pz. III", "M5 Stuart", "SU-76I"],
        "weights": {
            "MS-1": 10, "Pz. II": 10, "M2 Light": 10, "Cruiser II": 10,
            "BT-2": 15, "Pz. III A": 15, "M3 Stuart": 15, "T-26": 15,
            "BT-7": 3, "Pz. III": 3, "M5 Stuart": 3, "SU-76I": 3,
        },
    },
}

GOLD_EXCHANGE_OFFERS = {
    "pack_small": {"name": "🪙 Мешок серебра (+2 500 кредитов)", "gold_cost": 25, "credits": 2500},
    "pack_medium": {"name": "💰 Сундук серебра (+7 000 кредитов)", "gold_cost": 60, "credits": 7000},
    "pack_large": {"name": "🏦 Казна клана (+18 000 кредитов)", "gold_cost": 140, "credits": 18000},
}

CONSUMABLE_PACKS = {
    "repair": {"name": "🔧 Ремкомплект (x3)", "price_credits": 600, "key": "repair", "amount": 3, "desc": "Мгновенно чинит сбитую гусеницу или боеукладку в бою."},
    "adrenaline": {"name": "⚡ Адреналин (x3)", "price_credits": 750, "key": "adrenaline", "amount": 3, "desc": "Ускоряет следующую перезарядку и добавляет +15% к урону."},
    "gold_shells": {"name": "🔥 Подкалиберные БП (x5)", "price_credits": 900, "key": "gold_shells", "amount": 5, "desc": "Снаряды с пробитием +35% против брони в ромбе."},
    "full_kit": {"name": "🎒 Боевой набор «Танкист»", "price_credits": 1800, "key": "bundle", "amount": 1, "desc": "Сразу: 3 Ремкомплекта + 3 Адреналина + 6 БП снарядов."},
}

EASTER_EGGS = {
    "рак": "Сам такой 🦀", "crab": "Сам такой 🦀", "sudo": "Доступ запрещён, хорошая попытка 😎", "sudo su": "Ты кто такой? Иди сюда",
    "старый": "Старый это классика, ты наш человек", "old": "Old is classic, you are our kind of person",
    "картошка": "Сервера картошки это отдельный вид искусства", "potato": "Potato servers are a separate art form",
    "танк": "Какой танк? У нас тут моды, а не полигон", "tank": "What tank? We have mods here, not a training ground",
    "лол": "Лол принят, возвращайся с идеями", "lol": "Lol accepted, come back with ideas",
    "ааа": "Тихо, я тут", "мод": "Мод? Тогда тебе в «Моды» 👇", "mod": "Mod? Then go to 'Mods' 👇",
    "привет": "Привет, выбирай раздел ниже", "hello": "Hello, choose a section below", "hi": "Hi, what do you want? Buttons below",
    "прив": "Прив, чё хотел? Кнопки внизу", "здарова": "Здарова, чё по модам?",
    "как дела": "Всё отлично, моды пилим, а у тебя?", "how are you": "Doing great, making mods, and you?",
    "кто ты": "Я бот MOD_rak.rar, раздаю моды и собираю идеи", "who are you": "I am the MOD_rak.rar bot, I share mods and collect ideas",
    "ты бот": "Да, и горжусь этим, нажми кнопку", "помоги": "Кнопка «Помощь» в меню ниже 👇", "help": "The 'Help' button is in the menu below 👇",
    "где моды": "Кнопка «Моды» в меню ниже 👇", "where are mods": "The 'Mods' button is in the menu below 👇",
    "скачать": "Кнопка «Моды» в меню ниже 👇", "download": "The 'Mods' button is in the menu below 👇",
    "3 часа ночи": "Ты чего не спишь? Иди спать, моды подождут", "3 часа": "Ты чего не спишь? Иди спать, моды подождут",
    "ракета": "Ракета не тут, у нас раки 🦀", "google": "Гугли сам, я моды раздаю", "яндекс": "Яндекс не поможет, только кнопки ниже",
}

ALL_MENU_BUTTONS = set()
for lang_data in LOCALES.values():
    for k, v in lang_data.items():
        if k.startswith("btn_") or (k.startswith("misc_") and k.endswith("_btn")) or (k.startswith("help_") and k.endswith("_btn")):
            ALL_MENU_BUTTONS.add(v)


def default_user_data() -> dict:
    return {
        "lang": None, "nickname": None, "gold": 0, "credits": 1500, "xp": 0,
        "rank_id": 1, "downloads": 0, "ideas": 0, "questions": 0, "bans": 0,
        "achievements": [], "registered": datetime.now().strftime("%Y-%m-%d"), "appeal_pending": False,
        "tanks": ["FV215B 183"], "selected_tank": "FV215B 183", "battles": 0, "wins": 0, "losses": 0,
        "friends": [], "friend_requests": [], "last_anim_msg": None,
        "storage": {},
        "consumables": {"repair": 2, "adrenaline": 2, "gold_shells": 5},
        "event_tokens": 0, "event_claimed": [],
    }


def load_data():
    FILE_IDS.clear()
    FILE_IDS.update({
        "old_font.rar": "BQACAgIAAyEFAASo0DuCAAPRaudEoy_WaUJytv6Ax-5vHj49Zk8AAqqZAAJuI4FJZH-8dxswqq09BA",
        "old_medals.zip": "BQACAgIAAyEFAASo0DuCAAPQaudEo89jj1q6kdFa5l4mjYzZCmoAAqmZAAJuI4FJly1Z9B-lN4E9BA",
        "old_ui.rar": "BQACAgIAAyEFAASo0DuCAAPSaudEozVgaEGz-USX1kCO8mw9czsAAp-qAAJqFCBLsufG1Xs4z3E9BA",
        "OLD_Boosters.zip": "BQACAgIAAxkBAAElXbVrGBbW2XiTwETUZH2jzVQ-ndbJtQAC3KwAAhwqqEi2LUVDsVIr-D0E",
        "container_open.gif": "CgACAgIAAxkBAAEkuYhq_rVAcm5eopqKZ30jCMZM1yKjfQACDZoAAuC5MEvOX4UijG052z0E",
    })
    try:
        with open(_resolve_read_path(FILE_IDS_PATH), encoding="utf-8") as f:
            FILE_IDS.update(json.load(f))
    except Exception:
        pass

    try:
        with open(TANKS_PATH, encoding="utf-8") as f:
            TANKS_DB.update(json.load(f))
        logger.info(f"Успешно загружено {len(TANKS_DB)} танков.")
    except Exception as e:
        logger.error(f"Ошибка загрузки tanks.json: {e}")
        TANKS_DB["FV215B 183"] = {"hp": 1800, "damage": 950, "pen": 300, "armor": 152, "reload": 18.5, "price": 0}

    try:
        with open(USERS_PATH, encoding="utf-8") as f:
            raw = json.load(f)
            for uid, val in raw.items():
                if isinstance(val, str):
                    new_data = default_user_data()
                    new_data["lang"] = val
                    USERS[uid] = new_data
                else:
                    base = default_user_data()
                    base.update(val)
                    if "gold" not in val and val.get("xp", 0) > 0:
                        base["gold"] = val["xp"]
                    if not isinstance(base.get("storage"), dict):
                        base["storage"] = {}
                    if not isinstance(base.get("consumables"), dict):
                        base["consumables"] = {"repair": 2, "adrenaline": 2, "gold_shells": 5}
                    if "lang" not in val or val["lang"] not in ["ru", "be", "en"]:
                        base["lang"] = None
                    USERS[uid] = base
    except Exception:
        pass

    try:
        with open(BANNED_PATH, encoding="utf-8") as f:
            BANNED.update(json.load(f))
    except Exception:
        pass

    try:
        with open(FALLBACKS_PATH, encoding="utf-8") as f:
            FALLBACKS.update(json.load(f))
    except Exception as e:
        logger.error(f"Ошибка загрузки fallbacks.json: {e}")


def save_file_ids():
    with open(FILE_IDS_PATH, "w", encoding="utf-8") as f:
        json.dump(FILE_IDS, f)


def save_users():
    with open(USERS_PATH, "w", encoding="utf-8") as f:
        json.dump(USERS, f, ensure_ascii=False)


def save_banned():
    with open(BANNED_PATH, "w", encoding="utf-8") as f:
        json.dump(BANNED, f)


load_data()

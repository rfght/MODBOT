MOD_NAMES = {
    "old_font": {"ru": "Старый шрифт", "be": "Стары шрыфт", "en": "Old Font"},
    "old_medals": {"ru": "Старые медали", "be": "Старыя медалі", "en": "Old Medals"},
    "old_ui": {"ru": "Старый UI ангара", "be": "Стары UI ангара", "en": "Old Hangar UI"},
}

RANKS = {
    1:  ("Новичок", 0, 0, "user"), 2:  ("Гость", 100, 0, "user"), 3:  ("Освоившийся", 300, 0, "user"),
    4:  ("Постоянный", 700, 0, "user"), 5:  ("Ветеран", 1500, 0, "user"), 6:  ("Активный", 3000, 0, "user"),
    7:  ("Знаток", 6000, 0, "user"), 8:  ("Эксперт", 12000, 0, "user"), 9:  ("Гуру", 24000, 0, "user"),
    10: ("Легенда", 48000, 0, "user"), 11: ("Идейный", 0, 1, "modder"), 12: ("Юный мододел", 0, 3, "modder"),
    13: ("Мододел", 0, 5, "modder"), 14: ("Старший мододел", 0, 10, "modder"), 15: ("Мастер модов", 0, 20, "modder"),
    16: ("Тестер", 0, 0, "staff"), 17: ("Младший модератор", 0, 0, "staff"), 18: ("Модератор", 0, 0, "staff"),
    19: ("Администратор", 0, 0, "staff"), 20: ("Вице-владелец", 0, 0, "staff"), 21: ("Владелец", 0, 0, "staff"),
}

CONTAINERS_DB = {
    "ussr": {"name": "📦 Контейнер СССР", "price": 2000, "tanks": ["Т-62А", "Об. 907", "Об. 140", "Т-22 ср.", "Об. 430Б", "ИС-7", "ИС-4", "ИС-3", "КВ-4", "Т-54"]},
    "germany": {"name": "📦 Контейнер Германии", "price": 2000, "tanks": ["Leopard 1", "E 50 M", "Kpz 50 t", "Maus", "E 100", "E 75", "VK 45.02 B", "Tiger II", "Panther II", "JgPz E 100"]},
    "usa": {"name": "📦 Контейнер США", "price": 2000, "tanks": ["M48 Patton", "M60", "T110E5", "T57 Heavy", "T29", "T32", "T34", "Pershing", "T69", "T95E2"]},
    "uk": {"name": "📦 Контейнер Британии", "price": 2000, "tanks": ["FV4202", "FV4005", "FV215b (183)", "Conway", "Cromwell", "Centurion 7/1", "AT 15", "Charioteer", "Black Prince", "Tortoise"]},
    "france": {"name": "📦 Контейнер Франции", "price": 2000, "tanks": ["AMX 50 B", "AMX M4 54", "Foch B", "Batchat 25t", "AMX 13 90", "AMX 50 100", "Lorraine 40 t", "AMX 13 75", "BDR G1 B", "ARL 44"]},
    "asia": {"name": "📦 Контейнер Азии", "price": 2000, "tanks": ["Type 5 Heavy", "STB-1", "WZ-121", "121B", "Type 61", "WZ-120", "Chi-To", "Chi-Ri", "Type 58", "Type 97 Chi-Ha"]},
    "europe": {"name": "📦 Контейнер Европы", "price": 2000, "tanks": ["Progetto 65", "TVP T 50/51", "CS-63", "Carro 45t", "Lion", "Object 263", "T110E3", "T110E4", "FV217 Badger", "Object 705A"]},
    "premium": {"name": "💎 Премиум контейнер", "price": 5000, "tanks": ["Object 277", "Object 907", "M60", "121B", "Carro 45t", "T95E2", "IS-6", "T26E4 SuperPershing", "Type 59", "T-34-85 Рыжий"]},
    "top": {"name": "🏆 Топовый контейнер (10 лвл)", "price": 8000, "tanks": ["ИС-7", "Маус", "E 100", "T110E5", "T57 Heavy", "FV215B 183", "FV4005", "Object 268", "Leopard 1", "AMX 50 B"]},
    "secret": {"name": "🕶 Секретный контейнер", "price": 10000, "tanks": ["Type 5 Heavy", "FV4005", "Object 277", "Kpz 50 t"]}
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

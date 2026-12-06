from aiogram import Router, F
from aiogram.filters import Command, CommandObject
from aiogram.types import Message

# --- Роутер (убедитесь, что он уже объявлен выше) ---
event_router = Router()

# ... (ваш код с EVENT_REWARDS, TOTAL_COST, get_tokens_for_battle и роутерами) ...

# ==========================================
# АДМИНСКИЕ КОМАНДЫ ИВЕНТА
# ==========================================

# 1. Команда /testevent с аргументом
@event_router.message(Command("testevent"))
async def cmd_test_event(message: Message, command: CommandObject):
    from bot import USERS, save_users, ADMIN_IDS
    
    # Проверка на админа
    if message.from_user.id not in ADMIN_IDS:
        await message.answer("❌ У вас нет прав для использования этой команды.")
        return

    # Получаем аргумент (количество жетонов), по умолчанию 255
    amount = 255
    if command.args:
        try:
            amount = int(command.args.strip())
        except ValueError:
            await message.answer("❌ Неверный формат. Используйте: `/testevent 100`", parse_mode="Markdown")
            return

    uid = str(message.from_user.id)
    if uid not in USERS:
        await message.answer("Ты не зарегистрирован в боте.")
        return
        
    # Начисляем жетоны
    USERS[uid]["event_tokens"] = USERS[uid].get("event_tokens", 0) + amount
    save_users()
    
    await message.answer(
        f"✅ Тебе начислено <b>{amount}</b> {EVENT_CURRENCY}.\n"
        f"Твой баланс: <b>{USERS[uid]['event_tokens']}</b>", 
        parse_mode="HTML"
    )

# 2. Запасной вариант: если пользователь напишет "testevent" без слэша
# Это поможет, если вы забудете поставить "/" (как на скриншоте)
@event_router.message(F.text.lower().in_({"testevent", "тестевент"}))
async def cmd_test_event_text(message: Message):
    from bot import USERS, save_users, ADMIN_IDS
    
    if message.from_user.id not in ADMIN_IDS:
        return # Молча игнорируем, если не админ
        
    uid = str(message.from_user.id)
    if uid not in USERS:
        await message.answer("Ты не зарегистрирован в боте.")
        return
        
    amount = 255  # Выдаем дефолтные 255
    USERS[uid]["event_tokens"] = USERS[uid].get("event_tokens", 0) + amount
    save_users()
    
    await message.answer(
        f"⚠️ Вы написали команду без слэша, но я её распознал.\n"
        f"✅ Тебе начислено <b>{amount}</b> {EVENT_CURRENCY}.\n"
        f"Твой баланс: <b>{USERS[uid]['event_tokens']}</b>", 
        parse_mode="HTML"
    )

# 3. Команда для сброса прогресса ивента
@event_router.message(Command("reset_event"))
async def cmd_reset_event(message: Message):
    from bot import USERS, save_users, ADMIN_IDS
    
    if message.from_user.id not in ADMIN_IDS:
        await message.answer("❌ У вас нет прав для использования этой команды.")
        return
        
    uid = str(message.from_user.id)
    if uid in USERS:
        USERS[uid]["event_tokens"] = 0
        USERS[uid]["event_claimed"] = []
        save_users()
        await message.answer("✅ Твой прогресс ивента полностью сброшен.")
    else:
        await message.answer("Ты не зарегистрирован в боте.")

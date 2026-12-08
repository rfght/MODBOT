import asyncio
import os
import sys

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
if CURRENT_DIR not in sys.path:
    sys.path.insert(0, CURRENT_DIR)

from aiogram import Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage

from config import bot, logger
from events import event_router
from handlers import register_all_routers

dp = Dispatcher(storage=MemoryStorage())

dp.include_router(event_router)
register_all_routers(dp)


async def main():
    logger.info("Bot started")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())

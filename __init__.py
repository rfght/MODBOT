from aiogram import Dispatcher

from .admin import admin_router
from .battle import battle_router
from .group import group_router
from .mods_and_help import mods_help_router
from .profile import profile_router
from .shop import shop_router
from .start import start_router


def register_all_routers(dp: Dispatcher) -> None:
    dp.include_router(admin_router)
    dp.include_router(profile_router)
    dp.include_router(shop_router)
    dp.include_router(battle_router)
    dp.include_router(mods_help_router)
    dp.include_router(group_router)
    dp.include_router(start_router)

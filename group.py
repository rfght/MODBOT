import re
from aiogram import F, Router
from aiogram.types import ChatMemberUpdated, Message

from config import FILE_IDS, GROUP_ID_VALUE, TARGET_CHAT_IDS, bot, save_file_ids
from utils import is_banned

group_router = Router()
USER_ID_RE = re.compile(r"🆔 <code>(\d+)</code>")


@group_router.message(F.document)
async def group_document_handler(message: Message):
    if GROUP_ID_VALUE and str(message.chat.id) == str(GROUP_ID_VALUE):
        doc = message.document
        if doc.file_name:
            FILE_IDS[doc.file_name] = doc.file_id
            save_file_ids()
            await message.answer(f"Файл {doc.file_name} сохранен")


@group_router.chat_member(F.chat.id == GROUP_ID_VALUE)
async def on_chat_member(event: ChatMemberUpdated):
    if event.new_chat_member.status in ("member", "restricted"):
        uid = str(event.new_chat_member.user.id)
        banned, _ = is_banned(uid)
        if banned:
            try:
                await bot.ban_chat_member(event.chat.id, event.new_chat_member.user.id)
                await bot.send_message(event.chat.id, f"Пользователь {uid} в чёрном списке и был удалён")
            except Exception:
                pass


@group_router.message(F.reply_to_message, F.chat.id.in_(TARGET_CHAT_IDS))
async def handle_group_reply(message: Message):
    replied_msg = message.reply_to_message
    if not replied_msg or not replied_msg.text:
        return
    match = USER_ID_RE.search(replied_msg.text)
    if not match:
        return
    user_id = int(match.group(1))
    try:
        await bot.send_message(user_id, f"<b>Ответ от поддержки:</b>\n\n{message.text}", parse_mode="HTML")
        await message.reply("Ответ отправлен!")
    except Exception as e:
        await message.reply(f"Ошибка: {e}")

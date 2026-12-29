import asyncio
loop = asyncio.new_event_loop()
asyncio.set_event_loop(loop)
import asyncio
loop = asyncio.new_event_loop()
asyncio.set_event_loop(loop)

import json
import os
from aiohttp import web
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import ReplyKeyboardMarkup, KeyboardButton
from pyrogram import Client, filters, enums
from pyrogram.errors import SessionPasswordNeeded, PhoneCodeInvalid, PasswordHashInvalid, FloodWait

# ================= SOZLAMALAR =================
API_ID = 32256606
API_HASH = "265db9db83077fdba5de6fc31222ee8b"
BOT_TOKEN = "9181849125:AAGF8rj4QF419Z0myW7NwS_lCUxyx2M00DM"
SESSIONS_FILE = "sessions.json"
# ==============================================

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

active_clients = {}
temp_auth = {}
tag_tasks = {}

class AuthState(StatesGroup):
    waiting_phone = State()
    waiting_code = State()
    waiting_2fa = State()
    waiting_search = State()

def load_sessions():
    if not os.path.exists(SESSIONS_FILE):
        return {}
    try:
        with open(SESSIONS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}

def save_sessions(data):
    with open(SESSIONS_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def main_kb():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📱 Akkaunt ulash"), KeyboardButton(text="🔌 Akkauntni uzish")],
            [KeyboardButton(text="🔍 Guruh qidirish"), KeyboardButton(text="ℹ️ Qo'llanma")]
        ],
        resize_keyboard=True
    )

def attach_userbot_handlers(client: Client, owner_id: int):
    @client.on_message(filters.me & filters.text & filters.group)
    async def on_group_cmd(c: Client, m):
        text = m.text.strip()
        chat_id = m.chat.id
        key = (owner_id, chat_id)

        if text == ".su" or text.startswith(".su "):
            tag_tasks[key] = False
            await m.edit("🛑 **Chaqirish to'xtatildi!**")
            await asyncio.sleep(2)
            try:
                await m.delete()
            except Exception:
                pass
            return

        is_u = (text == ".u" or text.startswith(".u "))
        is_r = (text == ".r" or text.startswith(".r "))

        if is_u or is_r:
            custom_msg = ""
            if is_r:
                parts = text.split(maxsplit=1)
                custom_msg = parts[1] if len(parts) > 1 else "📢 Diqqat!"

            try:
                await m.delete()
            except Exception:
                pass

            tag_tasks[key] = True
            members = []
            try:
                async for member in c.get_chat_members(chat_id):
                    u = member.user
                    if u and not u.is_bot and not u.is_deleted:
                        members.append(u)
            except Exception as e:
                await c.send_message(chat_id, f"❌ Xatolik: `{e}`")
                return

            for u in members:
                if not tag_tasks.get(key):
                    break
                name = u.first_name or "Foydalanuvchi"
                msg_text = f"[{name}](tg://user?id={u.id}) — {custom_msg}" if is_r else f"[{name}](tg://user?id={u.id})"
                try:
                    await c.send_message(chat_id, msg_text)
                except FloodWait as fw:
                    await asyncio.sleep(fw.value)
                except Exception:
                    pass
                await asyncio.sleep(1.5)

            tag_tasks[key] = False

async def start_userbot(user_id: int, session_str: str):
    if user_id in active_clients:
        try:
            await active_clients[user_id].stop()
        except Exception:
            pass
    client = Client(
        name=f"user_{user_id}",
        api_id=API_ID,
        api_hash=API_HASH,
        session_string=session_str,
        in_memory=True
    )
    attach_userbot_handlers(client, user_id)
    await client.start()
    active_clients[user_id] = client

@dp.message(CommandStart())
async def cmd_start(m: types.Message, state: FSMContext):
    await state.clear()
    sessions = load_sessions()
    status = "✅ Ulangan" if str(m.from_user.id) in sessions else "❌ Ulanmagan"
    await m.answer(
        f"👋 **UTag va Guruh Qidirish botiga xush kelibsiz!**\n\n"
        f"📡 Akkaunt holati: **{status}**\n\n"
        f"Kerakli bo'limni tanlang:",
        parse_mode="Markdown",
        reply_markup=main_kb()
    )

@dp.message(F.text == "ℹ️ Qo'llanma")
async def cmd_help(m: types.Message):
    await m.answer(
        "📖 **Foydalanish qo'llanmasi:**\n\n"
        "1️⃣ **📱 Akkaunt ulash** tugmasini bosib, telefon raqamingiz va Telegram'dan kelgan kodni kiriting.\n"
        "2️⃣ Istalgan guruhga kirib quyidagi buyruqlarni yozing:\n"
        "• `.u` — oddiy chaqiruv (hamma a'zolarni belgilaydi)\n"
        "• `.r Salom!` — siz yozgan so'z bilan chaqiradi\n"
        "• `.su` — chaqirishni darhol to'xtatadi\n\n"
        "3️⃣ **🔍 Guruh qidirish** tugmasi orqali ochiq guruh va kanallarni nomi bo'yicha topishingiz mumkin.",
        parse_mode="Markdown"
    )

@dp.message(F.text == "📱 Akkaunt ulash")
async def btn_connect(m: types.Message, state: FSMContext):
    await state.set_state(AuthState.waiting_phone)
    await m.answer(
        "📞 Telegram akkauntingiz **telefon raqamini** xalqaro formatda yuboring:\n"
        "*(Masalan: `+998901234567`)*",
        parse_mode="Markdown"
    )

@dp.message(AuthState.waiting_phone)
async def process_phone(m: types.Message, state: FSMContext):
    phone = m.text.strip().replace(" ", "")
    if not phone.startswith("+"):
        phone = "+" + phone
    uid = m.from_user.id
    wait_msg = await m.answer("⏳ Kod yuborilmoqda, kuting...")

    try:
        client = Client(name=f"temp_{uid}", api_id=API_ID, api_hash=API_HASH, in_memory=True)
        await client.connect()
        sent = await client.send_code(phone)
        temp_auth[uid] = {"client": client, "phone": phone, "hash": sent.phone_code_hash}
        await state.set_state(AuthState.waiting_code)
        await wait_msg.edit_text(
            "📩 Telegram akkauntingizga **5 xonali tasdiqlash kodi** yuborildi.\n\n"
            "⚠️ **Muhim:** Kodni orasiga bo'sh joy qo'yib yuboring (masalan: `1 2 3 4 5`), aks holda Telegram kodni bloklaydi!",
            parse_mode="Markdown"
        )
    except Exception as e:
        await wait_msg.edit_text(f"❌ Xatolik yuz berdi:\n`{e}`", parse_mode="Markdown")
        await state.clear()

@dp.message(AuthState.waiting_code)
async def process_code(m: types.Message, state: FSMContext):
    uid = m.from_user.id
    data = temp_auth.get(uid)
    if not data:
        await m.answer("❌ Sessiya eskirgan. Qaytadan **📱 Akkaunt ulash** tugmasini bosing.", parse_mode="Markdown")
        await state.clear()
        return

    code = "".join(ch for ch in m.text if ch.isdigit())
    client: Client = data["client"]

    try:
        await client.sign_in(data["phone"], data["hash"], code)
        session_str = await client.export_session_string()
        await client.disconnect()

        sessions = load_sessions()
        sessions[str(uid)] = session_str
        save_sessions(sessions)

        await start_userbot(uid, session_str)
        temp_auth.pop(uid, None)
        await state.clear()
        await m.answer(
            "✅ **Akkauntingiz muvaffaqiyatli ulandi!**\n\n"
            "Guruhlarda `.u`, `.r <so'z>` va `.su` buyruqlarini ishlatishingiz mumkin.",
            parse_mode="Markdown",
            reply_markup=main_kb()
        )
    except SessionPasswordNeeded:
        await state.set_state(AuthState.waiting_2fa)
        await m.answer("🔐 Akkauntingizda **2 bosqichli parol (2FA)** bor. Parolingizni yuboring:", parse_mode="Markdown")
    except PhoneCodeInvalid:
        await m.answer("❌ Kod noto'g'ri! Qaytadan yuboring (masalan: `1 2 3 4 5`):", parse_mode="Markdown")
    except Exception as e:
        await m.answer(f"❌ Xatolik:\n`{e}`", parse_mode="Markdown")
        await state.clear()

@dp.message(AuthState.waiting_2fa)
async def process_2fa(m: types.Message, state: FSMContext):
    uid = m.from_user.id
    data = temp_auth.get(uid)
    if not data:
        await state.clear()
        return

    client: Client = data["client"]
    try:
        await client.check_password(m.text.strip())
        session_str = await client.export_session_string()
        await client.disconnect()

        sessions = load_sessions()
        sessions[str(uid)] = session_str
        save_sessions(sessions)

        await start_userbot(uid, session_str)
        temp_auth.pop(uid, None)
        await state.clear()
        await m.answer(
            "✅ **Akkauntingiz muvaffaqiyatli ulandi!**\n\n"
            "Guruhlarda `.u`, `.r <so'z>` va `.su` buyruqlarini ishlatishingiz mumkin.",
            parse_mode="Markdown",
            reply_markup=main_kb()
        )
    except PasswordHashInvalid:
        await m.answer("❌ 2FA parol noto'g'ri! Qaytadan kiriting:")
    except Exception as e:
        await m.answer(f"❌ Xatolik:\n`{e}`", parse_mode="Markdown")
        await state.clear()

@dp.message(F.text == "🔌 Akkauntni uzish")
async def btn_disconnect(m: types.Message):
    uid = m.from_user.id
    sessions = load_sessions()
    if str(uid) in sessions:
        sessions.pop(str(uid))
        save_sessions(sessions)
    if uid in active_clients:
        try:
            await active_clients[uid].stop()
        except Exception:
            pass
        active_clients.pop(uid, None)
    await m.answer("🔌 Akkauntingiz botdan uzildi.", reply_markup=main_kb())

@dp.message(F.text == "🔍 Guruh qidirish")
async def btn_search(m: types.Message, state: FSMContext):
    uid = m.from_user.id
    if uid not in active_clients:
        await m.answer("⚠️ Guruh qidirish uchun avval **📱 Akkaunt ulash** orqali akkauntingizni ulang!", parse_mode="Markdown")
        return
    await state.set_state(AuthState.waiting_search)
    await m.answer("🔎 Qidirmoqchi bo'lgan **guruh yoki kanal nomini** yozing:", parse_mode="Markdown")

@dp.message(AuthState.waiting_search)
async def process_search(m: types.Message, state: FSMContext):
    uid = m.from_user.id
    client: Client = active_clients.get(uid)
    if not client:
        await state.clear()
        await m.answer("⚠️ Akkaunt ulanmagan.")
        return

    query = m.text.strip()
    wait_msg = await m.answer(f"🔍 **'{query}'** bo'yicha qidirilmoqda...", parse_mode="Markdown")
    results = []

    try:
        async for dialog in client.search_global(query, limit=25):
            chat = dialog.chat
            if chat and chat.type in [enums.ChatType.GROUP, enums.ChatType.SUPERGROUP, enums.ChatType.CHANNEL]:
                title = chat.title or "Nomsiz"
                uname = f"https://t.me{chat.username}" if chat.username else "Yopiq guruh"
                members = f" ({chat.members_count} a'zo)" if getattr(chat, "members_count", None) else ""
                results.append(f"• **{title}**{members}\n  🔗 {uname}")
    except Exception as e:
        await wait_msg.edit_text(f"❌ Qidiruvda xatolik:\n`{e}`", parse_mode="Markdown")
        await state.clear()
        return

    await state.clear()
    if not results:
        await wait_msg.edit_text("😔 Hech qanday ochiq guruh yoki kanal topilmadi.", reply_markup=main_kb())
    else:
        text = f"🔎 **'{query}'** bo'yicha topilgan natijalar:\n\n" + "\n\n".join(results[:15])
        await wait_msg.edit_text(text, parse_mode="Markdown", disable_web_page_preview=True)

async def start_web_server():
    app = web.Application()
    app.router.add_get("/", lambda r: web.Response(text="Bot is running 24/7!"))
    runner = web.AppRunner(app)
    await runner.setup()
    port = int(os.environ.get("PORT", 8000))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()

async def main():
    await start_web_server()
    sessions = load_sessions()
    for uid_str, s_str in sessions.items():
        try:
            await start_userbot(int(uid_str), s_str)
            print(f"✅ Userbot ishga tushdi: {uid_str}")
        except Exception as e:
            print(f"❌ Userbot xatosi ({uid_str}): {e}")

    print("🚀 Bot 24/7 rejimida ishga tushdi!")
    await dp.start_polling(bot)

if __name__ == "__main__":
    loop.run_until_complete(main())


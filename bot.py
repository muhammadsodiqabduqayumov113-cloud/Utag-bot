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
from aiogram.types import ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton
from pyrogram import Client, filters, enums
from pyrogram.errors import SessionPasswordNeeded, PhoneCodeInvalid, PasswordHashInvalid, FloodWait

# ================= SOZLAMALAR =================
API_ID = 32256606
API_HASH = "265db9db83077fdba5de6fc31222ee8b"
BOT_TOKEN = "9181849125:AAGF8rj4QF419Z0myW7NwS_lCUxyx2M00DM"
MAIN_ADMIN = 8226399969
DB_FILE = "utag_db.json"
# ==============================================

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

active_clients = {}
temp_auth = {}
tag_tasks = {}

class BotState(StatesGroup):
    waiting_phone = State()
    waiting_code = State()
    waiting_2fa = State()
    waiting_search = State()
    waiting_broadcast = State()
    waiting_add_ch = State()
    waiting_add_adm = State()

def load_db():
    if not os.path.exists(DB_FILE):
        return {"users": [], "admins": [], "channels": [], "sessions": {}}
    try:
        with open(DB_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        data.setdefault("users", [])
        data.setdefault("admins", [])
        data.setdefault("channels", [])
        data.setdefault("sessions", {})
        return data
    except Exception:
        return {"users": [], "admins": [], "channels": [], "sessions": {}}

def save_db(data):
    with open(DB_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def is_admin(uid: int) -> bool:
    if uid == MAIN_ADMIN:
        return True
    return uid in load_db()["admins"]

async def check_sub(uid: int) -> bool:
    if is_admin(uid):
        return True
    db = load_db()
    for ch in db["channels"]:
        try:
            member = await bot.get_chat_member(ch["id"], uid)
            if member.status not in ["member", "administrator", "creator"]:
                return False
        except Exception:
            return False
    return True

def sub_kb():
    db = load_db()
    rows = [[InlineKeyboardButton(text=f"➕ {ch['title']}", url=ch["link"])] for ch in db["channels"]]
    rows.append([InlineKeyboardButton(text="✅ Tekshirish", callback_data="check_sub")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

def main_kb(uid: int):
    kb = [
        [KeyboardButton(text="📱 Akkaunt ulash"), KeyboardButton(text="🔌 Akkauntni uzish")],
        [KeyboardButton(text="🔍 Guruh qidirish"), KeyboardButton(text="ℹ️ Qo'llanma")]
    ]
    if is_admin(uid):
        kb.append([KeyboardButton(text="⚙️ Admin Panel")])
    return ReplyKeyboardMarkup(keyboard=kb, resize_keyboard=True)

def admin_inline_kb(uid: int):
    rows = [
        [InlineKeyboardButton(text="📊 Statistika", callback_data="adm_stats"),
         InlineKeyboardButton(text="✉️ Xabar yuborish", callback_data="adm_cast")],
        [InlineKeyboardButton(text="📢 Kanal qo'shish", callback_data="adm_add_ch"),
         InlineKeyboardButton(text="❌ Kanal o'chirish", callback_data="adm_del_ch")]
    ]
    if uid == MAIN_ADMIN:
        rows.append([
            InlineKeyboardButton(text="👤 Admin qo'shish", callback_data="adm_add_adm"),
            InlineKeyboardButton(text="🗑 Admin o'chirish", callback_data="adm_del_adm")
        ])
    return InlineKeyboardMarkup(inline_keyboard=rows)

def attach_userbot_handlers(client: Client, owner_id: int):
    @client.on_message(filters.me & filters.text & filters.group)
    async def on_group_cmd(c: Client, m):
        text = m.text.strip()
        chat_id = m.chat.id
        key = (owner_id, chat_id)

        if text == ".su" or text.startswith(".su "):
            tag_tasks[key] = False
            await m.edit("🛑 **Chaqirish to'xtatildi!**")
            await asyncio.sleep(1.5)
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
                await asyncio.sleep(0.5)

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
    uid = m.from_user.id
    db = load_db()
    if uid not in db["users"]:
        db["users"].append(uid)
        save_db(db)

    if not await check_sub(uid):
        await m.answer("❗️ Botdan foydalanish uchun quyidagi kanallarga obuna bo'ling:", reply_markup=sub_kb())
        return

    status = "✅ Ulangan" if str(uid) in db["sessions"] else "❌ Ulanmagan"
    await m.answer(
        f"👋 **UTag va Guruh Qidirish botiga xush kelibsiz!**\n\n"
        f"📡 Akkaunt holati: **{status}**\n\n"
        f"Kerakli bo'limni tanlang:",
        parse_mode="Markdown",
        reply_markup=main_kb(uid)
    )

@dp.callback_query(F.data == "check_sub")
async def cb_check_sub(call: types.CallbackQuery):
    uid = call.from_user.id
    if await check_sub(uid):
        await call.message.delete()
        await call.message.answer("✅ Obuna tasdiqlandi! Bo'limni tanlang:", reply_markup=main_kb(uid))
    else:
        await call.answer("❌ Hali barcha kanallarga obuna bo'lmadingiz!", show_alert=True)

# ================= ADMIN PANEL =================
@dp.message(F.text == "⚙️ Admin Panel")
async def btn_admin_panel(m: types.Message, state: FSMContext):
    uid = m.from_user.id
    if not is_admin(uid):
        return
    await state.clear()
    await m.answer("⚙️ **Admin boshqaruv paneli:**", parse_mode="Markdown", reply_markup=admin_inline_kb(uid))

@dp.callback_query(F.data == "adm_stats")
async def cb_stats(call: types.CallbackQuery):
    if not is_admin(call.from_user.id):
        return
    db = load_db()
    await call.answer(
        f"👥 Jami foydalanuvchilar: {len(db['users'])} ta\n"
        f"📱 Ulangan akkauntlar: {len(active_clients)} ta\n"
        f"👮‍♂️ Qo'shimcha adminlar: {len(db['admins'])} ta",
        show_alert=True
    )

@dp.callback_query(F.data == "adm_cast")
async def cb_cast(call: types.CallbackQuery, state: FSMContext):
    if not is_admin(call.from_user.id):
        return
    await state.set_state(BotState.waiting_broadcast)
    await call.message.answer("✉️ Barcha foydalanuvchilarga yubormoqchi bo'lgan xabaringizni yuboring (matn, rasm yoki video):")

@dp.message(BotState.waiting_broadcast)
async def process_cast(m: types.Message, state: FSMContext):
    if not is_admin(m.from_user.id):
        return
    await state.clear()
    db = load_db()
    sent, fail = 0, 0
    status_msg = await m.answer("⏳ Xabar yuborilmoqda...")
    for u in db["users"]:
        try:
            await m.copy_to(u)
            sent += 1
        except Exception:
            fail += 1
        await asyncio.sleep(0.05)
    await status_msg.edit_text(f"✅ Xabar yuborildi!\n\n🟢 Yetib bordi: {sent} ta\n🔴 Bloklagan: {fail} ta")

@dp.callback_query(F.data == "adm_add_ch")
async def cb_add_ch(call: types.CallbackQuery, state: FSMContext):
    if not is_admin(call.from_user.id):
        return
    await state.set_state(BotState.waiting_add_ch)
    await call.message.answer(
        "📢 Kanal qo'shish uchun avval **botni o'sha kanalga admin qiling**, so'ng kanalning **@username** yoki **ID raqamini** yuboring:\n"
        "*(Masalan: `@mening_kanalim` yoki `-1001234567890`)*",
        parse_mode="Markdown"
    )

@dp.message(BotState.waiting_add_ch)
async def process_add_ch(m: types.Message, state: FSMContext):
    if not is_admin(m.from_user.id):
        return
    target = m.text.strip()
    try:
        chat = await bot.get_chat(target)
        link = chat.invite_link or (f"https://t.me{chat.username}" if chat.username else None)
        if not link:
            link = await bot.export_chat_invite_link(chat.id)
        db = load_db()
        db["channels"] = [c for c in db["channels"] if c["id"] != chat.id]
        db["channels"].append({"id": chat.id, "title": chat.title, "link": link})
        save_db(db)
        await state.clear()
        await m.answer(f"✅ **{chat.title}** majburiy obunaga qo'shildi!", parse_mode="Markdown")
    except Exception as e:
        await m.answer(f"❌ Xatolik (bot kanalda admin ekanligini tekshiring):\n{e}")

@dp.callback_query(F.data == "adm_del_ch")
async def cb_del_ch(call: types.CallbackQuery):
    if not is_admin(call.from_user.id):
        return
    db = load_db()
    if not db["channels"]:
        await call.answer("Ulangan kanallar yo'q!", show_alert=True)
        return
    rows = [[InlineKeyboardButton(text=f"❌ {c['title']}", callback_data=f"rmch_{c['id']}")] for c in db["channels"]]
    await call.message.answer("🗑 O'chirmoqchi bo'lgan kanalni tanlang:", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))

@dp.callback_query(F.data.startswith("rmch_"))
async def cb_rm_ch(call: types.CallbackQuery):
    if not is_admin(call.from_user.id):
        return
    cid = int(call.data.split("_")[1])
    db = load_db()
    db["channels"] = [c for c in db["channels"] if c["id"] != cid]
    save_db(db)
    await call.message.edit_text("✅ Kanal o'chirildi!")

@dp.callback_query(F.data == "adm_add_adm")
async def cb_add_adm(call: types.CallbackQuery, state: FSMContext):
    if call.from_user.id != MAIN_ADMIN:
        return
    await state.set_state(BotState.waiting_add_adm)
    await call.message.answer("👤 Yangi adminning **Telegram ID** raqamini yuboring:", parse_mode="Markdown")

@dp.message(BotState.waiting_add_adm)
async def process_add_adm(m: types.Message, state: FSMContext):
    if m.from_user.id != MAIN_ADMIN:
        return
    if m.text and m.text.strip().isdigit():
        nid = int(m.text.strip())
        db = load_db()
        if nid not in db["admins"] and nid != MAIN_ADMIN:
            db["admins"].append(nid)
            save_db(db)
        await state.clear()
        await m.answer(f"✅ `{nid}` adminlar ro'yxatiga qo'shildi!", parse_mode="Markdown")
    else:
        await m.answer("❌ Faqat raqamlardan iborat ID kiriting!")

@dp.callback_query(F.data == "adm_del_adm")
async def cb_del_adm(call: types.CallbackQuery):
    if call.from_user.id != MAIN_ADMIN:
        return
    db = load_db()
    if not db["admins"]:
        await call.answer("Qo'shimcha adminlar yo'q!", show_alert=True)
        return
    rows = [[InlineKeyboardButton(text=f"❌ {a}", callback_data=f"rmadm_{a}")] for a in db["admins"]]
    await call.message.answer("🗑 O'chirmoqchi bo'lgan adminni tanlang:", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))

@dp.callback_query(F.data.startswith("rmadm_"))
async def cb_rm_adm(call: types.CallbackQuery):
    if call.from_user.id != MAIN_ADMIN:
        return
    aid = int(call.data.split("_")[1])
    db = load_db()
    if aid in db["admins"]:
        db["admins"].remove(aid)
        save_db(db)
    await call.message.edit_text(f"🗑 `{aid}` adminlikdan o'chirildi!", parse_mode="Markdown")

# ================= FOYDALANUVCHI TUGMALARI =================
@dp.message(F.text == "ℹ️ Qo'llanma")
async def cmd_help(m: types.Message):
    if not await check_sub(m.from_user.id):
        await m.answer("❗️ Avval kanallarga obuna bo'ling:", reply_markup=sub_kb())
        return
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
    if not await check_sub(m.from_user.id):
        await m.answer("❗️ Avval kanallarga obuna bo'ling:", reply_markup=sub_kb())
        return
    await state.set_state(BotState.waiting_phone)
    await m.answer(
        "📞 Telegram akkauntingiz **telefon raqamini** yuboring:\n"
        "*(Masalan: `+998901234567` yoki `901234567`)*",
        parse_mode="Markdown"
    )

@dp.message(BotState.waiting_phone)
async def process_phone(m: types.Message, state: FSMContext):
    digits = "".join(ch for ch in m.text if ch.isdigit())
    if len(digits) == 9:
        digits = "998" + digits
    phone = "+" + digits
    uid = m.from_user.id
    wait_msg = await m.answer(f"⏳ {phone} raqamiga kod yuborilmoqda, kuting...")

    try:
        client = Client(name=f"temp_{uid}", api_id=API_ID, api_hash=API_HASH, in_memory=True)
        await client.connect()
        sent = await client.send_code(phone)
        temp_auth[uid] = {"client": client, "phone": phone, "hash": sent.phone_code_hash}
        await state.set_state(BotState.waiting_code)
        await wait_msg.edit_text(
            "📩 Telegram akkauntingizga **5 xonali tasdiqlash kodi** yuborildi.\n\n"
            "⚠️ **Muhim:** Kodni orasiga bo'sh joy qo'yib yuboring (masalan: `1 2 3 4 5`), aks holda Telegram kodni bloklaydi!",
            parse_mode="Markdown"
        )
    except Exception as e:
        await wait_msg.edit_text(f"❌ Xatolik yuz berdi:\n{e}")
        await state.clear()

@dp.message(BotState.waiting_code)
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

        db = load_db()
        db["sessions"][str(uid)] = session_str
        save_db(db)

        await start_userbot(uid, session_str)
        temp_auth.pop(uid, None)
        await state.clear()
        await m.answer(
            "✅ **Akkauntingiz muvaffaqiyatli ulandi!**\n\n"
            "Guruhlarda `.u`, `.r <so'z>` va `.su` buyruqlarini ishlatishingiz mumkin.",
            parse_mode="Markdown",
            reply_markup=main_kb(uid)
        )
    except SessionPasswordNeeded:
        await state.set_state(BotState.waiting_2fa)
        await m.answer("🔐 Akkauntingizda **2 bosqichli parol (2FA)** bor. Parolingizni yuboring:", parse_mode="Markdown")
    except PhoneCodeInvalid:
        await m.answer("❌ Kod noto'g'ri! Qaytadan yuboring (masalan: `1 2 3 4 5`):", parse_mode="Markdown")
    except Exception as e:
        await m.answer(f"❌ Xatolik:\n{e}")
        await state.clear()

@dp.message(BotState.waiting_2fa)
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

        db = load_db()
        db["sessions"][str(uid)] = session_str
        save_db(db)

        await start_userbot(uid, session_str)
        temp_auth.pop(uid, None)
        await state.clear()
        await m.answer(
            "✅ **Akkauntingiz muvaffaqiyatli ulandi!**\n\n"
            "Guruhlarda `.u`, `.r <so'z>` va `.su` buyruqlarini ishlatishingiz mumkin.",
            parse_mode="Markdown",
            reply_markup=main_kb(uid)
        )
    except PasswordHashInvalid:
        await m.answer("❌ 2FA parol noto'g'ri! Qaytadan kiriting:")
    except Exception as e:
        await m.answer(f"❌ Xatolik:\n{e}")
        await state.clear()

@dp.message(F.text == "🔌 Akkauntni uzish")
async def btn_disconnect(m: types.Message):
    uid = m.from_user.id
    db = load_db()
    if str(uid) in db["sessions"]:
        db["sessions"].pop(str(uid))
        save_db(db)
    if uid in active_clients:
        try:
            await active_clients[uid].stop()
        except Exception:
            pass
        active_clients.pop(uid, None)
    await m.answer("🔌 Akkauntingiz botdan uzildi.", reply_markup=main_kb(uid))

@dp.message(F.text == "🔍 Guruh qidirish")
async def btn_search(m: types.Message, state: FSMContext):
    uid = m.from_user.id
    if not await check_sub(uid):
        await m.answer("❗️ Avval kanallarga obuna bo'ling:", reply_markup=sub_kb())
        return
    if uid not in active_clients:
        await m.answer("⚠️ Guruh qidirish uchun avval **📱 Akkaunt ulash** orqali akkauntingizni ulang!", parse_mode="Markdown")
        return
    await state.set_state(BotState.waiting_search)
    await m.answer("🔎 Qidirmoqchi bo'lgan **guruh yoki kanal nomini** yozing:", parse_mode="Markdown")

@dp.message(BotState.waiting_search)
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
        await wait_msg.edit_text(f"❌ Qidiruvda xatolik:\n{e}")
        await state.clear()
        return

    await state.clear()
    if not results:
        await wait_msg.edit_t

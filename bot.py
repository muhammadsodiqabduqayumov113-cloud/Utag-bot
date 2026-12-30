import asyncio
import json
import os
import random

try:
    asyncio.get_running_loop()
except RuntimeError:
    asyncio.set_event_loop(asyncio.new_event_loop())

from aiohttp import web
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton
from pyrogram import Client, filters
from pyrogram.errors import SessionPasswordNeeded, PhoneCodeInvalid, PasswordHashInvalid, FloodWait

API_ID = 32256606
API_HASH = "265db9db83077fdba5de6fc31222ee8b"
BOT_TOKEN = "9181849125:AAGF8rj4QF419Z0myW7NwS_lCUxyx2M00DM"
OWNERS = [8226399969, 8651298271]
DB_FILE = "utag_db.json"

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()
active_clients, temp_auth, tag_tasks = {}, {}, {}

class BotState(StatesGroup):
    waiting_phone = State()
    waiting_code = State()
    waiting_2fa = State()
    waiting_broadcast = State()
    waiting_add_ch = State()
    waiting_add_adm = State()
    waiting_suggest_word = State()
    waiting_admin_word = State()

def load_db():
    default = {
        "users": [],
        "admins": [],
        "channels": [],
        "sessions": {},
        "approved_words": ["📢 Diqqat, hamma guruhga!"],
        "pending_words": {}
    }
    if not os.path.exists(DB_FILE):
        return default
    try:
        with open(DB_FILE, "r", encoding="utf-8") as f:
            d = json.load(f)
        for k, v in default.items():
            d.setdefault(k, v)
        return d
    except Exception:
        return default

def save_db(data):
    with open(DB_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def is_owner(uid: int) -> bool:
    return uid in OWNERS

def is_admin(uid: int) -> bool:
    return is_owner(uid) or uid in load_db()["admins"]

async def check_sub(uid: int) -> bool:
    if is_admin(uid):
        return True
    for ch in load_db()["channels"]:
        try:
            m = await bot.get_chat_member(ch["id"], uid)
            if m.status not in ["member", "administrator", "creator"]:
                return False
        except Exception:
            return False
    return True

def sub_kb():
    rows = [[InlineKeyboardButton(text=f"➕ {ch['title']}", url=ch["link"])] for ch in load_db()["channels"]]
    rows.append([InlineKeyboardButton(text="✅ Tekshirish", callback_data="check_sub")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

def main_kb(uid: int):
    kb = [
        [KeyboardButton(text="📱 Akkauntlarim")],
        [KeyboardButton(text="✍️ So'z taklif qilish"), KeyboardButton(text="📋 Tasdiqlangan so'zlar")],
        [KeyboardButton(text="ℹ️ Qo'llanma")]
    ]
    if is_admin(uid):
        kb[-1].append(KeyboardButton(text="⚙️ Admin Panel"))
    return ReplyKeyboardMarkup(keyboard=kb, resize_keyboard=True)

def admin_inline_kb(uid: int):
    rows = [
        [InlineKeyboardButton(text="📊 Statistika", callback_data="adm_stats"), InlineKeyboardButton(text="✉️ Xabar yuborish", callback_data="adm_cast")],
        [InlineKeyboardButton(text="➕ So'z qo'shish", callback_data="adm_add_word"), InlineKeyboardButton(text="🗑 So'z o'chirish", callback_data="adm_del_word")],
        [InlineKeyboardButton(text="📢 Kanal qo'shish", callback_data="adm_add_ch"), InlineKeyboardButton(text="❌ Kanal o'chirish", callback_data="adm_del_ch")]
    ]
    if is_owner(uid):
        rows.append([InlineKeyboardButton(text="👤 Admin qo'shish", callback_data="adm_add_adm"), InlineKeyboardButton(text="🗑 Admin o'chirish", callback_data="adm_del_adm")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

def attach_userbot_handlers(client: Client, owner_id: int):
    @client.on_message(filters.me & filters.text & filters.group)
    async def on_group_cmd(c: Client, m):

        text, chat_id, key = m.text.strip(), m.chat.id, (owner_id, m.chat.id)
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
            approved = load_db().get("approved_words", [])
            custom_msg = ""
            if is_r:
                if not approved:
                    await m.edit("⚠️ Tasdiqlangan so'zlar yo'q!")
                    await asyncio.sleep(2)
                    try:
                        await m.delete()
                    except Exception:
                        pass
                    return
                parts = text.split(maxsplit=1)
                if len(parts) > 1:
                    typed = parts[1].strip()
                    if typed in approved:
                        custom_msg = typed
                    else:
                        await m.edit("⚠️ Bu so'z tasdiqlanmagan! Botda **✍️ So'z taklif qilish** orqali yuboring.")
                        await asyncio.sleep(3)
                        try:
                            await m.delete()
                        except Exception:
                            pass
                        return
                else:
                    custom_msg = random.choice(approved)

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
                await c.send_message(chat_id, f"❌ Xatolik: {e}")
                return

            for u in members:
                if not tag_tasks.get(key):
                    break
                if u.username:
                    mention = f"@{u.username}"
                else:
                    name = u.first_name or "Foydalanuvchi"
                    mention = f"[{name}](tg://user?id={u.id})"

                msg_text = f"{mention} — {custom_msg}" if is_r else mention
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
    client = Client(name=f"user_{user_id}", api_id=API_ID, api_hash=API_HASH, session_string=session_str, in_memory=True)
    attach_userbot_handlers(client, user_id)
    await client.start()
    active_clients[user_id] = client
dp.message.filter(F.chat.type == "private")
dp.callback_query.filter(F.message.chat.type == "private")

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
    status = "✅ Ulangan" if uid in active_clients or str(uid) in db["sessions"] else "❌ Ulanmagan"
    await m.answer(f"👋 **UTag botiga xush kelibsiz!**\n\n📡 Akkaunt holati: **{status}**", parse_mode="Markdown", reply_markup=main_kb(uid))

@dp.callback_query(F.data == "check_sub")
async def cb_check_sub(call: types.CallbackQuery):
    uid = call.from_user.id
    if await check_sub(uid):
        await call.message.delete()
        await call.message.answer("✅ Obuna tasdiqlandi!", reply_markup=main_kb(uid))
    else:
        await call.answer("❌ Hali obuna bo'lmadingiz!", show_alert=True)

@dp.message(F.text == "📱 Akkauntlarim")
async def btn_my_accounts(m: types.Message, state: FSMContext):
    await state.clear()
    uid = m.from_user.id
    if not await check_sub(uid):
        await m.answer("❗️ Avval kanallarga obuna bo'ling:", reply_markup=sub_kb())
        return

    db = load_db()
    is_connected = uid in active_clients or str(uid) in db["sessions"]
    acc_info = "❌ Ulanmagan"

    if uid in active_clients:
        try:
            me = await active_clients[uid].get_me()
            uname = f"@{me.username}" if me.username else "username yo'q"
            phone = f"+{me.phone_number}" if me.phone_number else ""
            acc_info = f"✅ **{me.first_name}** ({uname}) `{phone}`"
        except Exception:
            acc_info = "✅ Ulangan (faol)"
    elif str(uid) in db["sessions"]:
        acc_info = "⏳ Bazada saqlangan"

    rows = []
    if is_connected:
        rows.append([InlineKeyboardButton(text="🔄 Akkauntni almashtirish", callback_data="acc_connect")])
        rows.append([InlineKeyboardButton(text="🔌 Akkauntni uzish", callback_data="acc_disconnect")])
    else:
        rows.append([InlineKeyboardButton(text="➕ Akkaunt ulash", callback_data="acc_connect")])

    await m.answer(
        f"📱 **Akkauntlarim bo'limi**\n\n"
        f"👤 Joriy akkaunt: {acc_info}\n\n"
        f"Quyidagi tugmalar orqali akkauntingizni ulashingiz yoki uzishingiz mumkin:",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows)
    )

@dp.callback_query(F.data == "acc_connect")
async def cb_acc_connect(call: types.CallbackQuery, state: FSMContext):
    if not await check_sub(call.from_user.id):
        await call.answer("Avval kanallarga obuna bo'ling!", show_alert=True)
        return
    await state.set_state(BotState.waiting_phone)
    await call.message.answer("📞 Telefon raqamingizni yuboring (masalan: `901234567`):", parse_mode="Markdown")
    await call.answer()

@dp.callback_query(F.data == "acc_disconnect")
async def cb_acc_disconnect(call: types.CallbackQuery):
    uid = call.from_user.id
    db = load_db()
    if str(uid) in db["sessions"]:
        db["sessions"].pop(str(uid), None)
        save_db(db)
    if uid in active_clients:
        try:
            await active_clients[uid].stop()
        except Exception:
            pass
        active_clients.pop(uid, None)
    await call.message.edit_text("🔌 **Akkauntingiz muvaffaqiyatli uzildi!**\n\nYana ulash uchun **📱 Akkauntlarim** tugmasini bosing.", parse_mode="Markdown")
    await call.answer()


def admin_inline_kb(uid: int):
    rows = [
        [InlineKeyboardButton(text="📊 Statistika", callback_data="adm_stats"), InlineKeyboardButton(text="✉️ Xabar yuborish", callback_data="adm_cast")],
        [InlineKeyboardButton(text="➕ So'z qo'shish", callback_data="adm_add_word"), InlineKeyboardButton(text="🗑 So'z o'chirish", callback_data="adm_del_word")],
        [InlineKeyboardButton(text="📢 Kanal qo'shish", callback_data="adm_add_ch"), InlineKeyboardButton(text="❌ Kanal o'chirish", callback_data="adm_del_ch")]
    ]
    if is_owner(uid):
        rows.append([InlineKeyboardButton(text="👤 Admin qo'shish", callback_data="adm_add_adm"), InlineKeyboardButton(text="🗑 Admin o'chirish", callback_data="adm_del_adm")])
    return InlineKeyboardMarkup(inline_keyboard=rows)
@dp.message(F.text == "✍️ So'z taklif qilish")
async def btn_suggest_word(m: types.Message, state: FSMContext):
    uid = m.from_user.id
    if not await check_sub(uid):
        await m.answer("❗️ Avval kanallarga obuna bo'ling:", reply_markup=sub_kb())
        return
    await state.set_state(BotState.waiting_suggest_word)
    await m.answer("✍️ `.r` buyrug'ida ishlatiladigan chaqiruv so'zini yozib yuboring (admin tasdiqlagach bazaga qo'shiladi):", parse_mode="Markdown")

@dp.message(BotState.waiting_suggest_word)
async def process_suggest_word(m: types.Message, state: FSMContext):
    if not m.text:
        return
    word, uid = m.text.strip(), m.from_user.id
    await state.clear()
    db = load_db()
    if is_admin(uid):
        if word not in db["approved_words"]:
            db["approved_words"].append(word)
            save_db(db)
        await m.answer(f"✅ Tasdiqlandi va `.r` bazasiga qo'shildi:\n`{word}`", parse_mode="Markdown", reply_markup=main_kb(uid))
        return
    req_id = str(random.randint(100000, 999999))
    db["pending_words"][req_id] = {"user_id": uid, "word": word}
    save_db(db)
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="✅ Tasdiqlash", callback_data=f"appw_{req_id}"), InlineKeyboardButton(text="❌ Rad etish", callback_data=f"rejw_{req_id}")]])
    all_admins = set(OWNERS + db["admins"])
    sender_tag = f"@{m.from_user.username}" if m.from_user.username else m.from_user.full_name
    for adm in all_admins:
        try:
            await bot.send_message(
                adm,
                f"📩 **Yangi so'z taklifi (.r uchun):**\n👤 {sender_tag} (`{uid}`)\n💬 **{word}**",
                parse_mode="Markdown",
                reply_markup=kb
            )
        except Exception:
            pass
    await m.answer("⏳ So'zingiz adminlarga yuborildi! Tasdiqlangach `.r` buyrug'iga qo'shiladi.", parse_mode="Markdown", reply_markup=main_kb(uid))

@dp.callback_query(F.data.startswith("appw_"))
async def cb_approve_word(call: types.CallbackQuery):
    if not is_admin(call.from_user.id):
        return
    req_id = call.data.split("_")[1]
    db = load_db()
    item = db["pending_words"].pop(req_id, None)
    if not item:
        await call.answer("Bu so'z allaqachon ko'rib chiqilgan!", show_alert=True)
        return
    if item["word"] not in db["approved_words"]:
        db["approved_words"].append(item["word"])
    save_db(db)
    await call.message.edit_text(f"✅ **Tasdiqlandi:** `{item['word']}`", parse_mode="Markdown")
    try:
        await bot.send_message(item["user_id"], f"🎉 Taklif qilgan so'zingiz tasdiqlandi va `.r` bazasiga qo'shildi:\n`{item['word']}`", parse_mode="Markdown")
    except Exception:
        pass

@dp.callback_query(F.data.startswith("rejw_"))
async def cb_reject_word(call: types.CallbackQuery):
    if not is_admin(call.from_user.id):
        return
    req_id = call.data.split("_")[1]
    db = load_db()
    item = db["pending_words"].pop(req_id, None)
    save_db(db)
    if item:
        await call.message.edit_text(f"❌ **Rad etildi:** `{item['word']}`", parse_mode="Markdown")
        try:
            await bot.send_message(item["user_id"], f"❌ Taklif qilgan so'zingiz admin tomonidan rad etildi:\n`{item['word']}`", parse_mode="Markdown")
        except Exception:
            pass
    else:
        await call.answer("Allaqachon ko'rib chiqilgan!", show_alert=True)

@dp.message(F.text == "📋 Tasdiqlangan so'zlar")
async def btn_list_words(m: types.Message):
    words = load_db().get("approved_words", [])
    txt = "📋 **Tasdiqlangan so'zlar (.r uchun):**\n\n" + ("\n".join([f"{i+1}. `{w}`" for i, w in enumerate(words)]) if words else "Yo'q")
    await m.answer(txt, parse_mode="Markdown")

@dp.message(F.text == "⚙️ Admin Panel")
async def btn_admin_panel(m: types.Message, state: FSMContext):
    if is_admin(m.from_user.id):
        await state.clear()
        await m.answer("⚙️ **Admin boshqaruv paneli:**", parse_mode="Markdown", reply_markup=admin_inline_kb(m.from_user.id))

@dp.callback_query(F.data == "adm_add_word")
async def cb_adm_add_word(call: types.CallbackQuery, state: FSMContext):
    if is_admin(call.from_user.id):
        await state.set_state(BotState.waiting_admin_word)
        await call.message.answer("✍️ Yangi so'z yozing:")

@dp.message(BotState.waiting_admin_word)
async def process_adm_word(m: types.Message, state: FSMContext):
    if is_admin(m.from_user.id) and m.text:
        word = m.text.strip()
        db = load_db()
        if word not in db["approved_words"]:
            db["approved_words"].append(word)
            save_db(db)
        await state.clear()
        await m.answer(f"✅ Qo'shildi: `{word}`", parse_mode="Markdown")

@dp.callback_query(F.data == "adm_del_word")
async def cb_adm_del_word(call: types.CallbackQuery):
    if not is_admin(call.from_user.id):
        return
    words = load_db().get("approved_words", [])
    if not words:
        await call.answer("Bo'sh!", show_alert=True)
        return
    rows = [[InlineKeyboardButton(text=f"❌ {w[:30]}", callback_data=f"rmw_{i}")] for i, w in enumerate(words)]
    await call.message.answer("🗑 O'chirish:", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))

@dp.callback_query(F.data.startswith("rmw_"))
async def cb_rm_word(call: types.CallbackQuery):
    if not is_admin(call.from_user.id):
        return
    idx = int(call.data.split("_")[1])
    db = load_db()
    if 0 <= idx < len(db["approved_words"]):
        removed = db["approved_words"].pop(idx)
        save_db(db)
        await call.message.edit_text(f"🗑 O'chirildi: `{removed}`", parse_mode="Markdown")

@dp.callback_query(F.data == "adm_stats")
async def cb_stats(call: types.CallbackQuery):
    if is_admin(call.from_user.id):
        db = load_db()
        await call.answer(f"👥 Jami: {len(db['users'])} ta\n📱 Ulangan: {len(active_clients)} ta\n💬 So'zlar: {len(db['approved_words'])} ta", show_alert=True)

@dp.callback_query(F.data == "adm_cast")
async def cb_cast(call: types.CallbackQuery, state: FSMContext):
    if is_admin(call.from_user.id):
        await state.set_state(BotState.waiting_broadcast)
        await call.message.answer("✉️ Xabar yuboring:")

@dp.message(BotState.waiting_broadcast)
async def process_cast(m: types.Message, state: FSMContext):
    if not is_admin(m.from_user.id):
        return
    await state.clear()
    sent, fail = 0, 0
    msg = await m.answer("⏳ Yuborilmoqda...")
    for u in load_db()["users"]:
        try:
            await m.copy_to(u)
            sent += 1
        except Exception:
            fail += 1
        await asyncio.sleep(0.05)
    await msg.edit_text(f"✅ Yetdi: {sent} ta\n🔴 Blok: {fail} ta")

@dp.callback_query(F.data == "adm_add_ch")
async def cb_add_ch(call: types.CallbackQuery, state: FSMContext):
    if is_admin(call.from_user.id):
        await state.set_state(BotState.waiting_add_ch)
        await call.message.answer("📢 Kanal @username yoki ID yuboring:")

@dp.message(BotState.waiting_add_ch)
async def process_add_ch(m: types.Message, state: FSMContext):
    if not is_admin(m.from_user.id):
        return
    try:
        chat = await bot.get_chat(m.text.strip())
        link = chat.invite_link or (f"https://t.me{chat.username}" if chat.username else await bot.export_chat_invite_link(chat.id))
        db = load_db()
        db["channels"] = [c for c in db["channels"] if c["id"] != chat.id]
        db["channels"].append({"id": chat.id, "title": chat.title, "link": link})
        save_db(db)
        await state.clear()
        await m.answer(f"✅ **{chat.title}** qo'shildi!", parse_mode="Markdown")
    except Exception as e:
        await m.answer(f"❌ Xatolik:\n{e}")

@dp.callback_query(F.data == "adm_del_ch")
async def cb_del_ch(call: types.CallbackQuery):
    if not is_admin(call.from_user.id):
        return
    chs = load_db()["channels"]
    if not chs:
        await call.answer("Kanallar yo'q!", show_alert=True)
        return
    rows = [[InlineKeyboardButton(text=f"❌ {c['title']}", callback_data=f"rmch_{c['id']}")] for c in chs]
    await call.message.answer("🗑 O'chirish:", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))

@dp.callback_query(F.data.startswith("rmch_"))
async def cb_rm_ch(call: types.CallbackQuery):
    if is_admin(call.from_user.id):
        cid = int(call.data.split("_")[1])
        db = load_db()
        db["channels"] = [c for c in db["channels"] if c["id"] != cid]
        save_db(db)
        await call.message.edit_text("✅ O'chirildi!")

@dp.callback_query(F.data == "adm_add_adm")
async def cb_add_adm(call: types.CallbackQuery, state: FSMContext):
    if is_owner(call.from_user.id):
        await state.set_state(BotState.waiting_add_adm)
        await call.message.answer("👤 Yangi admin ID raqamini yuboring:")

@dp.message(BotState.waiting_add_adm)
async def process_add_adm(m: types.Message, state: FSMContext):
    if is_owner(m.from_user.id) and m.text and m.text.strip().isdigit():
        nid = int(m.text.strip())
        db = load_db()
        if nid not in db["admins"] and not is_owner(nid):
            db["admins"].append(nid)
            save_db(db)
        await state.clear()
        await m.answer(f"✅ `{nid}` admin qilindi!", parse_mode="Markdown")

@dp.callback_query(F.data == "adm_del_adm")
async def cb_del_adm(call: types.CallbackQuery):
    if not is_owner(call.from_user.id):
        return
    adms = load_db()["admins"]
    if not adms:
        await call.answer("Adminlar yo'q!", show_alert=True)
        return
    rows = [[InlineKeyboardButton(text=f"❌ {a}", callback_data=f"rmadm_{a}")] for a in adms]
    await call.message.answer("🗑 O'chirish:", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))

@dp.callback_query(F.data.startswith("rmadm_"))
async def cb_rm_adm(call: types.CallbackQuery):
    if is_owner(call.from_user.id):
        aid = int(call.data.split("_")[1])
        db = load_db()
        if aid in db["admins"]:
            db["admins"].remove(aid)
            save_db(db)
        await call.message.edit_text(f"🗑 `{aid}` o'chirildi!", parse_mode="Markdown")

@dp.message(F.text == "ℹ️ Qo'llanma")
async def cmd_help(m: types.Message):
    await m.answer(
        "📖 **Qo'llanma:**\n\n"
        "• `.u` — oddiy chaqiruv (`@username` orqali, bo'lmasa niki bilan)\n"
        "• `.r` — tasdiqlangan so'zlar bilan chaqiruv\n"
        "• `.su` — to'xtatish\n"
        "• **📱 Akkauntlarim** — akkauntni ulash yoki uzish\n"
        "• **✍️ So'z taklif qilish** — `.r` uchun yangi so'zni adminga yuborish",
        parse_mode="Markdown"
    )

@dp.message(BotState.waiting_phone)
async def process_phone(m: types.Message, state: FSMContext):
    digits = "".join(ch for ch in m.text if ch.isdigit())
    if len(digits) == 9:
        digits = "998" + digits
    phone, uid = "+" + digits, m.from_user.id
    wait_msg = await m.answer(f"⏳ {phone} raqamiga kod yuborilmoqda...")
    try:
        client = Client(name=f"temp_{uid}", api_id=API_ID, api_hash=API_HASH, in_memory=True)
        await client.connect()
        sent = await client.send_code(phone)
        temp_auth[uid] = {"client": client, "phone": phone, "hash": sent.phone_code_hash}
        await state.set_state(BotState.waiting_code)
        await wait_msg.edit_text("📩 Kelgan 5 xonali kodni **orasiga bo'sh joy qo'yib** yuboring (masalan: `1 2 3 4 5`):", parse_mode="Markdown")
    except Exception as e:
        await wait_msg.edit_text(f"❌ Xatolik:\n{e}")
        await state.clear()

@dp.message(BotState.waiting_code)
async def process_code(m: types.Message, state: FSMContext):
    uid, data = m.from_user.id, temp_auth.get(m.from_user.id)
    if not data:
        await state.clear()
        return
    code = "".join(ch for ch in m.text if ch.isdigit())
    client: Client = data["client"]
    try:
        await client.sign_in(data["phone"], data["hash"], code)
        s_str = await client.export_session_string()
        await client.disconnect()
        db = load_db()
        db["sessions"][str(uid)] = s_str
        save_db(db)
        await start_userbot(uid, s_str)
        temp_auth.pop(uid, None)
        await state.clear()
        await m.answer("✅ **Akkauntingiz ulandi!**", parse_mode="Markdown", reply_markup=main_kb(uid))
    except SessionPasswordNeeded:
        await state.set_state(BotState.waiting_2fa)
        await m.answer("🔐 2FA parolingizni yuboring:")
    except PhoneCodeInvalid:
        await m.answer("❌ Kod noto'g'ri! Qaytadan yuboring:")
    except Exception as e:
        await m.answer(f"❌ Xatolik:\n{e}")
        await state.clear()

@dp.message(BotState.waiting_2fa)
async def process_2fa(m: types.Message, state: FSMContext):
    uid, data = m.from_user.id, temp_auth.get(m.from_user.id)
    if not data:
        await state.clear()
        return
    client: Client = data["client"]
    try:
        await client.check_password(m.text.strip())
        s_str = await client.export_session_string()
        await client.disconnect()
        db = load_db()
        db["sessions"][str(uid)] = s_str
        save_db(db)
        await start_userbot(uid, s_str)
        temp_auth.pop(uid, None)
        await state.clear()
        await m.answer("✅ **Akkauntingiz ulandi!**", parse_mode="Markdown", reply_markup=main_kb(uid))
    except PasswordHashInvalid:
        await m.answer("❌ 2FA parol noto'g'ri! Qaytadan yuboring:")
    except Exception as e:
        await m.answer(f"❌ Xatolik:\n{e}")
        await state.clear()

async def handle_ping(request):
    return web.Response(text="UTag Bot is running!")

async def start_web_server():
    app = web.Application()
    app.router.add_get("/", handle_ping)
    runner = web.AppRunner(app)
    await runner.setup()
    port = int(os.environ.get("PORT", 10000))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()

async def main():
    await start_web_server()
    print("WEB_SERVER_OK", flush=True)
    db = load_db()
    for uid_str, s_str in db.get("sessions", {}).items():
        try:
            await start_userbot(int(uid_str), s_str)
            print(f"USERBOT_OK_{uid_str}", flush=True)
        except Exception as e:
            print(f"SESSION_ERR_{uid_str}: {e}", flush=True)
    try:
        await bot.delete_webhook(drop_pending_updates=True)
        print("POLLING_STARTING", flush=True)
        await dp.start_polling(bot, handle_signals=False)
    except Exception as e:
        print(f"POLLING_ERR: {e}", flush=True)

if __name__ == "__main__":
    loop = asyncio.get_event_loop()
    loop.run_until_complete(main())


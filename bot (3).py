vip INTEGER DEFAULT 0,
join_date TEXT,
total_otp INTEGER DEFAULT 0

# ================= IMPORT =================
import asyncio, sqlite3, re, time, threading
from aiogram import Bot, Dispatcher, types
from aiogram.types import *
from aiogram.utils import executor
from flask import Flask

lock = threading.Lock()

# ================= CONFIG =================
TOKEN = "8680592014:AAG6tm0hbsTyK25ImMCVF3WzlqwK5WsAlAA"
ADMIN_IDS = [8220833598]

FORCE_GROUP = "@otpmsihot"
FORCE_GROUP_LINK = "https://t.me/otpmsihot"
OTP_GROUP_LINK = "https://t.me/uxlinks223"
SUPPORT_LINK = "https://t.me/fbidbuyer34"

PRICE_PER_NUMBER = 0.2

bot = Bot(token=TOKEN)
dp = Dispatcher(bot)
app = Flask(__name__)

# ================= DATABASE =================
conn = sqlite3.connect("elite.db", check_same_thread=False, isolation_level=None)
cur = conn.cursor()

cur.executescript("""
CREATE TABLE IF NOT EXISTS users(
user_id INTEGER PRIMARY KEY,
balance REAL DEFAULT 0,

);

CREATE TABLE IF NOT EXISTS numbers(
id INTEGER PRIMARY KEY AUTOINCREMENT,
country TEXT,
service TEXT,
number TEXT,
used INTEGER DEFAULT 0,
expire INTEGER,
user_id INTEGER
);

CREATE TABLE IF NOT EXISTS otp_logs(user_id INTEGER,number TEXT,otp TEXT,time INTEGER);
CREATE TABLE IF NOT EXISTS withdraw(user_id INTEGER,amount REAL,method TEXT,status TEXT);
""")

# ================= GLOBAL =================
USER_SESSION = {}
WITHDRAW_MODE = {}
LAST = {}
OTP_CACHE = {}
ADMIN_MODE = {}

# ================= FORCE JOIN =================
async def check_join(user_id):
    try:
        member = await bot.get_chat_member(FORCE_GROUP, user_id)
        return member.status in ["member","administrator","creator"]
    except Exception as e:
        print("Join error:", e)
        return False

# ================= MENU =================
def menu(uid=None):
    kb = ReplyKeyboardMarkup(resize_keyboard=True)
    kb.add("📱 Get Number","💰 Balance")
    kb.add("💸 Withdraw","📊 Status")
    kb.add("🎁 Method","📞 Support")

    if uid in ADMIN_IDS:
        kb.add("⚙️ Admin Panel")

    return kb

# ================= CLEANER =================
async def cleaner():
    while True:
        with lock:
            cur.execute("DELETE FROM numbers WHERE expire < ?", (int(time.time()),))
        await asyncio.sleep(120)

# ================= START =================
@dp.message_handler(commands=['start'])
async def start(msg: types.Message):
    uid = msg.from_user.id

    if not await check_join(uid):
        kb = InlineKeyboardMarkup().add(
            InlineKeyboardButton("Join Group", url=FORCE_GROUP_LINK)
        )
        return await msg.answer("❌ Join group first", reply_markup=kb)

    user = cur.execute("SELECT * FROM users WHERE user_id=?", (uid,)).fetchone()
    if not user:
        with lock:
            cur.execute("INSERT INTO users(user_id,balance,join_date) VALUES(?,?,?)",
                        (uid,1.0,time.ctime()))
        await msg.answer("🎁 Bonus 1$")

    await msg.answer("🔥 ELITE OTP BOT", reply_markup=menu(uid))

# ================= GET COUNTRY =================
@dp.message_handler(lambda m: m.text=="📱 Get Number")
async def country(msg: types.Message):
    data = cur.execute("SELECT country,COUNT(*) FROM numbers WHERE used=0 GROUP BY country").fetchall()
    kb = InlineKeyboardMarkup()

    if not data:
        return await msg.answer("❌ No numbers available")

    for c,count in data:
        kb.add(InlineKeyboardButton(f"{c} ({count})", callback_data=f"c_{c}"))

    await msg.answer("🌍 Select Country", reply_markup=kb)

# ================= FETCH =================
def fetch(country, uid):
    with lock:
        bal = cur.execute("SELECT balance FROM users WHERE user_id=?", (uid,)).fetchone()
        if not bal or bal[0] < PRICE_PER_NUMBER:
            return []

        rows = cur.execute("SELECT id, number FROM numbers WHERE country=? AND used=0 LIMIT 6",(country,)).fetchall()
        if not rows:
            return []

        ids = [r[0] for r in rows]
        nums = [r[1] for r in rows]

        cur.executemany(
            "UPDATE numbers SET used=1,user_id=?,expire=? WHERE id=?",
            [(uid,int(time.time()+1800),i) for i in ids]
        )

        # balance deduct
        cur.execute("UPDATE users SET balance = balance - ? WHERE user_id=?", (PRICE_PER_NUMBER, uid))

    return nums

# ================= SEND NUMBER =================
@dp.callback_query_handler(lambda c: c.data.startswith("c_"))
async def send(call: types.CallbackQuery):
    uid = call.from_user.id
    country = call.data.split("_")[1]

    nums = fetch(country, uid)
    USER_SESSION[uid] = nums

    if not nums:
        return await call.message.answer("❌ No numbers / Not enough balance")

    for n in nums:
        OTP_CACHE[n] = uid

    text = f"📍 {country} Numbers Assigned:\n\n"
    for n in nums:
        text += f"Number : {n}\n"

    text += "\n⏳ Waiting for OTP..."

    kb = InlineKeyboardMarkup()
    for n in nums:
        kb.add(InlineKeyboardButton(f"📋 {n}", callback_data=f"copy_{n}"))

    kb.row(
        InlineKeyboardButton("🌍 Change Country", callback_data="back_country"),
        InlineKeyboardButton("📥 View OTP", url=OTP_GROUP_LINK)
    )
    kb.add(InlineKeyboardButton("🔄 Change Numbers", callback_data=f"r_{country}"))

    await call.message.answer(text, reply_markup=kb)

# ================= COPY =================
@dp.callback_query_handler(lambda c: c.data.startswith("copy_"))
async def copy_number(call: types.CallbackQuery):
    num = call.data.split("_")[1]
    await call.answer("Copied ✅")
    await call.message.answer(f"`{num}`", parse_mode="Markdown")

# ================= BACK =================
@dp.callback_query_handler(lambda c: c.data=="back_country")
async def back_country(call: types.CallbackQuery):
    data = cur.execute("SELECT country,COUNT(*) FROM numbers WHERE used=0 GROUP BY country").fetchall()
    kb = InlineKeyboardMarkup()

    for c,count in data:
        kb.add(InlineKeyboardButton(f"{c} ({count})", callback_data=f"c_{c}"))

    await call.message.answer("🌍 Select Country", reply_markup=kb)

# ================= REFRESH =================
@dp.callback_query_handler(lambda c: c.data.startswith("r_"))
async def refresh(call: types.CallbackQuery):
    uid = call.from_user.id
    country = call.data.split("_")[1]

    nums = fetch(country, uid)
    USER_SESSION[uid] = nums

    if not nums:
        return await call.message.answer("❌ No new numbers")

    for n in nums:
        OTP_CACHE[n] = uid

    text = "🔄 Refreshed:\n\n"
    for n in nums:
        text += f"`{n}`\n"

    await call.message.answer(text, parse_mode="Markdown")

# ================= BALANCE =================
@dp.message_handler(lambda m: m.text=="💰 Balance")
async def balance(msg: types.Message):
    data = cur.execute("SELECT balance FROM users WHERE user_id=?", (msg.from_user.id,)).fetchone()
    if not data:
        return await msg.answer("❌ User not found")
    await msg.answer(f"💰 {data[0]}$")

# ================= WITHDRAW =================
@dp.message_handler(lambda m: m.text=="💸 Withdraw")
async def withdraw(msg: types.Message):
    WITHDRAW_MODE[msg.from_user.id] = True
    await msg.answer("Send: amount method")

@dp.message_handler(lambda m: m.from_user.id in WITHDRAW_MODE)
async def handle_withdraw(msg: types.Message):
    try:
        amount, method = msg.text.split()
        with lock:
            cur.execute(
                "INSERT INTO withdraw(user_id,amount,method,status) VALUES(?,?,?,?)",
                (msg.from_user.id, float(amount), method, "pending")
            )
        WITHDRAW_MODE.pop(msg.from_user.id)
        await msg.answer("✅ Withdraw request sent")
    except:
        await msg.answer("❌ Format: amount method")

# ================= ADMIN PANEL =================
@dp.message_handler(lambda m: m.text=="⚙️ Admin Panel")
async def admin_panel(msg: types.Message):
    if msg.from_user.id not in ADMIN_IDS:
        return

    kb = ReplyKeyboardMarkup(resize_keyboard=True)
    kb.add("➕ Add Balance","➖ Deduct Balance")
    kb.add("📋 Users","💸 Withdraw List")
    kb.add("🔙 Back")

    await msg.answer("⚙️ Admin Panel", reply_markup=kb)

# ================= OTP =================
@dp.message_handler()
async def main_handler(msg: types.Message):
    otp = re.findall(r"\d{4,6}", msg.text)
    if not otp:
        return

    code = otp[0]

    for num, uid in OTP_CACHE.items():
        if num[-4:] in msg.text:
            cur.execute("INSERT INTO otp_logs VALUES(?,?,?,?)",
                        (uid, num, code, int(time.time())))
            cur.execute("UPDATE users SET total_otp = total_otp + 1 WHERE user_id=?", (uid,))
            await bot.send_message(uid,f"✅ OTP: {code}")
            break

 # ================= RUN =================
async def on_startup(dp):
    asyncio.create_task(cleaner())

def run_web():
    app.run(host="0.0.0.0", port=8080)

if name == "main":
    threading.Thread(target=run_web).start()
    executor.start_polling(dp, on_startup=on_startup, skip_updates=True)
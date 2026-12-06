# -*- coding: utf-8 -*-
"""
Единый файл бота. При первом запуске сам установит зависимости.
Запуск:  python bot.py
"""

# ---------- АВТОУСТАНОВКА ЗАВИСИМОСТЕЙ ----------
import subprocess, sys, importlib

def _ensure(pkg, import_name=None):
    name = import_name or pkg
    try:
        importlib.import_module(name)
    except ImportError:
        print(f"[setup] Устанавливаю {pkg} ...")
        subprocess.check_call([sys.executable, "-m", "pip", "install", "--quiet", pkg])

_ensure("aiogram>=3.4", "aiogram")
_ensure("aiohttp>=3.9", "aiohttp")

# ---------- ИМПОРТЫ ----------
import asyncio
import logging
import os
import sqlite3
from datetime import datetime, timezone, timedelta

from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import CommandStart, Command
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.enums import ChatType
from aiohttp import web, ClientSession

# ---------- КОНФИГ (значения по умолчанию — можно менять тут) ----------
BOT_TOKEN       = os.getenv("BOT_TOKEN", "ВСТАВЬ_СЮДА_НОВЫЙ_ТОКЕН")
MOD_GROUP_ID    = int(os.getenv("MOD_GROUP_ID", "-5437265461"))
CHANNEL_ID      = os.getenv("CHANNEL_ID", "@Novaleagueee")
ADMIN_PASSWORD  = os.getenv("ADMIN_PASSWORD", "Nova2025")
PORT            = int(os.getenv("PORT", "8080"))
KEEP_ALIVE_URL  = os.getenv("KEEP_ALIVE_URL", "")
DB_PATH         = os.getenv("DB_PATH", "bot.db")

MSK = timezone(timedelta(hours=3))

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

# ---------- БАЗА ----------
def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""CREATE TABLE IF NOT EXISTS applications (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER, username TEXT, club TEXT,
        status TEXT DEFAULT 'pending', created_at TEXT)""")
    c.execute("""CREATE TABLE IF NOT EXISTS signups (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        creator_id INTEGER, club1 TEXT, club2 TEXT,
        vip TEXT, time TEXT, status TEXT DEFAULT 'pending', created_at TEXT)""")
    conn.commit(); conn.close()

def save_application(user_id, username, club):
    conn = sqlite3.connect(DB_PATH); c = conn.cursor()
    c.execute("INSERT INTO applications (user_id, username, club, status, created_at) VALUES (?,?,?,'pending',?)",
              (user_id, username, club, datetime.now(MSK).isoformat()))
    i = c.lastrowid; conn.commit(); conn.close(); return i

def get_application(i):
    conn = sqlite3.connect(DB_PATH); c = conn.cursor()
    c.execute("SELECT user_id, username, club, status FROM applications WHERE id=?", (i,))
    r = c.fetchone(); conn.close(); return r

def update_application(i, s):
    conn = sqlite3.connect(DB_PATH); c = conn.cursor()
    c.execute("UPDATE applications SET status=? WHERE id=?", (s, i))
    conn.commit(); conn.close()

def save_signup(cid, c1, c2, vip, t):
    conn = sqlite3.connect(DB_PATH); c = conn.cursor()
    c.execute("INSERT INTO signups (creator_id, club1, club2, vip, time, status, created_at) VALUES (?,?,?,?,?,'pending',?)",
              (cid, c1, c2, vip, t, datetime.now(MSK).isoformat()))
    i = c.lastrowid; conn.commit(); conn.close(); return i

def get_signup(i):
    conn = sqlite3.connect(DB_PATH); c = conn.cursor()
    c.execute("SELECT creator_id, club1, club2, vip, time, status FROM signups WHERE id=?", (i,))
    r = c.fetchone(); conn.close(); return r

def update_signup(i, s):
    conn = sqlite3.connect(DB_PATH); c = conn.cursor()
    c.execute("UPDATE signups SET status=? WHERE id=?", (s, i))
    conn.commit(); conn.close()

# ---------- FSM ----------
class SignupStates(StatesGroup):
    password = State(); club1 = State(); club2 = State(); vip = State(); time = State()

class RegStates(StatesGroup):
    club = State()

class SupportStates(StatesGroup):
    message = State()

# ---------- МЕНЮ ----------
def main_menu():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🎫 Отписи", callback_data="signup")],
        [InlineKeyboardButton(text="📝 Регистрация", callback_data="register")],
        [InlineKeyboardButton(text="🛠 Техподдержка", callback_data="support")],
    ])

def cancel_menu():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="❌ Отмена", callback_data="cancel_to_main")]])

def preview_menu(send_cb, restart_cb):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Отправить", callback_data=send_cb)],
        [InlineKeyboardButton(text="🔄 Начать заново", callback_data=restart_cb)],
        [InlineKeyboardButton(text="❌ Отмена", callback_data="cancel_to_main")]])

def format_signup_post(c1, c2, vip, t):
    return (f"<b>{c1} 🆚 {c2}</b>\n\n"
            f"<b>👑 VIP команды {vip}</b>\n\n"
            f"<b>Отпись до {t} 🕢</b>\n"
            f"<b>Отпись под пост ⬇️</b>")

# ---------- КОМАНДЫ ----------
@dp.message(CommandStart(), F.chat.type == ChatType.PRIVATE)
async def cmd_start(message: types.Message, state: FSMContext):
    await state.clear()
    await message.answer("<b>Выберите действие:</b>", parse_mode="HTML", reply_markup=main_menu())

@dp.message(Command("cancel"))
async def cmd_cancel(message: types.Message, state: FSMContext):
    await state.clear()
    await message.answer("<b>Действие отменено.</b>", parse_mode="HTML", reply_markup=main_menu())

@dp.message(Command("id"))
async def cmd_id(message: types.Message):
    await message.answer(f"<b>Chat ID:</b> <code>{message.chat.id}</code>", parse_mode="HTML")

@dp.callback_query(F.data == "cancel_to_main")
async def cb_cancel(call: types.CallbackQuery, state: FSMContext):
    await state.clear()
    await call.message.edit_text("<b>Выберите действие:</b>", parse_mode="HTML", reply_markup=main_menu())

# ---------- ОТПИСИ ----------
@dp.callback_query(F.data == "signup")
async def cb_signup(call: types.CallbackQuery, state: FSMContext):
    await state.clear(); await state.set_state(SignupStates.password)
    await call.message.edit_text("<b>🔐 Введите пароль:</b>", parse_mode="HTML", reply_markup=cancel_menu())

@dp.message(SignupStates.password)
async def signup_password(message: types.Message, state: FSMContext):
    if (message.text or "").strip() == ADMIN_PASSWORD:
        await state.set_state(SignupStates.club1)
        await message.answer("<b>✅ Пароль верный</b>\n\n<b>Введите название клуба 1:</b>",
                             parse_mode="HTML", reply_markup=cancel_menu())
    else:
        await message.answer("<b>❌ Неверный пароль. Попробуйте снова:</b>",
                             parse_mode="HTML", reply_markup=cancel_menu())

@dp.message(SignupStates.club1)
async def signup_club1(message: types.Message, state: FSMContext):
    await state.update_data(club1=message.text); await state.set_state(SignupStates.club2)
    await message.answer("<b>Введите название клуба 2:</b>", parse_mode="HTML", reply_markup=cancel_menu())

@dp.message(SignupStates.club2)
async def signup_club2(message: types.Message, state: FSMContext):
    await state.update_data(club2=message.text); await state.set_state(SignupStates.vip)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⬅️ Слева", callback_data="vip_left"),
         InlineKeyboardButton(text="➡️ Справа", callback_data="vip_right")],
        [InlineKeyboardButton(text="❌ Отмена", callback_data="cancel_to_main")]])
    await message.answer("<b>VIP команды слева или справа?</b>", parse_mode="HTML", reply_markup=kb)

@dp.callback_query(SignupStates.vip, F.data.startswith("vip_"))
async def signup_vip(call: types.CallbackQuery, state: FSMContext):
    vip = "слева" if call.data == "vip_left" else "справа"
    await state.update_data(vip=vip); await state.set_state(SignupStates.time)
    await call.message.edit_text("<b>Введите время отписи (например, 18:30):</b>",
                                 parse_mode="HTML", reply_markup=cancel_menu())

@dp.message(SignupStates.time)
async def signup_time(message: types.Message, state: FSMContext):
    data = await state.get_data()
    await state.update_data(time=message.text)
    preview = format_signup_post(data["club1"], data["club2"], data["vip"], message.text)
    await message.answer(f"<b>Предпросмотр:</b>\n\n{preview}\n\n<b>Отправить заявку?</b>",
                         parse_mode="HTML",
                         reply_markup=preview_menu("signup_send", "signup_restart"))

@dp.callback_query(F.data == "signup_restart")
async def signup_restart(call: types.CallbackQuery, state: FSMContext):
    await state.update_data(club1=None, club2=None, vip=None, time=None)
    await state.set_state(SignupStates.club1)
    await call.message.edit_text("<b>🔄 Начинаем заново.</b>\n\n<b>Введите название клуба 1:</b>",
                                 parse_mode="HTML", reply_markup=cancel_menu())

@dp.callback_query(F.data == "signup_send")
async def signup_send(call: types.CallbackQuery, state: FSMContext):
    d = await state.get_data()
    c1, c2, vip, t = d.get("club1"), d.get("club2"), d.get("vip"), d.get("time")
    if not all([c1, c2, vip, t]):
        await call.answer("Не все данные заполнены", show_alert=True); return
    post = format_signup_post(c1, c2, vip, t)
    sid = save_signup(call.from_user.id, c1, c2, vip, t)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Принять", callback_data=f"sign_accept_{sid}"),
         InlineKeyboardButton(text="❌ Отказать", callback_data=f"sign_decline_{sid}")]])
    try:
        await bot.send_message(MOD_GROUP_ID, f"<b>🎫 Заявка на отпись #{sid}</b>\n\n{post}",
                               parse_mode="HTML", reply_markup=kb)
    except Exception as e:
        logging.error(f"Ошибка группы: {e}")
        await call.message.edit_text(f"<b>❌ Ошибка:</b> {e}",
                                     parse_mode="HTML", reply_markup=main_menu())
        await state.clear(); return
    await state.clear()
    await call.message.edit_text("<b>✅ Заявка на отпись отправлена модераторам.</b>",
                                 parse_mode="HTML", reply_markup=main_menu())

# ---------- РЕГИСТРАЦИЯ ----------
@dp.callback_query(F.data == "register")
async def cb_register(call: types.CallbackQuery, state: FSMContext):
    await state.clear(); await state.set_state(RegStates.club)
    await call.message.edit_text("<b>Введите название клуба:</b>", parse_mode="HTML", reply_markup=cancel_menu())

@dp.message(RegStates.club)
async def reg_club(message: types.Message, state: FSMContext):
    await state.update_data(club=message.text)
    await message.answer(
        f"<b>Предпросмотр:</b>\n\n<b>Клуб:</b> {message.text}\n\n<b>Отправить заявку?</b>",
        parse_mode="HTML", reply_markup=preview_menu("reg_send", "reg_restart"))

@dp.callback_query(F.data == "reg_restart")
async def reg_restart(call: types.CallbackQuery, state: FSMContext):
    await state.set_state(RegStates.club)
    await call.message.edit_text("<b>🔄 Начинаем заново.</b>\n\n<b>Введите название клуба:</b>",
                                 parse_mode="HTML", reply_markup=cancel_menu())

@dp.callback_query(F.data == "reg_send")
async def reg_send(call: types.CallbackQuery, state: FSMContext):
    d = await state.get_data(); club = d.get("club")
    if not club:
        await call.answer("Клуб не указан", show_alert=True); return
    u = call.from_user
    username = f"@{u.username}" if u.username else u.full_name
    aid = save_application(u.id, username, club)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Принять", callback_data=f"reg_accept_{aid}"),
         InlineKeyboardButton(text="❌ Отказать", callback_data=f"reg_decline_{aid}")]])
    text = f"<b>📝 Заявка на регистрацию #{aid}</b>\n\n<b>Клуб:</b> {club}\n<b>Юзернейм:</b> {username}"
    try:
        await bot.send_message(MOD_GROUP_ID, text, parse_mode="HTML", reply_markup=kb)
    except Exception as e:
        logging.error(f"Ошибка группы: {e}")
        await call.message.edit_text(f"<b>❌ Ошибка:</b> {e}",
                                     parse_mode="HTML", reply_markup=main_menu())
        await state.clear(); return
    await state.clear()
    await call.message.edit_text("<b>✅ Ваша заявка отправлена на рассмотрение администрации, ожидайте ответа.</b>",
                                 parse_mode="HTML", reply_markup=main_menu())

# ---------- ТЕХПОДДЕРЖКА ----------
@dp.callback_query(F.data == "support")
async def cb_support(call: types.CallbackQuery, state: FSMContext):
    await state.clear(); await state.set_state(SupportStates.message)
    await call.message.edit_text("<b>Опишите вашу проблему:</b>", parse_mode="HTML", reply_markup=cancel_menu())

@dp.message(SupportStates.message)
async def support_message(message: types.Message, state: FSMContext):
    u = message.from_user
    username = f"@{u.username}" if u.username else u.full_name
    text = (f"<b>🛠 Техподдержка</b>\n\n<b>От:</b> {username}\n"
            f"<b>ID:</b> <code>{u.id}</code>\n\n<b>Сообщение:</b>\n{message.text}")
    try:
        await bot.send_message(MOD_GROUP_ID, text, parse_mode="HTML")
    except Exception as e:
        logging.error(f"Ошибка: {e}")
        await message.answer(f"<b>❌ Ошибка:</b> {e}", parse_mode="HTML", reply_markup=main_menu())
        await state.clear(); return
    await state.clear()
    await message.answer("<b>✅ Ваше сообщение отправлено в поддержку.</b>",
                         parse_mode="HTML", reply_markup=main_menu())

# ---------- МОДЕРАЦИЯ ----------
@dp.callback_query(F.data.startswith("sign_accept_"), F.message.chat.id == MOD_GROUP_ID)
async def sign_accept(call: types.CallbackQuery):
    sid = int(call.data.replace("sign_accept_", ""))
    row = get_signup(sid)
    if not row: await call.answer("Заявка не найдена", show_alert=True); return
    cid, c1, c2, vip, t, status = row
    if status != "pending": await call.answer("Уже обработана", show_alert=True); return
    post = format_signup_post(c1, c2, vip, t)
    try:
        await bot.send_message(CHANNEL_ID, post, parse_mode="HTML")
    except Exception as e:
        logging.error(f"Публикация: {e}")
        await call.answer(f"Ошибка публикации: {e}", show_alert=True); return
    update_signup(sid, "accepted")
    await call.message.edit_reply_markup(reply_markup=None)
    await call.message.reply(f"<b>✅ Отпись #{sid} опубликована.</b>")
    try:
        await bot.send_message(cid, f"<b>✅ Ваша отпись #{sid} принята и опубликована.</b>", parse_mode="HTML")
    except Exception as e: logging.error(e)
    await call.answer("Опубликовано")

@dp.callback_query(F.data.startswith("sign_decline_"), F.message.chat.id == MOD_GROUP_ID)
async def sign_decline(call: types.CallbackQuery):
    sid = int(call.data.replace("sign_decline_", ""))
    row = get_signup(sid)
    if not row: await call.answer("Заявка не найдена", show_alert=True); return
    cid, c1, c2, vip, t, status = row
    if status != "pending": await call.answer("Уже обработана", show_alert=True); return
    update_signup(sid, "declined")
    await call.message.edit_reply_markup(reply_markup=None)
    await call.message.reply(f"<b>❌ Отпись #{sid} отклонена.</b>")
    try:
        await bot.send_message(cid, f"<b>❌ Ваша отпись #{sid} отклонена.</b>", parse_mode="HTML")
    except Exception as e: logging.error(e)
    await call.answer("Отклонено")

@dp.callback_query(F.data.startswith("reg_accept_"), F.message.chat.id == MOD_GROUP_ID)
async def reg_accept(call: types.CallbackQuery):
    aid = int(call.data.replace("reg_accept_", ""))
    row = get_application(aid)
    if not row: await call.answer("Заявка не найдена", show_alert=True); return
    uid, uname, club, status = row
    if status != "pending": await call.answer("Уже обработана", show_alert=True); return
    update_application(aid, "accepted")
    await call.message.edit_reply_markup(reply_markup=None)
    await call.message.reply(f"<b>✅ Клуб «{club}» принят.</b>")
    try:
        await bot.send_message(uid,
            "<b>✅ Ваш клуб был успешно зарегистрирован. В случае неактива вы будете заменены другим клубом.</b>",
            parse_mode="HTML")
    except Exception as e: logging.error(e)
    await call.answer("Принято")

@dp.callback_query(F.data.startswith("reg_decline_"), F.message.chat.id == MOD_GROUP_ID)
async def reg_decline(call: types.CallbackQuery):
    aid = int(call.data.replace("reg_decline_", ""))
    row = get_application(aid)
    if not row: await call.answer("Заявка не найдена", show_alert=True); return
    uid, uname, club, status = row
    if status != "pending": await call.answer("Уже обработана", show_alert=True); return
    update_application(aid, "declined")
    await call.message.edit_reply_markup(reply_markup=None)
    await call.message.reply(f"<b>❌ Заявка «{club}» отклонена.</b>")
    try:
        await bot.send_message(uid, "<b>❌ В вашей заявке отказано.</b>", parse_mode="HTML")
    except Exception as e: logging.error(e)
    await call.answer("Отклонено")

# ---------- KEEP-ALIVE ----------
async def keep_alive_loop():
    if not KEEP_ALIVE_URL:
        logging.info("KEEP_ALIVE_URL не задан — keep-alive выключен."); return
    while True:
        try:
            async with ClientSession() as s:
                async with s.get(KEEP_ALIVE_URL, timeout=10) as r:
                    logging.info(f"Keep-alive: {r.status}")
        except Exception as e:
            logging.error(f"Keep-alive error: {e}")
        await asyncio.sleep(40)

# ---------- ЗАПУСК ----------
async def main():
    if not BOT_TOKEN or "ВСТАВЬ" in BOT_TOKEN:
        logging.error("BOT_TOKEN не задан! Укажи его в переменной окружения или в коде."); return
    init_db()
    logging.info("База данных инициализирована.")

    app = web.Application()
    app.router.add_get('/', lambda r: web.Response(text="Bot is running"))
    runner = web.AppRunner(app); await runner.setup()
    site = web.TCPSite(runner, '0.0.0.0', PORT); await site.start()
    logging.info(f"Веб-сервер на порту {PORT}")

    asyncio.create_task(keep_alive_loop())
    logging.info("Запуск бота...")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())

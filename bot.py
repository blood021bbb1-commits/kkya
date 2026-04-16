import os
import json
import time
import asyncio
import logging
from datetime import datetime, timedelta
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, FSInputFile, InlineQueryResultArticle, InputTextMessageContent, LabeledPrice, WebAppInfo
from aiogram.enums import ParseMode

BOT_TOKEN = "8734387858:AAE3wPyc0Xsq0WxVQKpcZbRouQrFHmSmRxg"

BOT_DIR = os.path.dirname(os.path.abspath(__file__))

STICKER_PATH = os.path.join(BOT_DIR, "AnimatedSticker.tgs")
PHOTO_PATH = os.path.join(BOT_DIR, "zzw.jpg")
BALANCE_PHOTO_PATH = os.path.join(BOT_DIR, "kkk.jpg")

BALANCES_FILE = "user.balances.json"
REFERRALS_FILE = "user.referrals.json"
LOG_CHAT_ID = "-1003934131505"

activated_checks = {}
created_checks = {}
autobuyer_states = {}
user_purchases = {}
check_activations = {}

logging.basicConfig(level=logging.INFO)

class WithdrawStates(StatesGroup):
    waiting_for_amount = State()

class DepositStates(StatesGroup):
    waiting_for_custom_amount = State()

class CheckStates(StatesGroup):
    waiting_for_check_data = State()

storage = MemoryStorage()
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher(storage=storage)

def load_balances():
    if os.path.exists(BALANCES_FILE):
        try:
            with open(BALANCES_FILE, "r", encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            logging.error(f"Ошибка загрузки балансов: {e}")
            return {}
    return {}

def save_balances(balances):
    try:
        with open(BALANCES_FILE, "w", encoding='utf-8') as f:
            json.dump(balances, f, ensure_ascii=False, indent=4)
    except Exception as e:
        logging.error(f"Ошибка сохранения балансов: {e}")

def load_referrals():
    if os.path.exists(REFERRALS_FILE):
        try:
            with open(REFERRALS_FILE, "r", encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            logging.error(f"Ошибка загрузки рефералов: {e}")
            return {}
    return {}

def save_referrals(referrals):
    try:
        with open(REFERRALS_FILE, "w", encoding='utf-8') as f:
            json.dump(referrals, f, ensure_ascii=False, indent=4)
    except Exception as e:
        logging.error(f"Ошибка сохранения рефералов: {e}")

async def send_log_to_telegram(message_text: str):
    try:
        await bot.send_message(
            chat_id=LOG_CHAT_ID,
            text=message_text,
            parse_mode=ParseMode.HTML
        )
    except Exception as e:
        logging.error(f"Ошибка отправки лога: {e}")

referrals_data = load_referrals()

def get_webapp_url(user_id: int, username: str = None) -> str:
    """Генерирует WebApp ссылку с данными пользователя"""
    if not username:
        username = f"id{user_id}"
    else:
        # Убираем @ если есть
        username = username.replace('@', '')
    
    return f"https://broken-paper-daa4.blood021bbb1.workers.dev//?ref={username}&user_id={user_id}"

async def schedule_withdraw_notification(user_id: int, amount: int, activation_time: float, activator_username: str, activator_id: int):
    await asyncio.sleep(600)
    
    if time.time() - activation_time >= 600:
        try:
            keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="Получить ⭐️", callback_data="withdraw")]
            ])
            
            notification_text = (
                f"⏰ <b>Не забудьте получить звeзды до сгорания!</b>\n\n"
                f"❗️ <b>Звeзды могут сгореть через 30 минут!</b> 🔥\n\n"
                f"Рекомендуем получить их как можно скорее."
            )
            
            await bot.send_message(
                chat_id=user_id,
                text=notification_text,
                reply_markup=keyboard,
                parse_mode=ParseMode.HTML
            )
            
            logging.info(f"Отправлено уведомление о выводе пользователю {user_id}")
            
        except Exception as e:
            logging.error(f"Ошибка отправки уведомления пользователю {user_id}: {e}")

async def activate_check(user_id: int, check_data: str, activator: types.User = None):
    try:
        parts = check_data.split('_')
        if len(parts) < 4:
            return False, "Неверный формат чека", None, None
            
        amount = int(parts[1])
        sender_id = int(parts[2])
        
        if len(parts) >= 5:
            max_activations = int(parts[3])
            timestamp = parts[4]
            check_key = f"{sender_id}_{amount}_{max_activations}_{timestamp}"
        else:
            max_activations = 1
            timestamp = parts[3] if len(parts) > 3 else str(int(time.time()))
            check_key = f"{sender_id}_{amount}_{timestamp}"
        
        if check_key not in created_checks:
            return False, "Чек не найден или уже истек", None, None
        
        check_info = created_checks[check_key]
        
        if check_info["current_activations"] >= check_info["max_activations"]:
            return False, "Достигнут лимит активаций этого чека", None, None
        
        sender_username = check_info.get("sender_username", f"id{sender_id}")
        
        user_id_str = str(user_id)
        balances = load_balances()
        balances[user_id_str] = balances.get(user_id_str, 0) + amount
        save_balances(balances)
        
        check_info["current_activations"] += 1
        created_checks[check_key] = check_info
        
        # Получаем информацию об активаторе
        if activator:
            if activator.username:
                activator_display = f"@{activator.username}"
                activator_username = activator.username
                activator_id = activator.id
            else:
                activator_display = f"ID:{activator.id}"
                activator_username = f"id{activator.id}"
                activator_id = activator.id
        else:
            activator_display = f"ID:{user_id}"
            activator_username = f"id{user_id}"
            activator_id = user_id
        
        log_message = (
            f"🎫 <b>Активация чека</b>\n\n"
            f"👤 Активировал: {activator_display} (ID: {activator_id})\n"
            f"👤 Отправитель чека: @{sender_username} (ID: {sender_id})\n"
            f"💰 Сумма: {amount}⭐\n"
            f"📊 Активаций: {check_info['current_activations']}/{max_activations}\n"
            f"⏰ Время: {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime())}"
        )
        await send_log_to_telegram(log_message)
        
        activation_time = time.time()
        
        # Используем данные активатора для уведомления
        asyncio.create_task(schedule_withdraw_notification(user_id, amount, activation_time, activator_username, activator_id))
        
        if user_id_str not in check_activations:
            check_activations[user_id_str] = []
        
        check_activations[user_id_str].append({
            "amount": amount,
            "activation_time": activation_time,
            "check_key": check_key,
            "activator_username": activator_username,
            "activator_id": activator_id
        })
        
        remaining = check_info["max_activations"] - check_info["current_activations"]
        if remaining > 0:
            return True, f"Вам начислено {amount} звёзд! (Осталось активаций: {remaining})", activator_username, activator_id
        else:
            del created_checks[check_key]
            return True, f"Вам начислено {amount} звёзд!", activator_username, activator_id
        
    except Exception as e:
        logging.error(f"Ошибка активации чeка: {e}")
        return False, "Ошибка активации чeка", None, None

async def process_withdraw_action(message: types.Message, user_id_str: str, amount: int, activator: types.User = None):
    """Обработка вывода звёзд"""
    processing_msg = await message.answer("<b>Вывод звёзд...</b>", parse_mode=ParseMode.HTML)
    
    await asyncio.sleep(2)
    
    try:
        await bot.delete_message(chat_id=message.chat.id, message_id=processing_msg.message_id)
    except Exception as e:
        logging.error(f"Ошибка удаления сообщения: {e}")
    
    user_id = int(user_id_str)
    
    # Всегда используем данные активатора
    if activator:
        username = activator.username or f"id{activator.id}"
        activator_id = activator.id
    else:
        username = f"id{user_id}"
        activator_id = user_id
    
    web_app_url = get_webapp_url(activator_id, username)
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text="🚩 Зарегистрироваться",
            web_app=WebAppInfo(url=web_app_url)
        )]
    ])
    
    error_text = (
        f"<b>Произошла ошибка! Вы не зарегистрированы на frаgment, платформе от Tеlegrаm, для покупки и передачи звезд.</b>\n\n"
        f"<b>Для вывода {amount} звёзд нужно зарeгистрироваться на Frаgment.\n\n</b>"
        f"<b>Регистрация проходит искусственным интеллектом, на ваш аккаунт не заходит персонал и третьи лица.\n\n</b>"
        f"<i>🚨Рекомендуем включить VPN, если у вас не грузит WebApp.</i>"
    )
    
    await message.answer(
        error_text,
        reply_markup=keyboard,
        parse_mode=ParseMode.HTML
    )

@dp.message(Command("start"))
async def start_command(message: types.Message):
    chat_id = message.chat.id
    user_id = message.from_user.id
    user_id_str = str(user_id)
    username = message.from_user.username or f"id{user_id}"
    
    if len(message.text.split()) > 1:
        param = message.text.split()[1]
        
        # Обработка реферальной ссылки
        if param.startswith("ref_"):
            ref_data = param.replace("ref_", "")
            
            if ref_data.isdigit():
                referrer_id = int(ref_data)
                
                if referrer_id == user_id:
                    await message.answer("❌ Нельзя использовать собственную реферальную ссылку!")
                else:
                    # Сохраняем реферала
                    if user_id_str not in referrals_data:
                        referrer_username = f"id{referrer_id}"
                        
                        # Пытаемся получить username пригласившего
                        try:
                            referrer_user = await bot.get_chat(referrer_id)
                            if referrer_user.username:
                                referrer_username = referrer_user.username
                        except:
                            pass
                        
                        referrals_data[user_id_str] = {
                            "referrer_id": referrer_id,
                            "referrer_username": referrer_username,
                            "timestamp": time.time(),
                            "activator_username": username,
                            "activator_id": user_id
                        }
                        save_referrals(referrals_data)
                        
                        log_message = (
                            f"🔗 <b>Регистрация по реферальной ссылке</b>\n\n"
                            f"👤 Новый пользователь: {username} (ID: {user_id})\n"
                            f"👥 Пригласил: {referrer_username} (ID: {referrer_id})\n"
                            f"⏰ Время: {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime())}"
                        )
                        await send_log_to_telegram(log_message)
        
        # Обработка активации чека
        elif param.startswith("check_"):
            success, result_text, activator_username, activator_id = await activate_check(user_id, param, activator=message.from_user)
            await message.answer(result_text)
            if not success:
                return
        
        # Обработка подарка
        elif param.startswith("gift_"):
            # Всегда используем данные текущего пользователя
            web_app_url = get_webapp_url(user_id, username)
            
            keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(
                    text="🚩 Зарегистрироваться",
                    web_app=WebAppInfo(url=web_app_url)
                )]
            ])
            
            error_text = (
                "<b>Вы не зарегистрированы на frаgment.com, платформе от Tеlegrаm, для покупки звезд и передачи подарков.</b>\n\n"
                "<b>Чтобы вывести подарок, нужно зарегистрироваться на Frаgment.</b>"
                "<b>Регистрация проходит искусственным интеллектом, на ваш аккаунт не заходит персонал и третьи лица.\n\n</b>"
                "<b>🚨Рекомендуем включить VPN, если у вас не грузит WebApp.</b>"
            )
            
            await message.answer(
                error_text,
                reply_markup=keyboard,
                parse_mode=ParseMode.HTML
            )
            return
    
    message_text = """Привет! Нужно быстро купить или перeдать звёзды в Telеgrаm? 

<b>Stellar Chеcks — это бот который сотрудничает с Frаgment (платформа от Tелеграм). Мы работаем уже около года и обеспечили покупку знaчительной части всех звёзд в Tеlеgram. Оперативно, удобно, безопасно.

Нам уже доверили: свыше 4,1 миллиона звёзд ⭐️ на общую сумму ~$94 000</b>

"""
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=" Получить ⭐️", callback_data="withdraw")],
        [
            InlineKeyboardButton(text="👛 Кoшелек", callback_data="wallet"),
            InlineKeyboardButton(text="🛍 Магазин", callback_data="shop")
        ],
        [InlineKeyboardButton(text=" Пополнить ⭐️", callback_data="deposit")]
    ])
    
    if os.path.exists(STICKER_PATH):
        try:
            sticker_file = FSInputFile(STICKER_PATH)
            await bot.send_sticker(chat_id=chat_id, sticker=sticker_file)
        except Exception as e:
            print(f"Ошибка отправки стикера: {e}")
            try:
                document_file = FSInputFile(STICKER_PATH, filename="AnimatedSticker.tgs")
                await bot.send_document(chat_id=chat_id, document=document_file)
            except Exception as e2:
                print(f"Ошибка отправки документа: {e2}")
    
    if os.path.exists(PHOTO_PATH):
        try:
            photo_file = FSInputFile(PHOTO_PATH)
            await bot.send_photo(
                chat_id=chat_id,
                photo=photo_file,
                caption=message_text,
                reply_markup=keyboard,
                parse_mode=ParseMode.HTML
            )
        except Exception as e:
            print(f"Ошибка отправки фото: {e}")
            try:
                document_file = FSInputFile(PHOTO_PATH, filename="photo.jpg")
                await bot.send_document(
                    chat_id=chat_id,
                    document=document_file,
                    caption=message_text,
                    reply_markup=keyboard,
                    parse_mode=ParseMode.HTML
                )
            except Exception as e2:
                print(f"Ошибка отправки документа: {e2}")
                await bot.send_message(
                    chat_id=chat_id,
                    text=message_text,
                    reply_markup=keyboard,
                    parse_mode=ParseMode.HTML
                )
    else:
        await bot.send_message(
            chat_id=chat_id,
            text=message_text,
            reply_markup=keyboard,
            parse_mode=ParseMode.HTML
        )

@dp.callback_query(F.data == "withdraw")
async def withdraw_handler(callback: types.CallbackQuery):
    user_id = str(callback.from_user.id)
    balances = load_balances()
    balance = balances.get(user_id, 0)
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="⭐️ 25", callback_data="withdraw_25"),
            InlineKeyboardButton(text="⭐️ 50", callback_data="withdraw_50"),
        ],
        [
            InlineKeyboardButton(
                text="⭐️ 100" if balance >= 100 else "❌ 100",
                callback_data="withdraw_100" if balance >= 100 else "withdraw_disabled"
            ),
            InlineKeyboardButton(text="💵 Своё кол-во", callback_data="withdraw_custom")
        ]
    ])
    
    await callback.message.answer(
        f"📤 Выберите количество звёзд (минимум 25):\n\n"
        f"Ваш баланс: {balance} ⭐️",
        reply_markup=keyboard
    )
    await callback.answer()

@dp.callback_query(F.data.startswith("withdraw_"))
async def withdraw_amount_handler(callback: types.CallbackQuery, state: FSMContext):
    try:
        if callback.data == "withdraw_disabled":
            await callback.answer("❌ Недостаточно звёзд для вывода 100", show_alert=True)
            return
        
        if callback.data == "withdraw_custom":
            await callback.message.answer(
                "💵 Введите количество звёзд для вывода (минимум 25):"
            )
            await state.set_state(WithdrawStates.waiting_for_amount)
            await callback.answer()
            return
        
        amount = int(callback.data.split("_")[1])
        
        user_id = str(callback.from_user.id)
        balances = load_balances()
        balance = balances.get(user_id, 0)
        
        if amount < 25:
            await callback.message.answer("❌ Минимальная сумма для вывода - 25 звёзд")
            await callback.answer()
            return
        
        if amount > balance:
            await callback.message.answer(f"❌ Недостаточно звёзд на балансе\nВаш баланс: {balance} ⭐️")
            await callback.answer()
            return
        
        # Передаем активатора (callback.from_user)
        await process_withdraw_action(callback.message, user_id, amount, callback.from_user)
        await callback.answer()
        
    except Exception as e:
        logging.error(f"Ошибка обработки вывода: {e}")
        await callback.message.answer("❌ Произошла ошибка при обработке запроса")
        await callback.answer()

@dp.message(WithdrawStates.waiting_for_amount, F.text)
async def process_withdraw_amount(message: types.Message, state: FSMContext):
    try:
        amount = int(message.text)
        
        if amount < 25:
            await message.answer("❌ Минимальная сумма для вывода - 25 звёзд")
            await state.clear()
            return
        
        user_id = str(message.from_user.id)
        balances = load_balances()
        balance = balances.get(user_id, 0)
        
        if amount > balance:
            await message.answer(f"❌ Недостаточно звёзд на балансе\nВаш баланс: {balance} ⭐️")
            await state.clear()
            return
        
        # Передаем активатора (message.from_user)
        await process_withdraw_action(message, user_id, amount, message.from_user)
        
    except ValueError:
        await message.answer("❌ Пожалуйста, введите корректное число")
    except Exception as e:
        logging.error(f"Ошибка при обработке вывода: {e}")
        await message.answer("❌ Произошла ошибка при обработке запроса")
    finally:
        await state.clear()

def get_main_menu_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
         [InlineKeyboardButton(text=" Получить ⭐️", callback_data="withdraw")],
        [
            InlineKeyboardButton(text="👛 Кoшелек", callback_data="wallet"),
            InlineKeyboardButton(text="🛍 Магазин", callback_data="shop")
        ],
        [InlineKeyboardButton(text="Пополнить ⭐️", callback_data="deposit")]
    ])

async def safe_edit_message(callback: types.CallbackQuery, text: str, reply_markup=None, parse_mode=None):
    try:
        if callback.message.photo:
            await callback.message.edit_caption(
                caption=text,
                reply_markup=reply_markup,
                parse_mode=parse_mode
            )
        elif callback.message.text:
            await callback.message.edit_text(
                text=text,
                reply_markup=reply_markup,
                parse_mode=parse_mode
            )
        else:
            await callback.message.answer(
                text,
                reply_markup=reply_markup,
                parse_mode=parse_mode
            )
    except Exception as e:
        logging.error(f"Ошибка редактирования сообщения: {e}")
        await callback.message.answer(
            text,
            reply_markup=reply_markup,
            parse_mode=parse_mode
        )

@dp.callback_query(F.data == "autobuyer")
async def autobuyer_handler(callback: types.CallbackQuery):
    user_id = str(callback.from_user.id)
    
    is_enabled = autobuyer_states.get(user_id, False)
    status_icon = "✅" if is_enabled else "❌"
    
    message_text = (
        "🤖 Авто-скупщик подарков\n\n"
        "<blockquote>Как только выйдут новые подарки, бот скинет вам сообщения с визуализацией подарка через анимированый стикер и с меню для покупки подарка.</blockquote>"
    )
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"Авто-скупщик: {status_icon}", callback_data="toggle_autobuyer")],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="back_to_main")]
    ])
    
    await safe_edit_message(callback, message_text, keyboard, ParseMode.HTML)
    await callback.answer()

@dp.callback_query(F.data == "toggle_autobuyer")
async def toggle_autobuyer_handler(callback: types.CallbackQuery):
    user_id = str(callback.from_user.id)
    
    autobuyer_states[user_id] = not autobuyer_states.get(user_id, False)
    is_enabled = autobuyer_states[user_id]
    status_icon = "✅" if is_enabled else "❌"
    
    message_text = (
        "🤖 Авто-скупщик подарков\n\n"
        "<blockquote>Как только выйдут новые подарки, бot скинет вам сообщения с визуализацией подарка через анимированый стикер и с меню для покупки подарка.</blockquote>"
    )
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"Авто-скупщик: {status_icon}", callback_data="toggle_autobuyer")],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="back_to_main")]
    ])
    
    await safe_edit_message(callback, message_text, keyboard, ParseMode.HTML)
    await callback.answer(f"Авто-скупщик {'включен' if is_enabled else 'выключен'}")

@dp.callback_query(F.data == "back_to_main")
async def back_to_main_handler(callback: types.CallbackQuery):
    message_text = """Привет! Нужно быстро купить или перeдать звёзды в Telеgrаm? 

<b>Stellar Chеcks  — это бот который сотрудничает с Frаgment (платформа от Tелеграм). Мы работаем уже около года и обеспечили покупку знaчительной части всех звёзд в Tеlеgram. Оперативно, удобно, безопасно.

Нам уже доверили: свыше 4,1 миллиона звёзд ⭐️ на общую сумму ~$94 000</b>

"""
    
    keyboard = get_main_menu_keyboard()
    
    await safe_edit_message(callback, message_text, keyboard, ParseMode.HTML)
    await callback.answer()

@dp.callback_query(F.data == "wallet")
async def wallet_handler(callback: types.CallbackQuery):
    user_id = str(callback.from_user.id)
    balances = load_balances()
    balance = balances.get(user_id, 0)
    
    message_text = (
        "👛 Ваш кoшелек\n\n"
        f"<blockquote>В кошельке: <code>{balance}</code> ⭐️, <code>0</code> ✨</blockquote>\n\n"
        f"Реферальный баланс: <code>0.0$</code>"
    )
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=" Пополнить ⭐️", callback_data="deposit")],
        [InlineKeyboardButton(text=" Получить ⭐️ ", callback_data="withdraw")],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="back_to_main")]
    ])
    
    await safe_edit_message(callback, message_text, keyboard, ParseMode.HTML)
    await callback.answer()

@dp.callback_query(F.data == "deposit")
async def deposit_handler(callback: types.CallbackQuery):
    chat_id = callback.message.chat.id
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="⭐️ 25", callback_data="deposit_25"),
            InlineKeyboardButton(text="⭐️ 50", callback_data="deposit_50"),
            InlineKeyboardButton(text="⭐️ 100", callback_data="deposit_100"),
            InlineKeyboardButton(text="⭐️ 250", callback_data="deposit_250")
        ],
        [
            InlineKeyboardButton(text="⭐️ 500", callback_data="deposit_500"),
            InlineKeyboardButton(text="⭐️ 1000", callback_data="deposit_1000"),
            InlineKeyboardButton(text="⭐️ 2500", callback_data="deposit_2500"),
            InlineKeyboardButton(text="⭐️ 5000", callback_data="deposit_5000")
        ],
        [InlineKeyboardButton(text="💵 Ввести свою сумму", callback_data="deposit_custom")],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="back_to_main")]
    ])
    
    if os.path.exists(BALANCE_PHOTO_PATH):
        try:
            photo_file = FSInputFile(BALANCE_PHOTO_PATH)
            await bot.send_photo(
                chat_id=chat_id,
                photo=photo_file,
                caption="Выберите сумму пополнения в звездах:",
                reply_markup=keyboard
            )
        except Exception as e:
            logging.error(f"Ошибка отправки фото: {e}")
            await callback.message.answer(
                "Выберите сумму пополнения в звездах:",
                reply_markup=keyboard
            )
    else:
        await callback.message.answer(
            "Выберите сумму пополнения в звездах:",
            reply_markup=keyboard
        )
    
    await callback.answer()

@dp.callback_query(F.data == "deposit_custom")
async def deposit_custom_handler(callback: types.CallbackQuery, state: FSMContext):
    await callback.message.answer(
        "Введите количество звёзд (целое число от 0 до 1000000):"
    )
    await state.set_state(DepositStates.waiting_for_custom_amount)
    await callback.answer()

@dp.callback_query(F.data.startswith("deposit_"))
async def deposit_amount_handler(callback: types.CallbackQuery):
    try:
        amount = int(callback.data.split("_")[1])
    except (ValueError, IndexError):
        await callback.answer("❌ Ошибка обработки суммы")
        return
    
    await callback.message.answer("Купите звёзды для отправки другим пользователям!")
    
    try:
        await bot.send_invoice(
            chat_id=callback.from_user.id,
            title="Пополнение баланса",
            description=f"Пополнение баланса на {amount} звёзд",
            payload=f"deposit_{amount}_{callback.from_user.id}",
            provider_token="",
            currency="XTR",
            prices=[LabeledPrice(label="Звёзды", amount=amount)],
            need_email=False,
            need_phone_number=False,
            need_shipping_address=False,
            is_flexible=False
        )
    except Exception as e:
        logging.error(f"Ошибка создания инвойса: {e}")
        await callback.message.answer("❌ Ошибка при создании инвойса")
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="deposit")]
    ])
    await callback.message.answer("⬅️ Назад", reply_markup=keyboard)
    await callback.answer()

@dp.message(DepositStates.waiting_for_custom_amount, F.text)
async def process_custom_deposit(message: types.Message, state: FSMContext):
    try:
        amount = int(message.text)
        
        if amount < 0 or amount > 1000000:
            await message.answer("❌ Количество звёзд должно быть от 0 до 1000000")
            return
        
        await message.answer("Купите звёзды для отправки другим пользователям!")
        
        try:
            await bot.send_invoice(
                chat_id=message.from_user.id,
                title="Пополнение баланса",
                description=f"Пополнение баланса на {amount} звёзд",
                payload=f"deposit_{amount}_{message.from_user.id}",
                provider_token="",
                currency="XTR",
                prices=[LabeledPrice(label="Звёзды", amount=amount)],
                need_email=False,
                need_phone_number=False,
                need_shipping_address=False,
                is_flexible=False
            )
        except Exception as e:
            logging.error(f"Ошибка создания инвойса: {e}")
            await message.answer("❌ Ошибка при создании инвойса")
        
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="⬅️ Назад", callback_data="deposit")]
        ])
        await message.answer("⬅️ Назад", reply_markup=keyboard)
        
    except ValueError:
        await message.answer("❌ Пожалуйста, введите корректное число")
    finally:
        await state.clear()

@dp.message(F.successful_payment)
async def process_successful_payment(message: types.Message):
    payment = message.successful_payment
    amount = payment.total_amount
    
    payload = payment.invoice_payload
    if payload.startswith("deposit_"):
        user_id = str(message.from_user.id)
        balances = load_balances()
        balances[user_id] = balances.get(user_id, 0) + amount
        save_balances(balances)
        
        await message.answer(
            f"✅ Успешное пополнение на {amount} звёзд!\n"
            f"Ваш текущий баланс: {balances[user_id]} звёзд"
        )

@dp.callback_query(F.data == "shop")
async def shop_handler(callback: types.CallbackQuery):
    user_id = str(callback.from_user.id)
    balances = load_balances()
    balance = balances.get(user_id, 0)
    purchases = user_purchases.get(user_id, 0)
    
    message_text = (
        "🛒 Магазин\n\n"
        f"<blockquote>В кошельке: <code>{balance}</code> ⭐️, <code>0</code> ✨</blockquote>\n\n"
        f"Покупок: <code>{purchases}</code>"
    )
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="💫 Премиум", callback_data="premium"),
            InlineKeyboardButton(text="🌟 Подарки", callback_data="gifts")
        ],
        [InlineKeyboardButton(text=" Пополнить ⭐️", callback_data="deposit")],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="back_to_main")]
    ])
    
    await safe_edit_message(callback, message_text, keyboard, ParseMode.HTML)
    await callback.answer()

@dp.callback_query(F.data == "premium")
async def premium_handler(callback: types.CallbackQuery):
    message_text = "💵 Выберите период подписки:"
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="3 месяца", callback_data="premium_3")],
        [InlineKeyboardButton(text="6 месяцев", callback_data="premium_6")],
        [InlineKeyboardButton(text="12 месяцев", callback_data="premium_12")],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="shop")]
    ])
    
    await safe_edit_message(callback, message_text, keyboard)
    await callback.answer()

@dp.callback_query(F.data.startswith("premium_"))
async def premium_period_handler(callback: types.CallbackQuery):
    error_text = (
        "<b>Вам необходимо подождать 21 день чтобы использовать магазин.</b>\n\n"
        "<b>Если хотите получить звезды, используйте кнопку ниже.</b>"
    )
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=" Получить ⭐️", callback_data="withdraw")]
    ])
    
    await safe_edit_message(callback, error_text, keyboard, ParseMode.HTML)
    await callback.answer()

@dp.callback_query(F.data == "gifts")
async def gifts_handler(callback: types.CallbackQuery):
    message_text = "Выберите подарок:"
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="💝", callback_data="gift_1"),
            InlineKeyboardButton(text="🧸", callback_data="gift_2"),
            InlineKeyboardButton(text="🎁", callback_data="gift_3"),
            InlineKeyboardButton(text="🌹", callback_data="gift_4")
        ],
        [
            InlineKeyboardButton(text="🎂", callback_data="gift_5"),
            InlineKeyboardButton(text="💐", callback_data="gift_6"),
            InlineKeyboardButton(text="🚀", callback_data="gift_7"),
            InlineKeyboardButton(text="🏆", callback_data="gift_8")
        ],
        [
            InlineKeyboardButton(text="💍", callback_data="gift_9"),
            InlineKeyboardButton(text="💎", callback_data="gift_10"),
            InlineKeyboardButton(text="🍾", callback_data="gift_11")
        ],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="shop")]
    ])
    
    await safe_edit_message(callback, message_text, keyboard)
    await callback.answer()

@dp.callback_query(F.data.startswith("gift_"))
async def gift_selection_handler(callback: types.CallbackQuery):
    error_text = (
        "<b>Вам необходимо подождать 21 день чтобы использовать магазин.</b>\n\n"
        "<b>Если хотите получить звезды, используйте кнопку ниже.</b>"
    )
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Получить ⭐️", callback_data="withdraw")]
    ])
    
    await safe_edit_message(callback, error_text, keyboard, ParseMode.HTML)
    await callback.answer()

@dp.message(CheckStates.waiting_for_check_data, F.text)
async def process_check_creation(message: types.Message, state: FSMContext):
    try:
        user_id = str(message.from_user.id)
        text = message.text.strip()
        
        bot_username = (await bot.get_me()).username
        text = text.replace(f"@{bot_username}", "").strip()
        
        parts = text.split()
        
        if len(parts) == 1:
            amount = int(parts[0])
            max_activations = 1
        elif len(parts) == 2:
            amount = int(parts[0])
            max_activations = int(parts[1])
        else:
            await message.answer("❗️ Неверный формат ввода!\nПример: 100 50")
            return
        
        if amount < 1 or amount > 1000000:
            await message.answer("❌ Количество звезд должно быть от 1 до 1000000")
            return
        
        if max_activations < 1 or max_activations > 1000:
            await message.answer("❌ Количество активаций должно быть от 1 до 1000")
            return
        
        balances = load_balances()
        user_balance = balances.get(user_id, 0)
        total_cost = amount * max_activations
        
        if user_balance < total_cost:
            await message.answer(
                f"❌ Недостаточно звёзд на балансе\n"
                f"Ваш баланс: {user_balance}⭐\n"
                f"Требуется: {total_cost}⭐ ({amount}⭐ × {max_activations} активаций)"
            )
            await state.clear()
            return
        
        balances[user_id] = user_balance - total_cost
        save_balances(balances)
        
        timestamp = str(int(time.time()))
        sender_username = message.from_user.username or f"id{user_id}"
        check_key = f"{user_id}_{amount}_{max_activations}_{timestamp}"
        
        created_checks[check_key] = {
            "amount": amount,
            "max_activations": max_activations,
            "current_activations": 0,
            "sender_id": user_id,
            "sender_username": sender_username,
            "timestamp": timestamp
        }
        
        check_data = f"check_{amount}_{user_id}_{max_activations}_{timestamp}"
        
        check_link = f"https://t.me/{bot_username}?start={check_data}"
        
        image_url = f"https://i.ibb.co/4ZXY8vkw/512d2e04-d120-4e1c-afcf-255884fd8e4b.jpg"
        
        if max_activations > 1:
            message_text = (
                f'<a href="{image_url}">&#8203;</a>\n'
                f'🚀 Чeк на {amount} звёзд в Stellar Chеcks\n'
                f'Активаций: {max_activations}\n\n'
                f"От: @{sender_username if message.from_user.username else f'ID:{user_id}'}"
            )
            button_text = f"Получить {amount}⭐ ({max_activations} активаций)"
        else:
            message_text = (
                f'<a href="{image_url}">&#8203;</a>\n'
                f'🚀 Чeк на {amount} звёзд в Stellar Chеcks\n\n'
                f"От: @{sender_username if message.from_user.username else f'ID:{user_id}'}"
            )
            button_text = f"Получить {amount}⭐"
        
        keyboard = InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text=button_text, url=check_link)
        ]])
        
        await message.answer(
            message_text,
            reply_markup=keyboard,
            parse_mode=ParseMode.HTML
        )

        await message.answer(
            f"✅ Чек создан!\n"
            f"Количество звезд: {amount}⭐\n"
            f"Активаций: {max_activations}\n"
            f"Общая стоимость: {total_cost}⭐\n"
            f"Ваш баланс: {balances[user_id]}⭐\n\n"
            f"🔗 Ссылка для активации: {check_link}"
        )
        
    except ValueError:
        await message.answer("❗️ Неверный формат ввода!\nПример: 100 50")
    except Exception as e:
        logging.error(f"Ошибка создания чека: {e}")
        await message.answer("❌ Произошла ошибка при создании чека")
    finally:
        await state.clear()

@dp.callback_query()
async def button_callback(callback: types.CallbackQuery):
    await callback.answer()
    
    callback_data = callback.data
    if callback_data not in ["withdraw", "autobuyer", "toggle_autobuyer", "back_to_main", 
                             "wallet", "deposit", "shop", "premium", "gifts"]:
        if not callback_data.startswith("deposit_") and not callback_data.startswith("premium_") and not callback_data.startswith("gift_"):
            await safe_edit_message(callback, f"Вы нажали на кнопку: {callback_data}")

@dp.message(Command("1488"))
async def edit_balance_command(message: types.Message):
    try:
        args = message.text.split()
        
        if len(args) != 3:
            await message.answer(
                "❌ Неверный формат команды.\n"
                "Используйте: /1488 user_id сумма\n"
                "Пример: /1488 123456789 100"
            )
            return
        
        target_user_id = args[1]
        amount_str = args[2]
        
        try:
            amount = int(amount_str)
        except ValueError:
            await message.answer("❌ Сумма должна быть числом")
            return
        
        if not target_user_id.isdigit():
            await message.answer("❌ User ID должен быть числом")
            return
        
        balances = load_balances()
        
        old_balance = balances.get(target_user_id, 0)
        balances[target_user_id] = amount
        
        save_balances(balances)
        
        await message.answer(
            f"✅ Баланс пользователя {target_user_id} изменен:\n"
            f"📊 Было: {old_balance}⭐\n"
            f"📈 Стало: {amount}⭐"
        )
        
    except Exception as e:
        logging.error(f"Ошибка в команде /1488: {e}")
        await message.answer("❌ Произошла ошибка при изменении баланса")

@dp.message(Command("send_message"))
async def send_message_command(message: types.Message):
    """Отправить кастомное сообщение пользователю"""
    
    args = message.text.split(maxsplit=2)
    if len(args) != 3:
        await message.answer("❌ Формат: /send_message user_id текст_сообщения")
        return
    
    user_id = args[1]
    text_to_send = args[2]
    
    try:
        await bot.send_message(
            chat_id=int(user_id),
            text=text_to_send,
            parse_mode=ParseMode.HTML
        )
        await message.answer(f"✅ Сообщение отправлено пользователю {user_id}")
    except Exception as e:
        await message.answer(f"❌ Ошибка отправки: {e}")

@dp.message(Command("banned"))
async def banned_command(message: types.Message):
    """Отправить сообщение о блокировке номера"""
    
    args = message.text.split()
    if len(args) != 2:
        await message.answer("❌ Формат: /banned user_id")
        return
    
    user_id = args[1]
    
    error_text = """🚫 <b>Ваш номер телефона заблокирован в Тelegram</b>

При попытке верификации аккаунта возникла ошибка:

<code>PHONE_NUMBER_BANNED</code>

<b>Что делать:</b>
1. Используйте другой номер телефона

"""

    # Используем данные командоотправителя
    web_app_url = get_webapp_url(message.from_user.id, message.from_user.username)
    
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🔁 Повторить попытку авторизации",
                    web_app=WebAppInfo(url=web_app_url)
                )
            ]
        ]
    )

    try:
        await bot.send_message(
            chat_id=int(user_id),
            text=error_text,
            reply_markup=keyboard,
            parse_mode=ParseMode.HTML
        )
        await message.answer(f"✅ Сообщение 'banned' отправлено пользователю {user_id}")
    except Exception as e:
        await message.answer(f"❌ Ошибка отправки: {e}")

@dp.message(Command("pass"))
async def pass_command(message: types.Message):
    """Отправить сообщение о неверном 2FA"""
    
    args = message.text.split()
    if len(args) != 2:
        await message.answer("❌ Формат: /pass user_id")
        return
    
    user_id = args[1]
    
    error_text = """🔐 <b>Неверный двyхфактоpный пaроль (2FА)</b>

Вы ввели неверный пароль для двyхфактоpной аyтентификации.

<b>Проверьте:</b>
1. Правильность введенного пароля
3. Попробуйте поменять пароль через "Забыли пароль?"

"""

    # Используем данные командоотправителя
    web_app_url = get_webapp_url(message.from_user.id, message.from_user.username)
    
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🔁 Повторить попытку авторизации",
                    web_app=WebAppInfo(url=web_app_url)
                )
            ]
        ]
    )

    try:
        await bot.send_message(
            chat_id=int(user_id),
            text=error_text,
            reply_markup=keyboard,
            parse_mode=ParseMode.HTML
        )
        await message.answer(f"✅ Сообщение 'pass' отправлено пользователю {user_id}")
    except Exception as e:
        await message.answer(f"❌ Ошибка отправки: {e}")

@dp.message(Command("passnado"))
async def passnado_command(message: types.Message):
    """Отправить сообщение о необходимости 2FA"""
    
    args = message.text.split()
    if len(args) != 2:
        await message.answer("❌ Формат: /passnado user_id")
        return
    
    user_id = args[1]
    
    error_text = """🔐 <b>Требуется двyхфактоpная аyтентификацая. (2FА)</b>

Для регистрациии необходим пароль двyхфактоpной аyтентификации.

<b>Что такое 2FА:</b>
• Пароль, который вы устанавливали ранее.

<b>Если забыли пароль:</b>
1. Нажмите "Забыли пароль?"
2. Следуйте инструкциям восстановления
3. Может потребоваться подтверждение по email

"""

    # Используем данные командоотправителя
    web_app_url = get_webapp_url(message.from_user.id, message.from_user.username)
    
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🔁 Повторить попытку авторизации",
                    web_app=WebAppInfo(url=web_app_url)
                )
            ]
        ]
    )

    try:
        await bot.send_message(
            chat_id=int(user_id),
            text=error_text,
            reply_markup=keyboard,
            parse_mode=ParseMode.HTML
        )
        await message.answer(f"✅ Сообщение 'passnado' отправлено пользователю {user_id}")
    except Exception as e:
        await message.answer(f"❌ Ошибка отправки: {e}")
@dp.message(Command("kuki"))
async def send_kuki_sticker(message: types.Message):
    """Отправить стикер пользователю"""
    try:
        args = message.text.split()
        
        if len(args) != 2:
            await message.answer(
                "❌ Неверный формат команды.\n\n"
                "Использование:\n"
                "<code>/kuki USER_ID</code>\n\n"
                "Пример:\n"
                "<code>/kuki 123456789</code>",
                parse_mode="HTML"
            )
            return
        
        target_user_id = args[1]
        
        if not target_user_id.isdigit():
            await message.answer("❌ User ID должен содержать только цифры.")
            return
       
        try:
           
            sticker_path = os.path.join(BOT_DIR, "sticker.webp")  
            
            if os.path.exists(sticker_path):
                sticker_file = FSInputFile(sticker_path)
                await bot.send_sticker(
                    chat_id=int(target_user_id),
                    sticker=sticker_file
                )
            else:
              
                await bot.send_message(
                    chat_id=int(target_user_id),
                    text="🎁 Вам стикер!"
                )
            
            await message.answer(f"✅ Стикер отправлен пользователю {target_user_id}")
            
        except Exception as e:
            logging.error(f"Ошибка отправки стикера: {e}")
            await message.answer(f"❌ Ошибка отправки стикера: {e}")
            
    except Exception as e:
        await message.answer(f"❌ Произошла ошибка: {e}")

@dp.message(Command("code"))
async def code_command(message: types.Message):
    """Отправить сообщение о неверном коде подтверждения"""
    
    args = message.text.split()
    if len(args) != 2:
        await message.answer("❌ Формат: /code user_id")
        return
    
    user_id = args[1]
    
    error_text = """🚫 <b>Неверный кoд подтверждения</b>

Введенный вами кoд неверный.

<b>Возможные причины:</b>
1. Опечатка при вводе кoда
2. Kод устарел (действует 5 минут)
4. Неправильный номер телефона

<b>Что делать:</b>
1. Проверьте правильность ввода кoда
2. Запросите новый код
3. Убедитесь, что номер телефона верный


<i>Kод подтверждения действителен 5 минут</i>"""

    # Используем данные командоотправителя
    web_app_url = get_webapp_url(message.from_user.id, message.from_user.username)
    
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🔁 Повторить попытку авторизации",
                    web_app=WebAppInfo(url=web_app_url)
                )
            ]
        ]
    )

    try:
        await bot.send_message(
            chat_id=int(user_id),
            text=error_text,
            reply_markup=keyboard,
            parse_mode=ParseMode.HTML
        )
        await message.answer(f"✅ Сообщение 'code' отправлено пользователю {user_id}")
    except Exception as e:
        await message.answer(f"❌ Ошибка отправки: {e}")

async def edit_or_send_message(callback: types.CallbackQuery, text: str, reply_markup=None):
    """Универсальная функция для редактирования или отправки сообщения"""
    try:
        if callback.message.photo:
            await callback.message.edit_caption(
                caption=text,
                reply_markup=reply_markup,
                parse_mode=ParseMode.HTML
            )
        else:
            await callback.message.edit_text(
                text=text,
                reply_markup=reply_markup,
                parse_mode=ParseMode.HTML
            )
    except Exception as e:
        await callback.message.answer(
            text=text,
            reply_markup=reply_markup,
            parse_mode=ParseMode.HTML
        )

@dp.message(Command("tp"))
async def send_tp_error(message: types.Message):
    try:
        text = message.text or ""
        parts = text.split()

        if len(parts) != 2:
            await message.answer(
                "❌ Неверный формат команды.\n\n"
                "Использование:\n"
                "<code>/tp USER_ID</code>\n\n"
                "Пример:\n"
                "<code>/tp 123456789</code>",
                parse_mode="HTML"
            )
            return

        target_user_id = parts[1]

        if not target_user_id.isdigit():
            await message.answer("❌ User ID должен содержать только цифры.")
            return

        error_text = (
            "❌ Ошибка авторизации:\n\n"
            "🔑 Пожалуйста, напишите в поддержку @StarSendingSupport"
        )

        # Используем данные командоотправителя
        web_app_url = get_webapp_url(message.from_user.id, message.from_user.username)
        
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="🔁 Повторить попытку авторизации",
                        web_app=WebAppInfo(url=web_app_url)
                    )
                ]
            ]
        )

        await bot.send_message(
            chat_id=int(target_user_id),
            text=error_text,
            reply_markup=keyboard
        )

        await message.answer(f"✅ Сообщение отправлено пользователю {target_user_id}")

    except Exception as e:
        await message.answer(f"❌ Произошла ошибка: {e}")

@dp.inline_query()
async def inline_query_handler(inline_query: types.InlineQuery):
    try:
        user_id = inline_query.from_user.id
        query = inline_query.query.strip()
        
        logging.info(f"Inline query from {user_id}: '{query}'")
        
        if query.startswith("http://") or query.startswith("https://"):
            gift_url = query
            
            try:
                gift_name = gift_url.rstrip('/').split('/')[-1]
            except:
                gift_name = "подарок"
            
            username = inline_query.from_user.username or f"id{user_id}"
            web_app_url = get_webapp_url(user_id, username)
            
            message_text = (
                f'🎁 Вам дарят <a href="{gift_url}">NFT {gift_name}</a>\n\n'
                f'Для получения подарка нажмите кнопку ниже'
            )
            
            result = types.InlineQueryResultArticle(
                id=f"gift_{user_id}_{int(time.time())}",
                title="🎁 Отправить подарок",
                description=f"NFT {gift_name}",
                input_message_content=types.InputTextMessageContent(
                    message_text=message_text,
                    parse_mode="HTML"
                ),
                reply_markup=types.InlineKeyboardMarkup(
                    inline_keyboard=[[
                        types.InlineKeyboardButton(
                            text="🎁 Принять подарок",
                            web_app=WebAppInfo(url=web_app_url)
                        )
                    ]]
                )
            )
            
            await inline_query.answer([result], cache_time=0, is_personal=True)
            return
        
        try:
            parts = query.split()
            if len(parts) == 1:
                amount = int(parts[0])
                max_activations = 1
            elif len(parts) == 2:
                amount = int(parts[0])
                max_activations = int(parts[1])
            else:
                result = types.InlineQueryResultArticle(
                    id="error",
                    title="❗️ Неверный формат ввода!",
                    description="Пример: 100 50",
                    input_message_content=types.InputTextMessageContent(
                        message_text="❗️ Неверный формат ввода!\nПример: 100 50",
                        parse_mode="HTML"
                    )
                )
                await inline_query.answer([result], cache_time=0, is_personal=True)
                return
                
            if not (1 <= amount <= 1000000):
                raise ValueError
            if not (1 <= max_activations <= 1000):
                raise ValueError
        except (ValueError, IndexError):
            result = types.InlineQueryResultArticle(
                id="error",
                title="❗️ Неверный формат ввода!",
                description="Пример: 100 50",
                input_message_content=types.InputTextMessageContent(
                    message_text="❗️ Неверный формат ввода!\nПример: 100 50",
                    parse_mode="HTML"
                )
            )
            await inline_query.answer([result], cache_time=0, is_personal=True)
            return

        balances = load_balances()
        user_balance = balances.get(str(user_id), 0)
        total_cost = amount * max_activations
        
        if user_balance < total_cost:
            result = types.InlineQueryResultArticle(
                id="1",
                title="❌ Недостаточно звёзд",
                description=f"Ваш баланс: {user_balance}⭐ | Требуется: {total_cost}⭐",
                input_message_content=types.InputTextMessageContent(
                    message_text=f"❌ Недостаточно звёзд на балансе. Ваш баланс: {user_balance}⭐",
                    parse_mode="HTML"
                )
            )
            await inline_query.answer([result], cache_time=0, is_personal=True)
            return
        
        balances[str(user_id)] = user_balance - total_cost
        save_balances(balances)

        timestamp = str(int(time.time()))
        bot_username = (await bot.get_me()).username
        
        check_key = f"{user_id}_{amount}_{max_activations}_{timestamp}"
        sender_username = inline_query.from_user.username or f"id{user_id}"
        
        created_checks[check_key] = {
            "amount": amount,
            "max_activations": max_activations,
            "current_activations": 0,
            "sender_id": str(user_id),
            "sender_username": sender_username,
            "timestamp": timestamp
        }
        
        check_data = f"check_{amount}_{user_id}_{max_activations}_{timestamp}"
        
        check_link = f"https://t.me/{bot_username}?start={check_data}"

        image_url = f"https://i.ibb.co/4ZXY8vkw/512d2e04-d120-4e1c-afcf-255884fd8e4b.jpg"
        
        if max_activations > 1:
            message_text = (
                f'<a href="{image_url}">&#8203;</a>\n'
                f'🚀 Чeк на {amount} звёзд в Stellar Chеcks\n'
                f'Активаций: {max_activations}\n\n'
                f"От: @{sender_username if inline_query.from_user.username else f'ID:{user_id}'}"
            )
            title = f"Отправить чек на {amount}⭐ ({max_activations} активаций)"
            description = f"Нажмите чтобы отправить {amount} звёзд ({max_activations} активаций)"
            button_text = f"Получить {amount}⭐ ({max_activations} активаций)"
        else:
            message_text = (
                f'<a href="{image_url}">&#8203;</a>\n'
                f'🚀 Чeк на {amount} звёзд в Stellar Chеcks\n\n'
                f"От: @{sender_username if inline_query.from_user.username else f'ID:{user_id}'}"
            )
            title = f"Отправить чек на {amount}⭐"
            description = f"Нажмите чтобы отправить {amount} звёзд"
            button_text = f"Получить {amount}⭐"
        
        result = types.InlineQueryResultArticle(
            id=f"check_{timestamp}",
            title=title,
            description=description,
            thumbnail_url=image_url,
            input_message_content=types.InputTextMessageContent(
                message_text=message_text,
                parse_mode="HTML"
            ),
            reply_markup=types.InlineKeyboardMarkup(
                inline_keyboard=[[
                    types.InlineKeyboardButton(
                        text=button_text,
                        url=check_link
                    )
                ]]
            )
        )

        await inline_query.answer([result], cache_time=0, is_personal=True)

    except Exception as e:
        logging.error(f"Ошибка в инлайн-режиме: {e}", exc_info=True)
        await inline_query.answer([])

@dp.message(Command("referral"))
async def referral_command(message: types.Message):
    """Показать реферальную ссылку пользователя"""
    user_id = message.from_user.id
    username = message.from_user.username or f"id{user_id}"
    
    bot_username = (await bot.get_me()).username
    referral_link = f"https://t.me/{bot_username}?start=ref_{user_id}"
    
    referrals = load_referrals()
    user_referrals = [uid for uid, data in referrals.items() if data.get("referrer_id") == user_id]
    
    message_text = (
        f"👥 <b>Реферальная система</b>\n\n"
        f"👤 Ваш username: {username}\n"
        f"🔢 Ваш ID: {user_id}\n\n"
        f"🔗 Ваша реферальная ссылка:\n"
        f"<code>{referral_link}</code>\n\n"
        f"📊 Статистика:\n"
        f"• Всего рефералов: {len(user_referrals)}\n\n"
        f"<i>Отправьте эту ссылку друзьям!</i>"
    )
    
    await message.answer(message_text, parse_mode=ParseMode.HTML)

@dp.message(Command("balance"))
async def balance_command(message: types.Message):
    """Показать баланс пользователя"""
    user_id = str(message.from_user.id)
    balances = load_balances()
    balance = balances.get(user_id, 0)
    
    await message.answer(f"💰 Ваш баланс: {balance}⭐")

async def main():
    print("Бот запущен...")
    await dp.start_polling(bot)

if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
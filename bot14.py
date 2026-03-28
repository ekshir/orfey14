import asyncio
import logging
import random
import sqlite3
import os
from datetime import datetime, timedelta
from dotenv import load_dotenv
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import CommandStart
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession

# ================= ЗАГРУЗКА ПЕРЕМЕННЫХ ОКРУЖЕНИЯ =================
load_dotenv()
TOKEN = os.getenv('BOT_TOKEN')

if not TOKEN:
    raise ValueError("⚠️ Токен бота не найден! Проверьте файл .env")

# ================= НАСТРОЙКИ =================
DB_NAME = 'predictions.db'
COOLDOWN_HOURS = 12
ORPHEUS_CHANNEL = 'https://t.me/orphean_testament'

# 🌐 НАСТРОЙКИ ПРОКСИ (False = без прокси)
USE_PROXY = False
PROXY_URL = 'socks5://user:password@127.0.0.1:1080'

# ================= БАЗА ДАННЫХ =================
def init_db():
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            last_prediction_time TEXT,
            notified INTEGER DEFAULT 0
        )
    ''')
    conn.commit()
    conn.close()

def get_user_last_prediction(user_id):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute('SELECT last_prediction_time, notified FROM users WHERE user_id = ?', (user_id,))
    result = cursor.fetchone()
    conn.close()
    return result if result else None

def update_user_prediction_time(user_id, time_str):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute('''
        INSERT OR REPLACE INTO users (user_id, last_prediction_time, notified) 
        VALUES (?, ?, 0)
    ''', (user_id, time_str))
    conn.commit()
    conn.close()

def set_user_notified(user_id):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute('UPDATE users SET notified = 1 WHERE user_id = ?', (user_id,))
    conn.commit()
    conn.close()

# ================= ПРЕДСКАЗАНИЯ (60 поэтических строк) =================
PREDICTIONS = [
    "ты будешь в этом сне, до блеска обнажённая,\nдо ненависти, до бессилия — права.",
    "солнце самозванное постучится в дверь.\nно не открывай ему! видит бог, там — смерть.",
    "и быть опять: как баоцзы, как хлопок,\nсчастливый пар и лёгкий летний дождь.",
    "ты уронила нимб\nты статуя гуаньинь",
    "и обещаю бросить после третьей \"свечки\";\nтак пахнет переспевшей яблоней рассвет...",
    "голос любой\nстанет листком, отклеясь",
    "струнно заплакала нитка —\nозеро сшило песню",
    "и вдали от берегов всех\nлодка белая пропала",
    "а есть ли жизнь после смерти смерти?\nonko jotakin kuolleen kuoleman jälkeen?",
    "береги тепло молитвы алой.\nв темноте от солнца только губы.",
    "а почему б не вытащить \nкитов из человеков?",
    "слово, вставленное не на своё место,\nприложение к приложению\nк двадцати двум томам народных песен",
    "ударь по струнам, скальд, frá Siga, syni Óðins!\nведь он боится песен о любви.",
    "просто ночь, просто моря тихая скорбь;\nпросто в небе атлант, меняющий позу.",
    "кошмар это история, куда я вхожу нагим\nmea culpa моя фудзияма, моя хиросима",
    "я рисую тебе на лице веснушки,\nа они текут по щекам",
    "небо пахнет богом после бури;\nтолько бы хоть раз ещё вдохнуть.",
    "в белом море его яратама\nтонут их ятаганы",
    "и не убоялся пойти через сад,\nгде незнанье врастает в воздух",
    "видишь, как солнце входит\nв землю, как сердце — в мир?",
    "в гуще кофейной кружились планеты...\nмама сказала, мой дом — всё это.",
    "она похожа на стаю пушистых воробьёв\nв которой хочется проявиться и показаться",
    "нам — любить и тлеть, и только навсегда.\nвсё иссушит время, заберёт как дар.",
    "не забудь, прошу, \nпрозвенеть в июнь",
    "это машина размозжила тело бабочки,\nиль бабочка позволила себе разбиться?",
    "а сколько пропахших лавандой ночей они\nистро́гали пальцами, как бронза грубыми?",
    "моя кровь брусника, мне место в земле:\nизвне исторгать языка кислый стебль",
    "и под нежным северным солнцем —\nв светлое новое завтра",
    "все кохаку совершают харакири, пережив\nсвоих гейш и всякую сладость сакэ.",
    "так и я в голове сорвал уже сто концертов,\nа твои руки застыли замочком,\nне давая сорвать",
    "я вырвал листок из тетради\nи в белое вырастил дерево",
    "быть может только так и появляются в небе\nоблака, белогривые лошадки",
    "сидели и пели — наверное, летова.\nи сам уже летов бичом стал поэтому...",
    "ты говорил, что не перекопаем\nмы все песочницы — \n         такого быть не может.",
    "она растёт — угасая,\nона становится — камнем",
    "и ничто не кричит в опустевшей ночи,\nтолько свищет коса где-то в поле.",
    "послушать помолчать ногою постучать\nрасшаркаться как будто предо мной бочелли",
    "туда где бабушка готовила котлеты\nи радио шушукалось детсадом и асадовым",
    "и невидаль теперь не существует,\nи не..., и не..., и не... — их тоже нет",
    "в мире должен быть где-то снег неубранный,\nпо дорогам, как с облаков пряжа...",
    "мальчик мечтает уплыть в это море\nдалеко от плюющихся в спину камней",
    "и даже просто трение пальцев,\nрождая искру — стоит больше.",
    "а я вот жызнб живу.\nглупые какие-то вопросы",
    "серая чайка научилась летать\ncеной двух упавших с крыши",
    "потому, что я способен на такое,\nпускай и бесполезное, но всё же добро.",
    "слишком резко открыли малютке\nглаза на болезнь.",
    "бальзак и карельский бальзам,\nницше и полынное винишко",
    "а он давно и не смотрит в озеро\nчтоб своё вдруг лицо в отражении\nзаплаканным не увидеть",
    "и если от него так много пламени,\nзачем над головой держать его, ответь?",
    "ведь со мной не будет \nпоследней буквы алфавита,\nа значит, и этой войны.",
    "ещё один бэнд не доиграл свою музыку,\nи крутится дальше шар.",
    "где бы он ни был — я знаю — там тепло, \nпускай и по-прибойному грустно,\nпо-закатному тихо",
    "почему ты не боишься Кетцалькоатля,\nтанцующего в ночном небе всеми красками",
    "я упал за тобою в мир тысячи слёз\nстрижом или чайкой уставшей",
    "счастье живёт поцелуем меж рёберных арок,\nи умирает с последними искрами ног",
    "ну а кто-то будет помнить всё\nон будет помнить всё",
    "неподъёмен, надуман и пуст!\nбесконечно марселен и пруст!",
    "как туман нас накроет крыльями,\nкак вода всё сотрёт до линии",
    "люби сома за гладкий лоб,\nза то, что он почти коза.",
    "...если он когда-нибудь будет.\nтаково было завещание орфея."
]

# ================= КЛАВИАТУРЫ =================
def get_main_keyboard():
    """Главное меню (2 кнопки) — для новых пользователей"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✨ Воззвать к поэзии", callback_data="invoke_poetry")],
        [InlineKeyboardButton(text="📜 Прочесть завещание Орфея", url=ORPHEUS_CHANNEL)],
    ])
    return keyboard

def get_main_keyboard_after_prediction():
    """Главное меню (3 кнопки) — после получения предсказания"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✨ Воззвать к поэзии", callback_data="invoke_poetry")],
        [InlineKeyboardButton(text="📜 Прочесть завещание Орфея", url=ORPHEUS_CHANNEL)],
        [InlineKeyboardButton(text="🪙 Кинуть монетку в колодец", callback_data="toss_coin")],
    ])
    return keyboard

def get_instruction_keyboard():
    """Кнопки после инструкции"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🌙 Послание от музы", callback_data="get_prediction")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_start")],
    ])
    return keyboard

def get_back_keyboard():
    """Кнопка Назад"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_start")],
    ])
    return keyboard

def get_wait_keyboard():
    """Кнопки ожидания"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🌙 Ждать музу", callback_data="wait_muse")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_start")],
    ])
    return keyboard

# ================= ХЕНДЛЕРЫ =================
async def cmd_start(message: types.Message):
    """Приветственное сообщение"""
    user_id = message.from_user.id
    user_data = get_user_last_prediction(user_id)
    
    # Проверяем, получал ли пользователь предсказание
    if user_data and user_data[0]:
        last_time = datetime.fromisoformat(user_data[0])
        next_available_time = last_time + timedelta(hours=COOLDOWN_HOURS)
        now = datetime.now()
        
        if now >= next_available_time:
            # Таймер истёк — показываем уведомление
            if user_data[1] == 0:  # Если ещё не уведомляли
                await message.answer(
                    "🌟 <b>созерцатель! в хороводе светил взошла твоя звезда.</b>\n\n"
                    "<i>послушай, что музы снова хотят тебе сказать...</i>",
                    reply_markup=get_main_keyboard_after_prediction(),
                    parse_mode="HTML"
                )
                set_user_notified(user_id)
                return
    
    # Обычное меню
    await message.answer(
        "<b>Орфей приветствует тебя. куда в этот раз зовёт тебя сердце?</b>",
        reply_markup=get_main_keyboard(),
        parse_mode="HTML"
    )

async def handle_any_message(message: types.Message):
    """Обработчик всех текстовых сообщений"""
    await cmd_start(message)

async def invoke_poetry_callback(callback: types.CallbackQuery):
    """Проверка таймера ПЕРЕД инструкцией"""
    user_id = callback.from_user.id
    user_data = get_user_last_prediction(user_id)
    
    if user_data and user_data[0]:
        last_time = datetime.fromisoformat(user_data[0])
        next_available_time = last_time + timedelta(hours=COOLDOWN_HOURS)
        now = datetime.now()
        
        if now < next_available_time:
            time_left = next_available_time - now
            hours = int(time_left.total_seconds() // 3600)
            minutes = int((time_left.total_seconds() % 3600) // 60)
            
            await callback.message.answer(
                "🎭 <b>голос музы стих, струны её лиры не столь звонки.</b>\n\n"
                "поэзия звучит в сердце каждого, но она мимолётна, как ветер. "
                "быть может, она откроется вам позже?\n\n"
                f"⏳ <i>осталось: {hours} ч. {minutes} мин.</i>",
                reply_markup=get_wait_keyboard(),
                parse_mode="HTML"
            )
            await callback.answer()
            return
    
    # Показываем инструкцию
    await callback.message.answer(
        "🌙 <b>созерцатель!</b>\n\n"
        "в сумраке млечного пути опасно блуждать одному. "
        "стоя на перепутье, мудрецы порой обращались к звёздам; "
        "легендарный Орфей же всегда внимал голосу музы.\n\n"
        "поэзия — это всегда хождение через туман, бесконечный поиск. "
        "чего сейчас ищет ваше сердце? задайте музе вопрос, и пусть её речь откроется вам, "
        "как книга оракула. или же ваша душа ищет пристанища от вечных вопросов? "
        "тогда пусть метафоры говорят на вашем языке. ваш путь подобен циклу бабочки: "
        "вы сами вольны выбирать, кем обратиться.\n\n"
        "но помните! нельзя взывать к поэзии слишком часто. "
        "как луна сменяет солнце, так и музы сменяют друг друга в вечном танце красоты. "
        "и лишь раз в 12 часов путник волен войти в этот круг.",
        reply_markup=get_instruction_keyboard(),
        parse_mode="HTML"
    )
    await callback.answer()

async def get_prediction_callback(callback: types.CallbackQuery):
    """🔥 ПРОВЕРКА ТАЙМЕРА ПЕРЕД ВЫДАЧЕЙ ПРЕДСКАЗАНИЯ"""
    user_id = callback.from_user.id
    user_data = get_user_last_prediction(user_id)
    
    # 🔍 ПОВТОРНАЯ ПРОВЕРКА — защита от повторного получения
    if user_data and user_data[0]:
        last_time = datetime.fromisoformat(user_data[0])
        next_available_time = last_time + timedelta(hours=COOLDOWN_HOURS)
        now = datetime.now()
        
        if now < next_available_time:
            time_left = next_available_time - now
            hours = int(time_left.total_seconds() // 3600)
            minutes = int((time_left.total_seconds() % 3600) // 60)
            
            await callback.message.answer(
                "🎭 <b>голос музы стих, струны её лиры не столь звонки.</b>\n\n"
                "поэзия звучит в сердце каждого, но она мимолётна, как ветер. "
                "быть может, она откроется вам позже?\n\n"
                f"⏳ <i>осталось: {hours} ч. {minutes} мин.</i>",
                reply_markup=get_wait_keyboard(),
                parse_mode="HTML"
            )
            await callback.answer()
            return
    
    # Записываем время и выдаём предсказание
    update_user_prediction_time(user_id, datetime.now().isoformat())
    prediction = random.choice(PREDICTIONS)
    
    await callback.message.answer(
        "🌙 <b>муза шепчет:</b>\n\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"<i>{prediction}</i>\n"
        "━━━━━━━━━━━━━━━━━━━━\n\n"
        "✨ <i>сохрани эти строки в сердце.</i>",
        reply_markup=get_back_keyboard(),
        parse_mode="HTML"
    )
    await callback.answer()

async def toss_coin_callback(callback: types.CallbackQuery):
    """🆕 Кнопка «Кинуть монетку в колодец» — заглушка (пока без ссылки)"""
    await callback.message.answer(
        "🪙 <b>колодец молчит...</b>\n\n"
        "<i>скоро здесь откроется что-то особенное.</i>\n\n"
        "🌙 <i>орфей готовит сюрприз для тебя.</i>",
        reply_markup=get_back_keyboard(),
        parse_mode="HTML"
    )
    await callback.answer()

async def wait_muse_callback(callback: types.CallbackQuery):
    """Ответ на кнопку Ждать музу"""
    await callback.message.answer(
        "🕊️ <i>Эвтерпа спустится к вам, когда пробьёт час.</i>",
        reply_markup=get_back_keyboard(),
        parse_mode="HTML"
    )
    await callback.answer()

async def back_to_start_callback(callback: types.CallbackQuery):
    """Возврат в главное меню"""
    await cmd_start(callback.message)
    await callback.answer()

# ================= ЗАПУСК =================
async def main():
    init_db()
    
    if USE_PROXY:
        print(f"🌐 Подключение через прокси: {PROXY_URL}")
        session = AiohttpSession(proxy=PROXY_URL)
        bot = Bot(token=TOKEN, session=session, default=DefaultBotProperties(parse_mode="HTML"))
    else:
        print("🔌 Подключение без прокси (напрямую)")
        bot = Bot(token=TOKEN, default=DefaultBotProperties(parse_mode="HTML"))
    
    dp = Dispatcher()
    
    dp.message.register(cmd_start, CommandStart())
    dp.message.register(handle_any_message)
    dp.callback_query.register(invoke_poetry_callback, F.data == "invoke_poetry")
    dp.callback_query.register(get_prediction_callback, F.data == "get_prediction")
    dp.callback_query.register(toss_coin_callback, F.data == "toss_coin")
    dp.callback_query.register(wait_muse_callback, F.data == "wait_muse")
    dp.callback_query.register(back_to_start_callback, F.data == "back_to_start")
    
    print("🌙 Бот Орфея запущен! Напишите ему в Телеграм.")
    await dp.start_polling(bot)

if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("🛑 Бот остановлен")
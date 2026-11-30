import os
import asyncio
import tempfile
import yt_dlp
import ffmpeg
from aiogram import Bot, Dispatcher, Router, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, FSInputFile

# Берем токен из переменных окружения (зададим его на хостинге)
BOT_TOKEN = os.environ.get("BOT_TOKEN")
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()
router = Router()
dp.include_router(router)

user_last_video = {}

def download_tiktok(url: str, output_path: str):
    ydl_opts = {
        'format': 'mp4',
        'outtmpl': output_path,
        'quiet': True,
        'no_warnings': True,
    }
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        ydl.download([url])

def convert_to_video_note(input_path: str, output_path: str):
    probe = ffmpeg.probe(input_path)
    video_stream = next(s for s in probe["streams"] if s["codec_type"] == "video")
    w = int(video_stream["width"])
    h = int(video_stream["height"])
    
    crop_size = min(w, h)
    x_offset = (w - crop_size) // 2
    y_offset = (h - crop_size) // 2
    
    (
        ffmpeg
        .input(input_path)
        .filter("crop", crop_size, crop_size, x_offset, y_offset)
        .filter("scale", 640, 640)
        .output(output_path, vcodec="libx264", acodec="aac", format="mp4", t=59)
        .overwrite_output()
        .run(capture_stdout=True, capture_stderr=True)
    )

@router.message(F.text.regexp(r'https?://(www\.)?(tiktok\.com|vt\.tiktok\.com)/'))
async def handle_tiktok_link(message: Message):
    url = message.text.strip()
    user_id = message.from_user.id
    status_msg = await message.answer("⏳ Скачивание видео TikTok...")

    temp_dir = tempfile.gettempdir()
    temp_input = os.path.join(temp_dir, f"tt_{user_id}_{message.message_id}.mp4")

    try:
        await asyncio.to_thread(download_tiktok, url, temp_input)
        user_last_video[user_id] = temp_input

        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔘 Преобразовать в кружок", callback_data="make_circle")]
        ])

        video_file = FSInputFile(temp_input)
        await message.answer_video(
            video=video_file,
            caption="✅ Видео успешно скачано!\nНажмите кнопку ниже, чтобы преобразовать в кружок.",
            reply_markup=keyboard
        )
        await status_msg.delete()

    except Exception as e:
        await status_msg.edit_text(f"❌ Ошибка загрузки: {str(e)}")
        if os.path.exists(temp_input):
            os.remove(temp_input)

@router.callback_query(F.data == "make_circle")
async def handle_make_circle(callback: CallbackQuery):
    user_id = callback.from_user.id
    input_path = user_last_video.get(user_id)

    if not input_path or not os.path.exists(input_path):
        await callback.answer("Исходное видео не найдено, пожалуйста, отправьте ссылку заново.", show_alert=True)
        return

    await callback.message.edit_caption(caption="🔄 Преобразование в кружок, подождите...")
    output_path = input_path.replace(".mp4", "_circle.mp4")

    try:
        await asyncio.to_thread(convert_to_video_note, input_path, output_path)
        circle_file = FSInputFile(output_path)
        await callback.message.answer_video_note(video_note=circle_file)
        await callback.message.edit_reply_markup(reply_markup=None)
    except Exception as e:
        await callback.message.answer(f"❌ Ошибка преобразования: {str(e)}")
    finally:
        if os.path.exists(output_path):
            os.remove(output_path)
        await callback.answer()

async def main():
    print("Бот запущен...")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())

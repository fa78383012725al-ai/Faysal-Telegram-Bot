import asyncio
import logging
import re
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, ContextTypes, filters
import aiohttp
import io
import os
from typing import List, Dict, Tuple\n\n# رمز التوكن الخاص بالبوت (يتم جلبه من متغيرات البيئة)\nTOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")

# تمكين التسجيل
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

from new_files_data import files_database\n# تم استبدال قاعدة البيانات القديمة بقاعدة البيانات الجديدة المستخرجة من الملف النصي\n\n# ========== محرك البحث الذكي ==========
class SmartSearchEngine:
    def __init__(self):
        self.stop_words = {"في", "من", "الى", "على", "عن", "ان", "أن", "هل", "ما", "ماذا", "كيف", 
                          "لماذا", "أين", "متى", "كم", "هذا", "هذه", "هؤلاء", "ذلك", "تلك", "أولئك",
                          "انا", "نحن", "هو", "هي", "هم", "هن", "انت", "انتم", "انتن", "أنا", "نحن",
                          "يكون", "كان", "يكون", "صار", "أصبح", "ظل", "بات", "ما زال", "ما انفك",
                          "ليس", "لا", "لم", "لن", "إن", "إذا", "لو", "لولا", "لكن", "بل", "ف", "و",
                          "أو", "ثم", "حتى", "أم", "إما", "خلا", "عدا", "حاشا", "ممكن", "يعمل", "لي",
                          "تصمم", "عمل", "تصميم", "ابغى", "اريد", "عندك", "عندي", "لديك", "لدي",
                          "ال", "وال", "بال", "كال", "فل", "ول", "فس", "وس", "بس", "ك"}
    
    def clean_text(self, text: str) -> str:
        """تنظيف النص من التشكيل والأحرف الخاصة"""
        text = text.lower()
        # إزالة التشكيل
        text = re.sub(r'[\u064b-\u0652]', '', text)
        # إزالة علامات الترقيم
        text = re.sub(r'[^\w\s]', ' ', text)
        # إزالة الأرقام
        text = re.sub(r'\d+', '', text)
        return text
    
    def tokenize(self, text: str) -> List[str]:
        """تقطيع النص إلى كلمات"""
        words = text.split()
        # إزالة الكلمات الشائعة
        words = [w for w in words if w not in self.stop_words and len(w) > 1]
        return words
    
    def search(self, query: str, files: List[Dict]) -> List[Dict]:
        """البحث عن الملفات المناسبة بناء على الاستعلام"""
        query = self.clean_text(query)
        query_words = self.tokenize(query)
        
        if not query_words:
            return []
        
        results = []
        
        for file in files:
            score = 0
            file_name = self.clean_text(file["name"])
            file_keywords = [self.clean_text(kw) for kw in file.get("keywords", [])]
            
            # البحث في اسم الملف
            for word in query_words:
                if word in file_name:
                    score += 3  # وزن أعلى إذا كانت الكلمة في اسم الملف
            
            # البحث في الكلمات المفتاحية
            for word in query_words:
                for keyword in file_keywords:
                    if word in keyword or keyword in word:
                        score += 2
            
            # البحث في نوع الملف
            if "word" in query and file["type"] == "word":
                score += 1
            elif "pdf" in query and file["type"] == "pdf":
                score += 1
            
            if score > 0:
                results.append({
                    "file": file,
                    "score": score,
                    "matched_words": query_words
                })
        
        # ترتيب النتائج حسب النقاط
        results.sort(key=lambda x: x["score"], reverse=True)
        
        # إرجاع أفضل 5 نتائج فقط
        return results[:5]

# ========== وظائف البوت ==========
search_engine = SmartSearchEngine()

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """بدء البوت"""
    welcome_text = """
👋 *مرحباً بك في البوت الذكي لتصميم الملفات التعليمية!*

📚 *كيف يعمل البوت:*
1. أرسل لي وصفاً للملف الذي تريده
2. سأبحث عن الملف المناسب لك
3. سأرسل لك الملف مباشرة

💡 *أمثلة على الطلبات:*
• "أريد ملف مقاييس التقدير للمدارس"
• "ابغى ملف الخطة التشغيلية"
• "عندك ملف مجتمعات التعلم المهنية؟"
• "أحتاج سجل متابعة غياب الطلاب"
• "أرغب في ملف الأداء الوظيفي للمعلمين"

🔍 *يمكنك أيضاً:*
• البحث بالكلمات المفتاحية
• طلب ملفات Word أو PDF
• استخدام /help للمساعدة

🚀 *أرسل لي طلبك الآن!*
"""
    
    await update.message.reply_text(welcome_text, parse_mode='Markdown')

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """معالجة الرسائل النصية والبحث عن الملفات"""
    user_message = update.message.text
    user_id = update.effective_user.id
    username = update.effective_user.username or update.effective_user.first_name
    
    logger.info(f"رسالة من {username} ({user_id}): {user_message}")
    
    # عرض رسالة الانتظار
    wait_msg = await update.message.reply_text("🔍 *جاري البحث عن الملف المناسب لك...*", parse_mode='Markdown')
    
    # البحث عن الملفات المناسبة
    search_results = search_engine.search(user_message, files_database)
    
    if not search_results:
        # إذا لم توجد نتائج
        await wait_msg.edit_text(
            "❌ *لم أجد ملفاً يتطابق مع طلبك.*\n\n"
            "💡 *نصائح للبحث:*\n"
            "• استخدم كلمات مفتاحية محددة\n"
            "• حاول وصف الملف بدقة أكثر\n"
            "• تأكد من صحة الكلمات\n\n"
            "📋 *يمكنك محاولة:*\n"
            "• 'مقاييس التقدير للمدارس'\n"
            "• 'خطة الأداء الوظيفي'\n"
            "• 'سجل متابعة المعلمين'",
            parse_mode='Markdown'
        )
        return
    
    # عرض النتائج
    if len(search_results) == 1:
        # إذا كان هناك نتيجة واحدة فقط، أرسلها مباشرة
        best_match = search_results[0]["file"]
        await send_file(update, context, best_match, wait_msg)
    else:
        # إذا كانت هناك عدة نتائج، اعرض قائمة للاختيار
        await show_search_results(update, search_results, wait_msg, user_message)

async def show_search_results(update: Update, results: List[Dict], wait_msg, original_query: str):
    """عرض نتائج البحث للمستخدم للاختيار"""
    keyboard = []
    
    for i, result in enumerate(results):
        file_data = result["file"]
        score = result["score"]
        
        # تقصير اسم الملف إذا كان طويلاً
        display_name = file_data["name"]
        if len(display_name) > 40:
            display_name = display_name[:37] + "..."
        
        # إضافة النسبة المئوية للتوافق
        percentage = min(score * 10, 100)
        
        button_text = f"📄 {display_name} ({percentage}%)"
        keyboard.append([InlineKeyboardButton(button_text, callback_data=f"send_{file_data['id']}")])
    
    # زر للبحث مرة أخرى
    keyboard.append([InlineKeyboardButton("🔍 بحث مرة أخرى", callback_data="search_again")])
    
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    result_text = f"🔍 *وجدت {len(results)} نتيجة لطلبك:*\n\n"
    result_text += f"*طلبك:* `{original_query}`\n\n"
    result_text += "*النتائج:*\n"
    
    for i, result in enumerate(results):
        file_data = result["file"]
        score = result["score"]
        percentage = min(score * 10, 100)
        result_text += f"{i+1}. {file_data['name']} - *توافق {percentage}%*\n"
    
    result_text += "\n✅ *اختر الملف المناسب من القائمة:*"
    
    await wait_msg.edit_text(result_text, reply_markup=reply_markup, parse_mode='Markdown')

async def send_file(update: Update, context: ContextTypes.DEFAULT_TYPE, file_data: Dict, wait_msg=None):
    """إرسال الملف للمستخدم"""
    try:
        file_name = file_data["name"]
        file_url = file_data["url"]
        
        if wait_msg:
            await wait_msg.edit_text(f"⏳ *جاري تحميل:*\n`{file_name}`\n\nيرجى الانتظار...", parse_mode='Markdown')
        else:
            await update.callback_query.answer()
            await update.callback_query.edit_message_text(f"⏳ *جاري تحميل:*\n`{file_name}`\n\nيرجى الانتظار...", parse_mode='Markdown')
        
        # تحميل الملف
        timeout = aiohttp.ClientTimeout(total=30)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get(file_url) as response:
                if response.status == 200:
                    content = await response.read()
                    
                    # إرسال الملف
                    if file_data["type"] == "pdf":
                        await context.bot.send_document(
                            chat_id=update.effective_chat.id,
                            document=io.BytesIO(content),
                            filename=f"{file_name}.pdf",
                            caption=f"✅ *{file_name}*\n\nتم العثور على الملف المناسب وإرساله بنجاح! 📚",
                            parse_mode='Markdown'
                        )
                    elif file_data["type"] == "word":
                        await context.bot.send_document(
                            chat_id=update.effective_chat.id,
                            document=io.BytesIO(content),
                            filename=f"{file_name}.docx",
                            caption=f"✅ *{file_name}*\n\nتم العثور على الملف المناسب وإرساله بنجاح! 📝",
                            parse_mode='Markdown'
                        )
                    
                    # عرض خيارات إضافية
                    keyboard = [
                        [InlineKeyboardButton("🔍 بحث جديد", callback_data="new_search"),
                         InlineKeyboardButton("📋 عرض الكل", callback_data="show_all")],
                        [InlineKeyboardButton("ℹ️ المساعدة", callback_data="help")]
                    ]
                    reply_markup = InlineKeyboardMarkup(keyboard)
                    
                    await context.bot.send_message(
                        chat_id=update.effective_chat.id,
                        text="🎉 *تم إرسال الملف بنجاح!*\n\nماذا تريد أن تفعل الآن؟",
                        reply_markup=reply_markup,
                        parse_mode='Markdown'
                    )
                    
                else:
                    error_msg = f"❌ فشل في تحميل الملف. رمز الخطأ: {response.status}"
                    if wait_msg:
                        await wait_msg.edit_text(error_msg)
                    else:
                        await update.callback_query.edit_message_text(error_msg)
                        
    except Exception as e:
        logger.error(f"خطأ في إرسال الملف: {e}")
        error_msg = f"❌ حدث خطأ أثناء التحميل:\n\n`{str(e)}`"
        if wait_msg:
            await wait_msg.edit_text(error_msg)
        else:
            await update.callback_query.edit_message_text(error_msg)

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """معالجة النقر على الأزرار"""
    query = update.callback_query
    data = query.data
    
    if data.startswith("send_"):
        # إرسال ملف محدد
        file_id = int(data.split("_")[1])
        file_data = next((f for f in files_database if f["id"] == file_id), None)
        
        if file_data:
            await send_file(update, context, file_data)
        else:
            await query.answer("❌ الملف غير موجود", show_alert=True)
    
    elif data == "search_again":
        # البحث مرة أخرى
        await query.edit_message_text(
            "🔍 *أرسل لي وصف الملف الذي تبحث عنه:*\n\n"
            "مثال: 'أريد ملف الخطة التشغيلية للمدرسة'",
            parse_mode='Markdown'
        )
    
    elif data == "new_search":
        # بحث جديد
        await query.edit_message_text(
            "🔍 *أرسل لي وصف الملف الذي تبحث عنه:*\n\n"
            "أنا هنا لمساعدتك في العثور على الملف المناسب!",
            parse_mode='Markdown'
        )
    
    elif data == "show_all":
        # عرض جميع الملفات
        await show_all_files(query)
    
    elif data == "help":
        # عرض المساعدة
        await show_help(query)

async def show_all_files(query):
    """عرض جميع الملفات المتاحة"""
    keyboard = []
    
    # تجميع الملفات حسب النوع
    pdf_files = [f for f in f["type"] == "pdf"]
    word_files = [f for f in files_database if f["type"] == "word"]
    
    # زر لعرض ملفات PDF
    if pdf_files:
        keyboard.append([InlineKeyboardButton(f"📁 ملفات PDF ({len(pdf_files)})", callback_data="show_pdf")])
    
    # زر لعرض ملفات Word
    if word_files:
        keyboard.append([InlineKeyboardButton(f"📄 ملفات Word ({len(word_files)})", callback_data="show_word")])
    
    # زر البحث
    keyboard.append([InlineKeyboardButton("🔍 بحث ذكي", callback_data="smart_search")])
    
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await query.edit_message_text(
        f"📚 *جميع الملفات المتاحة:*\n\n"
        f"• 📁 ملفات PDF: {len(pdf_files)} ملف\n"
        f"• 📄 ملفات Word: {len(word_files)} ملف\n\n"
        f"اختر التصنيف الذي تريده:",
        reply_markup=reply_markup,
        parse_mode='Markdown'
    )

async def show_help(query):
    """عرض رسالة المساعدة"""
    help_text = """
🆘 *كيفية استخدام البوت الذكي:*

1️⃣ *البحث الذكي:*
   - أرسل وصفاً للملف الذي تريده
   - مثال: "أحتاج ملف مقاييس التقدير"
   - البوت سيفهم طلبك ويبحث عن الأنسب

2️⃣ *الكلمات المفتاحية الشائعة:*
   - مقاييس التقدير
   - الخطة التشغيلية
   - الأداء الوظيفي
   - مجتمعات التعلم
   - متابعة المعلمين
   - سجلات الإدارة

3️⃣ *للبحث الدقيق:*
   - استخدم كلمات محددة
   - اذكر نوع الملف (PDF أو Word)
   - صف الغرض من الملف

4️⃣ *الأوامر المتاحة:*
   - /start - بدء البوت
   - بحث ذكي - فقط اكتب طلبك!

🔧 *للإبلاغ عن مشكلة:* 
   يمكنك التواصل مع المطور.
"""
    
    keyboard = [
        [InlineKeyboardButton("🔍 ابدأ البحث", callback_data="smart_search"),
         InlineKeyboardButton("📋 عرض الكل", callback_data="show_all")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await query.edit_message_text(help_text, reply_markup=reply_markup, parse_mode='Markdown')

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """أمر المساعدة"""
    await show_help(update.message)

# ========== الدالة الرئيسية ==========def main():\n    """تشغيل البوت"""\n    TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")    
    try:
        # إنشاء التطبيق
        application = Application.builder().token(TOKEN).build()
        
        # إضافة المعالجات
        application.add_handler(CommandHandler("start", start))
        application.add_handler(CommandHandler("help", help_command))
        application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
        application.add_handler(CallbackQueryHandler(button_handler))
        
        # تشغيل البوت
        print("=" * 60)
        print("🤖 *البوت الذكي لفهم طلبات الملفات التعليمية*")
        print("🧠 النظام: Termux - البحث الذكي باللغة العربية")
        print("📊 قاعدة البيانات: 57 ملف (PDF + Word)")
        print("🔍 محرك البحث: فهم النصوص الطبيعية")
        print("🟢 البوت يعمل الآن وجاهز للاستقبال...")
        print("=" * 60)
        
        application.run_polling(allowed_updates=Update.ALL_TYPES)
        
    except Exception as e:
        print(f"❌ فشل في تشغيل البوت: {e}")
        logger.error(f"فشل في تشغيل البوت: {e}")

if __name__ == '__main__':
    main()
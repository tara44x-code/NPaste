<p align="center">
  <img src="assets/icon.png" width="140" alt="NeonPaste icon">
</p>

<h1 align="center">NeonPaste ⚡</h1>

<p align="center">
  احفظ نصوصك، انطي كل نص اختصار، والصقه بأي برنامج بضغطة وحدة.<br>
  Save text snippets, bind each to a hotkey, paste them anywhere.
</p>

---

## ✨ المميزات

- قائمة مواضيع (نصوص) تضيفها وتعدلها وتحذفها، وبيها بحث.
- كل موضوع إله اختصار، مثل `Ctrl + Alt + 1`.
- يلصق بمكان المؤشر بأي برنامج: Word و Excel والمتصفح وواتساب وغيرها.
- يرجع الحافظة مثل ما چانت بعد اللصق.
- يدعم العربي والنصوص متعددة الأسطر.
- يشتغل بالخلفية جنب الساعة، وتگدر توقفه مؤقتاً.
- خيار التشغيل التلقائي وية الويندوز.
- واجهة نيون داكنة.

## 🚀 التشغيل من الكود

```bash
pip install -r requirements.txt
python main.py
```

## 📦 تحويله لملف exe

شغّل `build.bat`، والملف يطلع بمسار `dist\NeonPaste.exe`.

أو خلي GitHub يبنيه إلك: من تسوي tag مثل `v1.0.0`، يطلع الـ exe تلقائياً بصفحة **Releases**.

```bash
git tag v1.0.0
git push origin v1.0.0
```

## ⌨️ طريقة الاستخدام

1. اضغط **＋ موضوع جديد**.
2. اكتب العنوان والنص.
3. اضغط **سجّل اختصار**، وبعدين اضغط الاختصار اللي تريده (مثلاً `Ctrl + Alt + 5`).
4. اضغط **حفظ** (أو `Ctrl + S`).
5. روح لأي برنامج، حط المؤشر، واضغط الاختصار.

> 💡 **ملاحظة:** الأفضل تستخدم `Ctrl + Alt + رقم` بدل `Ctrl + رقم`، لأن `Ctrl + 1` محجوز بـ Excel و Word.

> ⚠️ إذا البرنامج اللي تلصق بيه شغال كمسؤول (Run as administrator)، لازم NeonPaste هم يشتغل كمسؤول.

## 🗂 هيكل المشروع

```
NPaste/
├── main.py                 # نقطة التشغيل
├── neonpaste/
│   ├── ui.py               # الواجهة (customtkinter)
│   ├── theme.py            # ألوان النيون
│   ├── storage.py          # حفظ المواضيع (JSON)
│   ├── hotkeys.py          # تسجيل والتقاط الاختصارات
│   ├── paster.py           # اللصق وإرجاع الحافظة
│   ├── tray.py             # الأيقونة جنب الساعة
│   └── system.py           # التشغيل وية الويندوز + نسخة وحدة
├── assets/icon.ico|png
├── tools/make_icon.py      # يولّد الأيقونة
├── build.bat
└── .github/workflows/build.yml
```

المواضيع تنحفظ بـ `%APPDATA%\NeonPaste\snippets.json`.

## 📄 License

MIT

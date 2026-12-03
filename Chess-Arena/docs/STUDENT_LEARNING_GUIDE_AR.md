# دراسة المشروع

1. اقرأ `app/__init__.py` لفهم المصنع والإضافات والـ Blueprints.
2. راجع `app/models.py` و`migrations/`. يحوّل ORM الصفوف إلى كائنات،
   وتحافظ الترحيلات على تطور المخطط.
3. نفّذ مباراة محلية واقرأ `app/gameplay.py`. يعيد الخادم بناء الرقعة من
   FEN الابتدائي وحركات UCI ليحافظ على تاريخ التكرار. تُشتق SAN وPGN من التاريخ.
4. قارن REST في `app/api.py` مع `app/realtime.py`. طلبات HTTP ذوات الأثر
   تتطلب رمز CSRF. تتلقى الجلسة الموثقة أحداث تحديث Socket.IO. رقم الإصدار
   يرفض الحركة التي بُنيت على حالة قديمة.
5. تتبع `app/engine.py`. يعكس Negamax نتيجة كل مستوى لأن الخصم يحاول
   تحسين نتيجته. تقطع Alpha–Beta الفروع التي لا تغيّر القرار. يحد تعميق
   البحث التدريجي من زمن الانتظار. استخدم UCI لتجربة Stockfish المثبّت محلياً.
6. راجع `desktop/desktop_launcher.py`. التطبيق يغلف الواجهة نفسها
   بخادم محلي على loopback أو يتصل بعنوان HTTPS الذي تضبطه.
7. شغّل pytest ثم راجع ملفات GitHub Actions وDocker ودليل النشر.
   جرّب تطوير ميزة في فرع Git مستقل، واكتب اختباراً قبل الدمج.

## تدفق الحركة

```mermaid
sequenceDiagram
    participant P as اللاعب
    participant F as Flask
    participant D as قاعدة البيانات
    participant O as الخصم
    P->>F: حركة UCI وإصدار المباراة
    F->>D: قراءة الحالة
    alt الحركة قانونية وفي الدور
        F->>D: حفظ الحركة والنتيجة
        F-->>O: تحديث Socket.IO
        F-->>P: حالة الرقعة
    else الطلب مرفوض
        F-->>P: خطأ HTTP
    end
```

## علاقات البيانات

```mermaid
erDiagram
    USER o|--o{ GAME : plays_white
    USER o|--o{ GAME : plays_black
    USER {
        int id PK
        string name UK
        string password
        string role
        int rating
        int peak
    }
    GAME {
        string id PK
        int white FK
        int black FK
        string start_fen
        json moves
        int version
        string result
    }
```

`User.password` تجزئة Werkzeug. `Game.owner` معرّف ضيف أو حساب يملك المباراة
المحلية. `moves` مصفوفة UCI مرتبة. `turn_start` توقيت الخادم بالثواني منذ Unix epoch،
و`white_clock` و`black_clock` رصيد الساعتين عند آخر تبديل للدور. `successor`
مرجع إلى مباراة الإعادة. `version` مؤشر كتابة متزايد.

## المطابقة

```mermaid
flowchart TD
    A["ابحث بالإعدادات المحددة"] --> B{"يوجد لاعب ينتظر؟"}
    B -->|نعم| C["احفظ الخصم وابدأ الساعة"]
    B -->|لا| D["احفظ غرفة الانتظار"]
    C --> E["أرسل الحالة إلى الحسابين"]
    D --> F["انتظر الخصم أو الإلغاء"]
```

## تمارين

- أضف سجلاً تاريخياً لتغير التصنيف بمفتاح فريد لكل لاعب ومباراة.
- قارن عدد العقد التي يزورها المحرك مع ترتيب الحركات وبدونه.
- جرّب استبدال القفل المحلي بقفل معاملات PostgreSQL واختبر طلبين متزامنين.

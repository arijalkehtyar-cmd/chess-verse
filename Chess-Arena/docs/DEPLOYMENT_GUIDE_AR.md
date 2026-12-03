# نشر Chess Arena على Ubuntu

## إعداد خدمة النظام

1. أنشئ مستخدم خدمة باسم `chess-arena`، وانسخ المشروع إلى `/opt/chess-arena`.
   أنشئ بيئة `.venv` بواسطة Python 3.12 وثبّت `requirements.txt`.
   امنح مستخدم الخدمة صلاحية قراءة المشروع والكتابة إلى مجلد `instance`.
2. أنشئ قاعدة PostgreSQL ومستخدماً خاصاً بها. أنشئ `/etc/chess-arena.env`
   بصلاحية 0600. اضبط `ARENA_ENV=production` و`TRUST_PROXY=1` و
   `DATABASE_URL=postgresql+psycopg://...` و`SECRET_KEY`. يمكنك توليد القيمة
   عبر `python -c "import secrets; print(secrets.token_hex(32))"`.
3. حمّل القيم إلى بيئة تنفيذ أمر الترحيل وفق طريقة إدارة الأسرار لديك.
   نفّذ `./.venv/bin/flask --app wsgi db upgrade` كمستخدم الخدمة من مجلد المشروع.
   لإنشاء مدير استخدم `./.venv/bin/flask --app wsgi create-admin USERNAME`.
4. ثبّت `deployment/chess-arena.service` في `/etc/systemd/system/`.
   نفّذ `sudo systemctl daemon-reload` ثم
   `sudo systemctl enable --now chess-arena`. تحقق من
   `curl --fail http://127.0.0.1:8000/health` واقرأ السجلات بواسطة
   `journalctl -u chess-arena`.

## النطاق وWebSocket

وجّه سجل DNS إلى خادمك. استبدل `chess.example.com` في `deployment/nginx.conf`
بالنطاق، وثبّت الملف تحت `/etc/nginx/conf.d/`. تأكد من صحة تهيئة Nginx
عبر `sudo nginx -t` ثم أعد تحميله. استخرج شهادة وأضف HTTPS عبر
`sudo certbot --nginx -d chess.example.com`. تحقق من تجديدها.
تمرر التهيئة ترقية WebSocket إلى Gunicorn وتحدد عنوان العميل والبروتوكول.
افتح 80 و443 للخادم وأبق منفذ Gunicorn على loopback.

## بديل Docker Compose

اضبط `SECRET_KEY` و`DB_PASSWORD` و`DATABASE_URL` في ملف بيئة Compose
بصلاحية مقيدة. استخدم المضيف `db` واسمَي قاعدة البيانات والمستخدم `arena`.
طبّق ترميز URL لكلمة المرور في عنوان الاتصال عند الحاجة. شغّل
`docker compose up -d --build`، ثم طبّق إعداد Nginx وHTTPS نفسه.
تشغّل خدمة التطبيق الترحيلات قبل بدء Gunicorn.

## الصيانة

استخدم `pg_dump -Fc` للنسخ الاحتياطي، واحفظه خارج الخادم واختبر استعادته
في قاعدة مستقلة بواسطة `pg_restore`. راجع `docker compose logs arena`
أو سجلات systemd. يستخدم التطبيق عاملاً واحداً لأن قفل تحديث المباراة
وقناة بث Socket.IO محليان للعملية. يتطلب التوسع إلى أكثر من عامل قفلاً
معاملاتياً أو قفلاً موزعاً، وتنسيق مراقبة الساعات، وقناة بث Redis وموزعاً
يدعم الالتصاق بالجلسة. Redis وحده لا يحقق هذه المتطلبات.

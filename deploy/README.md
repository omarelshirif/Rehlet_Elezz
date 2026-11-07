# تشغيل المنصة على سيرفر

الخطوات لسيرفر Ubuntu، والمنصة في `/opt/rehlet/app`. استبدل `example.com` بالدومين في `nginx.conf` وملف الإعدادات.

## 1. تجهيز السيرفر

```bash
sudo apt install nginx postgresql redis-server python3-venv certbot python3-certbot-nginx rsync
sudo adduser --system --group --home /opt/rehlet rehlet
sudo -u postgres createuser --pwprompt rehlet
sudo -u postgres createdb --owner=rehlet rehlet
```

Node.js مطلوب بإصدار يدعمه Next.js 16.

## 2. الباك إند

```bash
cd /opt/rehlet/app
python3 -m venv venv
venv/bin/pip install -r requirements.txt
cp deploy/env.production.example .env   # واملأ القيم
venv/bin/python manage.py migrate
venv/bin/python manage.py collectstatic --noinput
```

## 3. الموقع

```bash
cd /opt/rehlet/app/frontend
# انسخ القيم الثلاث من آخر deploy/env.production.example إلى .env.production
npm ci
npm run build
```

## 4. التشغيل

```bash
sudo cp deploy/rehlet-backend.service deploy/rehlet-frontend.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now rehlet-backend rehlet-frontend
sudo cp deploy/nginx.conf /etc/nginx/sites-enabled/rehlet
sudo certbot --nginx -d example.com
sudo systemctl reload nginx
```

## 5. النسخ الاحتياطي

```bash
chmod +x deploy/backup.sh
# ثم أضف السطر الموجود في أول الملف إلى crontab الخاص بالمستخدم rehlet
```

جرّب استرجاع نسخة مرة على الأقل قبل الاعتماد عليها، وانسخها لجهاز تاني.

## نقل البيانات من الجهاز الحالي

```bash
venv/bin/python manage.py dumpdata --natural-foreign --exclude contenttypes --exclude auth.permission -o data.json
# على السيرفر، بعد migrate:
venv/bin/python manage.py loaddata data.json
```

وانقل مجلد `media` كما هو.

## مهم

- **Next.js يكلّم Django مباشرة** (`API_BASE_URL=http://127.0.0.1:8000/api`). لو مرّ من nginx هيبان كل الزوار IP واحد، وحد الطلبات هيقفل الدخول على الكل.
- **Django و Next.js لازم يسمعوا على `127.0.0.1` بس**، وإلا أي حد يقدر يزوّر هيدر الـ IP.
- **السحب الأول على PostgreSQL:** راقب أول تشغيل، لأن PostgreSQL بيطبق حدود طول الحقول اللي SQLite بيتجاهلها.

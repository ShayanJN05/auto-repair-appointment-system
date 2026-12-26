# سامانه هوشمند نوبت‌دهی تعمیرگاه خودرو (Auto Repair Shop Appointment System)

پروژه درس **آزمایشگاه مهندسی نرم‌افزار** — پیاده‌سازی کامل (Full-Stack) منطبق بر مستندات میان‌ترم شامل **SRS (IEEE 830)**، نمودارهای **UML 2.5** (Use Case، Activity، Class، Sequence) و معماری پایگاه داده رابطه ای (**3NF & Single-Table Inheritance**).

---

## معماری و اصول مهندسی نرم‌افزار پیاده‌سازی‌شده

| اصل مهندسی نرم‌افزار | محل و نحوه پیاده‌سازی در پروژه |
|---|---|
| **Layered Architecture** | تفکیک کامل به لایه‌های `routers` (کنترلر)، `services` (منطق کسب‌وکار)، `repositories` (دسترسی داده)، `models` (دامنه و ORM)، `schemas` (DTO) و `gateways` |
| **Single-Table Inheritance (OOP)** | کلاس پایه `User` و چهار زیرکلاس `Customer`، `Receptionist`، `Mechanic` و `Admin` در `backend/models/user.py` منطبق بر جدول `users` |
| **Repository & Adapter Patterns** | ایزوله‌سازی کوئری‌ها در `backend/repositories/` و تعریف واسط‌های انتزاعی `AbstractSMSGateway` و `AbstractPaymentGateway` در `backend/gateways/` |
| **Concurrency Control (NFR-02)** | قفل‌گذاری اختصاصی برای هر بازه زمانی (`SlotLockManager`) جهت جلوگیری از Race Condition و رزرو هم‌زمان |
| **Asynchronous SMS (NFR-01)** | ارسال ناهمگام پیامک‌ها در پس‌زمینه (`BackgroundTasks`) بدون مسدودسازی درخواست اصلی |
| **Security (NFR-03)** | هش یک‌طرفه گذرواژه (`PBKDF2-HMAC-SHA256`)، احراز هویت `OTP` و نشست‌های مبتنی بر توکن `JWT` |
| **Automated Testing & CI** | تست‌های خودکار `Unit`، `Integration (End-to-End)` و `Concurrency` با **Pytest** + اجرای خودکار در **GitHub Actions** |

---

## جدول تطابق با نیازمندی‌های میان‌ترم (SRS Traceability Matrix)

- **FR-01 / UC01 (ثبت‌نام و ورود با OTP):** `backend/services/auth_service.py` و `/api/auth/*`
- **FR-02 / UC02 (مدیریت خودرو و یکتایی پلاک):** `backend/services/vehicle_service.py` و `/api/vehicles`
- **FR-03 / UC03 (استعلام ظرفیت و رزرو نوبت + انتخاب مکانیک):** `backend/services/appointment_service.py`
- **FR-04 / UC04 (مشاهده، جابجایی و لغو نوبت با هشدار زیر ۲۴ ساعت):** `cancel_appointment` و `reschedule_appointment`
- **FR-05 / UC05 (تایید/رد نوبت و تخصیص مکانیک آزاد):** `confirm_and_assign` و `reject_appointment`
- **FR-06 / UC06 (بروزرسانی وضعیت تعمیر و تایید هزینه اضافی):** `update_repair_status`، `request_extra_cost` و `decide_extra_cost`
- **FR-07 / UC07 (صدور فاکتور، پرداخت آنلاین/حضوری و تحویل):** `backend/services/payment_service.py`
- **FR-08 (مدیریت خدمات و گزارش‌گیری مالی):** `backend/services/admin_service.py`

---

## راهنمای نصب و اجرا (Quick Start)

### ۱. ساخت محیط مجازی و نصب وابستگی‌ها
```bash
python -m venv .venv
# Windows:
.venv\Scripts\activate
# Linux / macOS:
source .venv/bin/activate

pip install -r requirements.txt
```

### ۲. اجرای سامانه (بک‌اند + فرانت‌اند)
```bash
uvicorn backend.main:app --reload
```
- **رابط کاربری (Frontend):** `http://127.0.0.1:8000`
- **مستندات تعاملی API (Swagger UI):** `http://127.0.0.1:8000/docs`

> به صورت پیش‌فرض دیتابیس SQLite (`auto_repair.db`) همراه با داده‌های نمونه `auto_repair_schema_v2.sql` به صورت خودکار ساخته می‌شود. برای اتصال به MySQL کافی است فایل `.env` را از روی `.env.example` بسازید و `DATABASE_URL` را تنظیم کنید.

### ۳. اجرای تست‌های خودکار (Pytest + Coverage)
```bash
pytest -v --cov=backend --cov-report=term-missing
```

---

## راهنمای ثبت پروژه در گیت‌هاب (با تاریخچه کامیت استاندارد)

```bash
git init
git add database/ docs/ .gitignore .env.example requirements.txt
git commit -m "chore: initialize project structure, SQL schema, and midterm SRS/UML docs"

git add backend/models/ backend/database.py backend/config.py
git commit -m "feat: implement OOP domain models with single-table inheritance and RDBMS mapping"

git add backend/repositories/ backend/gateways/ backend/services/ backend/schemas/ backend/routers/ backend/main.py
git commit -m "feat: implement layered API services, OTP/JWT security, async SMS, and slot concurrency lock"

git add frontend/
git commit -m "feat: add interactive RTL Persian frontend connected to FastAPI REST endpoints"

git add tests/ .github/ README.md
git commit -m "test: add unit, end-to-end integration, and concurrency pytest suites with GitHub Actions CI"

git branch -M main
git remote add origin https://github.com/<USERNAME>/<REPO_NAME>.git
git push -u origin main
```

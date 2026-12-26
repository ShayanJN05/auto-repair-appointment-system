-- ============================================================================
-- Auto Repair Shop Appointment System - Database Schema (MySQL / MariaDB)
-- Exact Match with Section 6 of the Documentation (RDBMS Tables)
-- ============================================================================

CREATE DATABASE IF NOT EXISTS auto_repair_db
    CHARACTER SET utf8mb4
    COLLATE utf8mb4_persian_ci;

USE auto_repair_db;

-- 6-1. جدول کاربران و نقش‌های سیستم (users)
CREATE TABLE IF NOT EXISTS users (
    user_id INT AUTO_INCREMENT PRIMARY KEY COMMENT 'شناسه یکتای کاربر در سیستم (userId)',
    full_name VARCHAR(100) NOT NULL COMMENT 'نام و نام خانوادگی کاربر (fullName)',
    mobile VARCHAR(15) NOT NULL UNIQUE COMMENT 'شماره تلفن همراه جهت ورود و دریافت OTP',
    password_hash VARCHAR(255) NULL COMMENT 'گذرواژه هش‌شده مطابق الزام امنیتی NFR-03',
    role ENUM('CUSTOMER', 'RECEPTIONIST', 'MECHANIC', 'ADMIN') NOT NULL COMMENT 'نقش کاربر',
    address TEXT NULL COMMENT 'آدرس پستی مخصوص زیرکلاس Customer',
    specialization VARCHAR(80) NULL COMMENT 'تخصص فنی مانند موتور، برق، جلوبندی (زیرکلاس Mechanic)',
    is_available BOOLEAN DEFAULT TRUE COMMENT 'وضعیت آزاد بودن مکانیک جهت تخصیص نوبت جدید',
    shift_or_access VARCHAR(50) NULL COMMENT 'شیفت کاری (Receptionist) یا سطح دسترسی (Admin)'
) ENGINE=InnoDB;

-- 6-2. جدول خودروهای مشتریان (vehicles)
CREATE TABLE IF NOT EXISTS vehicles (
    vehicle_id INT AUTO_INCREMENT PRIMARY KEY COMMENT 'شناسه یکتای خودرو (vehicleId)',
    owner_id INT NOT NULL COMMENT 'شناسه مشتری مالک خودرو (رابطه یک به چند)',
    plate_number VARCHAR(20) NOT NULL UNIQUE COMMENT 'شماره پلاک انتظامی خودرو با قید عدم تکرار',
    model VARCHAR(80) NOT NULL COMMENT 'مدل و تیپ خودرو (model)',
    year SMALLINT NOT NULL COMMENT 'سال ساخت خودرو (year)',
    CONSTRAINT fk_vehicle_owner
        FOREIGN KEY (owner_id) REFERENCES users(user_id)
        ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB;

-- 6-3. جدول سرویس‌ها و خدمات تعمیرگاه (services)
CREATE TABLE IF NOT EXISTS services (
    service_id INT AUTO_INCREMENT PRIMARY KEY COMMENT 'شناسه یکتای سرویس تعمیراتی (serviceId)',
    service_name VARCHAR(100) NOT NULL COMMENT 'عنوان خدمت تعمیراتی یا سرویس دوره‌ای',
    duration_minutes INT NOT NULL COMMENT 'مدت زمان استاندارد انجام کار به دقیقه',
    price DECIMAL(12, 2) NOT NULL COMMENT 'تعرفه و هزینه پایه سرویس (price)',
    description TEXT NULL COMMENT 'توضیحات تکمیلی و چک‌لیست فنی سرویس'
) ENGINE=InnoDB;

-- 6-4. جدول اصلی نوبت‌ها (appointments)
CREATE TABLE IF NOT EXISTS appointments (
    appointment_id INT AUTO_INCREMENT PRIMARY KEY COMMENT 'شناسه یکتای پرونده نوبت (appointmentId)',
    tracking_code VARCHAR(20) NOT NULL UNIQUE COMMENT 'کد رهگیری اختصاصی صادرشده برای مشتری',
    customer_id INT NOT NULL COMMENT 'شناسه مشتری رزروکننده نوبت',
    vehicle_id INT NOT NULL COMMENT 'شناسه خودروی ثبت‌شده جهت تعمیر',
    service_id INT NOT NULL COMMENT 'شناسه سرویس درخواستی مشتری',
    mechanic_id INT NULL COMMENT 'شناسه مکانیک متخصص تخصیص‌یافته توسط پذیرشگر',
    appointment_date DATE NOT NULL COMMENT 'تاریخ مراجعه به تعمیرگاه (date)',
    time_slot VARCHAR(20) NOT NULL COMMENT 'بازه زمانی سانس انتخابی مانند 09:00-11:00',
    status ENUM(
        'PENDING',
        'CONFIRMED',
        'IN_PROGRESS',
        'READY',
        'COMPLETED',
        'CANCELLED'
    ) NOT NULL DEFAULT 'PENDING' COMMENT 'مقادیر AppointmentStatus',
    problem_description TEXT NULL COMMENT 'شرح خرابی اظهارشده توسط مشتری یا دلیل رد نوبت توسط پذیرشگر',
    CONSTRAINT fk_appt_customer
        FOREIGN KEY (customer_id) REFERENCES users(user_id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_appt_vehicle
        FOREIGN KEY (vehicle_id) REFERENCES vehicles(vehicle_id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_appt_service
        FOREIGN KEY (service_id) REFERENCES services(service_id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_appt_mechanic
        FOREIGN KEY (mechanic_id) REFERENCES users(user_id)
        ON DELETE SET NULL ON UPDATE CASCADE
) ENGINE=InnoDB;

-- 6-5. جدول تراکنش‌های پرداخت (payments)
CREATE TABLE IF NOT EXISTS payments (
    payment_id INT AUTO_INCREMENT PRIMARY KEY COMMENT 'شناسه یکتای تراکنش مالی (paymentId)',
    appointment_id INT NOT NULL UNIQUE COMMENT 'نوبت مرتبط با این پرداخت (رابطه یک به یک)',
    amount DECIMAL(12, 2) NOT NULL COMMENT 'مبلغ نهایی پرداخت‌شده شامل هزینه پایه و مازاد',
    payment_date DATETIME NOT NULL COMMENT 'تاریخ و زمان دقیق ثبت تراکنش مالی',
    method VARCHAR(30) NOT NULL COMMENT 'روش تسویه حساب: ONLINE یا IN_PERSON',
    CONSTRAINT fk_payment_appointment
        FOREIGN KEY (appointment_id) REFERENCES appointments(appointment_id)
        ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE=InnoDB;

-- 6-6. جدول اعلان‌های پیامکی (notifications)
CREATE TABLE IF NOT EXISTS notifications (
    notification_id INT AUTO_INCREMENT PRIMARY KEY COMMENT 'شناسه یکتای پیامک ارسالی (notificationId)',
    appointment_id INT NOT NULL COMMENT 'شناسه نوبت مرتبط با اعلان پیامکی (رابطه یک به چند)',
    recipient VARCHAR(15) NOT NULL COMMENT 'شماره موبایل گیرنده پیامک (مشتری یا مکانیک)',
    message TEXT NOT NULL COMMENT 'متن پیامک ارسالی (کد رهگیری، تغییر وضعیت یا یادآوری)',
    sent_at DATETIME NOT NULL COMMENT 'زمان دقیق ارسال پیامک به وب‌سرویس مخابراتی',
    status VARCHAR(20) NOT NULL COMMENT 'وضعیت تحویل پیامک: SENT یا FAILED',
    CONSTRAINT fk_notif_appointment
        FOREIGN KEY (appointment_id) REFERENCES appointments(appointment_id)
        ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB;

-- ============================================================================
-- داده‌های اولیه آزمایشی (Seed Data) منطبق با ساختار جدید
-- ============================================================================

INSERT INTO users (full_name, mobile, role, address, specialization, is_available, shift_or_access) VALUES
('علی محمدی', '09121111111', 'CUSTOMER', 'تهران، خیابان آزادی، پلاک ۱۲۰', NULL, TRUE, NULL),
('سارا احمدی', '09125555555', 'CUSTOMER', 'تهران، سعادت‌آباد، خیابان سرو', NULL, TRUE, NULL),
('رضا کاظمی', '09122222222', 'RECEPTIONIST', NULL, NULL, TRUE, 'شیفت صبح (۰۸:۰۰ الی ۱۶:۰۰)'),
('حسین رضایی', '09123333333', 'MECHANIC', NULL, 'موتور و گیربکس', TRUE, NULL),
('امیرحسین طاهری', '09126666666', 'MECHANIC', NULL, 'برق و انژکتور', TRUE, NULL),
('مهدی کریمی', '09124444444', 'ADMIN', NULL, NULL, TRUE, 'FULL_ACCESS');

INSERT INTO vehicles (owner_id, plate_number, model, year) VALUES
(1, '12ب345-ایران66', 'پژو 207 اتوماتیک', 1402),
(2, '45ج789-ایران11', 'دنا پلاس توربو', 1401);

INSERT INTO services (service_name, duration_minutes, price, description) VALUES
('سرویس دوره‌ای و تعویض روغن', 60, 850000.00, 'تعویض روغن موتور، فیلتر روغن، فیلتر هوا و بازدید سیالات'),
('تعمیر و عیب‌یابی تخصصی موتور', 180, 3500000.00, 'بررسی کامل سیستم احتراق، دیاگ تخصصی و تنظیم موتور'),
('تعمیر جلوبندی و سیستم تعلیق', 120, 2200000.00, 'بازدید و تعویض قطعات جلوبندی، کمک‌فنرها و تنظیم فرمان');

INSERT INTO appointments (tracking_code, customer_id, vehicle_id, service_id, mechanic_id, appointment_date, time_slot, status, problem_description) VALUES
('TRK-1405-101', 1, 1, 2, 4, '2026-11-15', '09:00-11:00', 'CONFIRMED', 'صدای غیرعادی از قسمت موتور در دورهای بالا'),
('TRK-1405-102', 2, 2, 1, NULL, '2026-11-16', '11:00-12:00', 'PENDING', 'سرویس دوره‌ای ۱۰ هزار کیلومتر');

INSERT INTO notifications (appointment_id, recipient, message, sent_at, status) VALUES
(1, '09121111111', 'مشتری گرامی، نوبت شما با کد رهگیری TRK-1405-101 تایید و به مکانیک متخصص تخصیص یافت.', '2026-11-14 10:15:00', 'SENT'),
(2, '09125555555', 'درخواست نوبت شما با کد رهگیری TRK-1405-102 ثبت شد و در انتظار بررسی پذیرشگر است.', '2026-11-14 11:00:00', 'SENT');

from datetime import date, datetime, time, timedelta
from decimal import Decimal
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker, Session

from backend.config import settings


def _build_engine(db_url: str):
    connect_args = {"check_same_thread": False} if db_url.startswith("sqlite") else {}
    return create_engine(db_url, connect_args=connect_args, future=True)


engine = _build_engine(settings.DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)


class Base(DeclarativeBase):
    pass


def get_session_factory():
    return SessionLocal


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def seed_initial_data(db: Session) -> None:
    """Populates initial seed data matching database/auto_repair_schema_v2.sql."""
    from backend.models.user import User, Customer, Receptionist, Mechanic, Admin
    from backend.models.vehicle import Vehicle
    from backend.models.service import Service
    from backend.models.appointment import Appointment
    from backend.models.notification import Notification
    from backend.models.enums import AppointmentStatus, NotificationStatus
    from backend.services.security import hash_password

    if db.query(User).count() > 0:
        return

    default_pw = hash_password("123456")

    c1 = Customer(
        full_name="علی محمدی",
        mobile="09121111111",
        password_hash=default_pw,
        address="تهران، خیابان آزادی، پلاک ۱۲۰",
    )
    c2 = Customer(
        full_name="سارا احمدی",
        mobile="09125555555",
        password_hash=default_pw,
        address="تهران، سعادت‌آباد، خیابان سرو",
    )
    r1 = Receptionist(
        full_name="رضا کاظمی",
        mobile="09122222222",
        password_hash=default_pw,
        shift_or_access="شیفت صبح (۰۸:۰۰ الی ۱۶:۰۰)",
    )
    m1 = Mechanic(
        full_name="حسین رضایی",
        mobile="09123333333",
        password_hash=default_pw,
        specialization="موتور و گیربکس",
        is_available=True,
    )
    m2 = Mechanic(
        full_name="امیرحسین طاهری",
        mobile="09126666666",
        password_hash=default_pw,
        specialization="برق و انژکتور",
        is_available=True,
    )
    a1 = Admin(
        full_name="مهدی کریمی",
        mobile="09124444444",
        password_hash=default_pw,
        shift_or_access="FULL_ACCESS",
    )
    db.add_all([c1, c2, r1, m1, m2, a1])
    db.flush()

    v1 = Vehicle(owner_id=c1.user_id, plate_number="12ب345-ایران66", model="پژو 207 اتوماتیک", year=1402)
    v2 = Vehicle(owner_id=c2.user_id, plate_number="45ج789-ایران11", model="دنا پلاس توربو", year=1401)
    db.add_all([v1, v2])
    db.flush()

    s1 = Service(
        service_name="سرویس دوره‌ای و تعویض روغن",
        duration_minutes=60,
        price=Decimal("850000.00"),
        description="تعویض روغن موتور، فیلتر روغن، فیلتر هوا و بازدید سیالات",
    )
    s2 = Service(
        service_name="تعمیر و عیب‌یابی تخصصی موتور",
        duration_minutes=180,
        price=Decimal("3500000.00"),
        description="بررسی کامل سیستم احتراق، دیاگ تخصصی و تنظیم موتور",
    )
    s3 = Service(
        service_name="تعمیر جلوبندی و سیستم تعلیق",
        duration_minutes=120,
        price=Decimal("2200000.00"),
        description="بازدید و تعویض قطعات جلوبندی، کمک‌فنرها و تنظیم فرمان",
    )
    db.add_all([s1, s2, s3])
    db.flush()

    d1 = date.today() + timedelta(days=2)
    d2 = date.today() + timedelta(days=3)

    ap1 = Appointment(
        tracking_code="TRK-1405-101",
        customer_id=c1.user_id,
        vehicle_id=v1.vehicle_id,
        service_id=s2.service_id,
        mechanic_id=m1.user_id,
        appointment_date=d1,
        time_slot="09:00-11:00",
        start_time=time(9, 0),
        end_time=time(11, 0),
        service_price_snapshot=s2.price,
        status=AppointmentStatus.CONFIRMED,
        problem_description="صدای غیرعادی از قسمت موتور در دورهای بالا",
    )
    ap2 = Appointment(
        tracking_code="TRK-1405-102",
        customer_id=c2.user_id,
        vehicle_id=v2.vehicle_id,
        service_id=s1.service_id,
        mechanic_id=None,
        appointment_date=d2,
        time_slot="11:00-12:00",
        start_time=time(11, 0),
        end_time=time(12, 0),
        service_price_snapshot=s1.price,
        status=AppointmentStatus.PENDING,
        problem_description="سرویس دوره‌ای ۱۰ هزار کیلومتر",
    )
    db.add_all([ap1, ap2])
    db.flush()

    n1 = Notification(
        appointment_id=ap1.appointment_id,
        recipient="09121111111",
        message="مشتری گرامی، نوبت شما با کد رهگیری TRK-1405-101 تایید و به مکانیک متخصص تخصیص یافت.",
        sent_at=datetime.utcnow(),
        status=NotificationStatus.SENT,
    )
    n2 = Notification(
        appointment_id=ap2.appointment_id,
        recipient="09125555555",
        message="درخواست نوبت شما با کد رهگیری TRK-1405-102 ثبت شد و در انتظار بررسی پذیرشگر است.",
        sent_at=datetime.utcnow(),
        status=NotificationStatus.SENT,
    )
    db.add_all([n1, n2])
    db.commit()

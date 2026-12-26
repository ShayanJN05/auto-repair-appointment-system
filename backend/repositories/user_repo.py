from sqlalchemy.orm import Session
from backend.models.user import User, Mechanic
from backend.models.enums import UserRole


class UserRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_by_id(self, user_id: int) -> User | None:
        return self.db.query(User).filter(User.user_id == user_id).first()

    def get_by_mobile(self, mobile: str) -> User | None:
        return self.db.query(User).filter(User.mobile == mobile).first()

    def get_first_by_role(self, role: UserRole) -> User | None:
        return self.db.query(User).filter(User.role == role).first()

    def list_all(self) -> list[User]:
        return self.db.query(User).order_by(User.user_id.asc()).all()

    def list_mechanics(self, available_only: bool = False) -> list[Mechanic]:
        q = self.db.query(Mechanic)
        if available_only:
            q = q.filter(Mechanic.is_available.is_(True))
        return q.order_by(Mechanic.user_id.asc()).all()

    def add(self, user: User) -> User:
        self.db.add(user)
        self.db.commit()
        self.db.refresh(user)
        return user

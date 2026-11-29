"""Database tables."""
from datetime import date, datetime, timezone

from sqlalchemy import JSON, Boolean, Date, DateTime, Float, ForeignKey, Integer, LargeBinary, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def now():
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    display_name: Mapped[str] = mapped_column(String(80))
    dietary_preferences: Mapped[list] = mapped_column(JSON, default=list)
    # Bumped on logout so old session cookies stop working.
    token_version: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)

class LoginRateLimit(Base):
    """Persistent login attempt counters."""

    __tablename__ = "login_rate_limits"

    key: Mapped[str] = mapped_column(
        String(64),
        primary_key=True
    )

    window_start: Mapped[int] = mapped_column(
        Integer,
        primary_key=True
    )

    attempts: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False
    )

    expires_at: Mapped[int] = mapped_column(
        Integer,
        index=True,
        nullable=False
    )


class PantryItem(Base):
    __tablename__ = "pantry_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    quantity: Mapped[float] = mapped_column(Float)
    unit: Mapped[str] = mapped_column(String(20), default="")
    # Optional. Only ever set by the user, never guessed.
    expiration_date: Mapped[date | None] = mapped_column(Date, nullable=True)


    photo: Mapped["PantryPhoto | None"] = relationship(
        cascade="all, delete-orphan", uselist=False
    )

    @property
    def image_key(self) -> str | None:
        return self.photo.library_key if self.photo else None

    @property
    def has_custom_photo(self) -> bool:
        return self.photo is not None and self.photo.library_key is None


class PantryPhoto(Base):
    """One optional photo per pantry item; ownership follows its pantry item."""
    __tablename__ = "pantry_photos"

    pantry_item_id: Mapped[int] = mapped_column(
        ForeignKey("pantry_items.id", ondelete="CASCADE"), primary_key=True
    )
    library_key: Mapped[str | None] = mapped_column(String(50), nullable=True)
    # Do not fetch image bytes when listing pantry items.
    image_data: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True, deferred=True)


class Recipe(Base):
    """Holds both cookbook/sample recipes and community recipes.

    source_type is "cookbook", "sample" or "community".
    Community recipes have an author and start as private drafts.
    """
    __tablename__ = "recipes"

    id: Mapped[int] = mapped_column(primary_key=True)
    source_type: Mapped[str] = mapped_column(String(20), index=True)
    source_label: Mapped[str | None] = mapped_column(String(200), nullable=True)
    author_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True
    )
    title: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text, default="")
    image_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    prep_time_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cost_band: Mapped[str | None] = mapped_column(String(10), nullable=True)
    dietary_tags: Mapped[list] = mapped_column(JSON, default=list)
    ingredients: Mapped[list] = mapped_column(JSON, default=list)   # [{"name": "Rice"}, ...]
    instructions: Mapped[list] = mapped_column(JSON, default=list)  # ["Step 1", "Step 2"]
    is_published: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now, onupdate=now)

    author: Mapped["User | None"] = relationship()
    likes: Mapped[list["RecipeLike"]] = relationship(cascade="all, delete-orphan")
    comments: Mapped[list["Comment"]] = relationship(cascade="all, delete-orphan", order_by="Comment.id")
    favorites: Mapped[list["Favorite"]] = relationship(cascade="all, delete-orphan")
    notifications: Mapped[list["Notification"]] = relationship(cascade="all, delete-orphan")


class Favorite(Base):
    __tablename__ = "favorites"
    __table_args__ = (UniqueConstraint("user_id", "recipe_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    recipe_id: Mapped[int] = mapped_column(ForeignKey("recipes.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)

    recipe: Mapped[Recipe] = relationship(overlaps="favorites")


class ShoppingListItem(Base):
    __tablename__ = "shopping_list_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    quantity: Mapped[float] = mapped_column(Float, default=1)
    unit: Mapped[str] = mapped_column(String(20), default="")
    is_checked: Mapped[bool] = mapped_column(Boolean, default=False)


class RecipeLike(Base):
    __tablename__ = "recipe_likes"
    __table_args__ = (UniqueConstraint("user_id", "recipe_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    recipe_id: Mapped[int] = mapped_column(ForeignKey("recipes.id", ondelete="CASCADE"), index=True)


class Comment(Base):
    __tablename__ = "comments"

    id: Mapped[int] = mapped_column(primary_key=True)
    recipe_id: Mapped[int] = mapped_column(ForeignKey("recipes.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    body: Mapped[str] = mapped_column(String(1000))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)

    user: Mapped[User] = relationship()


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(primary_key=True)

    recipient_user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
    )

    actor_user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE")
    )

    recipe_id: Mapped[int] = mapped_column(
        ForeignKey("recipes.id", ondelete="CASCADE"),
        index=True,
    )

    notification_type: Mapped[str] = mapped_column(String(20))

    is_read: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        index=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=now,
    )
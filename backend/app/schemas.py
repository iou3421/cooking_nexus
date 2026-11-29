"""Request/response shapes. FastAPI returns 422 automatically when input is invalid.

In the *Update models, fields default to None but are typed without "| None".
That means a field can be left out, but sending an explicit null is rejected.
Only fields that are allowed to be empty (like expiration_date) accept null.
"""
from datetime import date
from typing import Annotated
from pydantic import BaseModel, ConfigDict, EmailStr, Field


class Input(BaseModel):
    model_config = ConfigDict(
        str_strip_whitespace=True,
        extra="ignore",
        allow_inf_nan=False
    )


# ---------- Auth / profile ----------

class RegisterIn(Input):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    display_name: str = Field(min_length=1, max_length=80)


class LoginIn(Input):
    email: str = Field(min_length=3, max_length=255)  # no format check needed to log in
    password: str = Field(min_length=1, max_length=128)


class MeUpdate(Input):
    display_name: str = Field(None, min_length=1, max_length=80)
    dietary_preferences: list[str] = Field(None, max_length=20)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: str
    display_name: str
    dietary_preferences: list[str]


# ---------- Pantry ----------

class PantryIn(Input):
    name: str = Field(min_length=1, max_length=100)
    quantity: float = Field(gt=0)
    unit: str = Field("", max_length=20)
    expiration_date: date | None = None


class PantryUpdate(Input):
    name: str = Field(None, min_length=1, max_length=100)
    quantity: float = Field(None, gt=0)
    unit: str = Field(None, max_length=20)
    expiration_date: date | None = None


class PantryLibraryIn(Input):
    image_key: str = Field(min_length=1, max_length=50)


class PantryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    user_id: int
    name: str
    quantity: float
    unit: str
    expiration_date: date | None
    image_key: str | None = None
    has_custom_photo: bool = False


# ---------- Shopping list ----------

class ShoppingIn(Input):
    name: str = Field(min_length=1, max_length=100)
    quantity: float = Field(1, gt=0)
    unit: str = Field("", max_length=20)


class ShoppingUpdate(Input):
    name: str = Field(None, min_length=1, max_length=100)
    quantity: float = Field(None, gt=0)
    unit: str = Field(None, max_length=20)
    is_checked: bool = None


class ShoppingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    user_id: int
    name: str
    quantity: float
    unit: str
    is_checked: bool


# ---------- Recipes ----------

RecipeInstruction = Annotated[str, Field(max_length=2000)]
class Ingredient(Input):
    name: str = Field(min_length=1, max_length=100)


class DiscoverIn(Input):
    search: str = Field("", max_length=100)
    dietary_tags: list[str] = Field(default_factory=list, max_length=10)
    quick: bool = False
    budget: bool = False


class CommunityRecipeIn(Input):
    title: str = Field(min_length=1, max_length=120)
    description: str = Field("", max_length=700)
    ingredients: list[Ingredient] = Field(default_factory=list, max_length=50)
    instructions: list[RecipeInstruction] = Field(default_factory=list,max_length=50)
    prep_time_minutes: int = Field(30, ge=1, le=999)
    dietary_tags: list[str] = Field(default_factory=list, max_length=10)


class CommunityRecipeUpdate(Input):
    title: str = Field(None, min_length=1, max_length=120)
    description: str = Field(None, max_length=700)
    ingredients: list[Ingredient] = Field(None, max_length=50)
    instructions: list[RecipeInstruction] = Field(None,max_length=50)
    prep_time_minutes: int = Field(None, ge=1, le=999)
    dietary_tags: list[str] = Field(None, max_length=10)


class PublishIn(Input):
    is_published: bool


class CommentIn(Input):
    body: str = Field(min_length=1, max_length=1000)

import re
from datetime import date, datetime, timedelta
from typing import Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field, field_validator


EMAIL_PATTERN = re.compile(
    r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?"
    r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?)+$"
)
PLATE_PATTERN = re.compile(r"^[A-Z0-9ÇĞİÖŞÜ][A-Z0-9ÇĞİÖŞÜ -]*$")
STRICT_INPUT = ConfigDict(extra="forbid")

DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100


def _normalize_email(value: str) -> str:
    normalized = value.strip().lower()
    if len(normalized) > 254 or not EMAIL_PATTERN.fullmatch(normalized):
        raise ValueError("Geçerli bir e-posta adresi girin.")
    return normalized


def _reject_control_chars(value: str, field_name: str) -> str:
    if any(ord(char) < 32 or ord(char) == 127 for char in value):
        raise ValueError(f"{field_name} kontrol karakteri içeremez.")
    return value


class RegisterIn(BaseModel):
    model_config = STRICT_INPUT

    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=12, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return _normalize_email(value)

    @field_validator("password")
    @classmethod
    def require_mixed_password(cls, value: str) -> str:
        if not any(char.isalpha() for char in value) or not any(
            char.isdigit() for char in value
        ):
            raise ValueError("Parola en az bir harf ve bir rakam içermelidir.")
        return value


class LoginIn(BaseModel):
    # Parola kuralı girişte sızdırılmaz; hatalı giriş aynı mesajı döndürür.
    model_config = STRICT_INPUT

    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return _normalize_email(value)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    created_at: datetime


class CsrfOut(BaseModel):
    csrf_token: str


class AuthOut(BaseModel):
    user: UserOut
    csrf_token: str


class VehicleBase(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    plate: str = Field(min_length=1, max_length=20)
    brand: str = Field(min_length=1, max_length=60)
    model: str = Field(min_length=1, max_length=60)
    year: int = Field(ge=1900, le=2100)
    mileage: int = Field(ge=0, le=10_000_000)

    @field_validator("plate")
    @classmethod
    def normalize_plate(cls, value: str) -> str:
        normalized = " ".join(value.upper().split())
        if not normalized or not PLATE_PATTERN.fullmatch(normalized):
            raise ValueError("Geçersiz plaka biçimi.")
        return normalized

    @field_validator("brand", "model")
    @classmethod
    def clean_text(cls, value: str) -> str:
        return _reject_control_chars(value, "Alan")


class VehicleCreate(VehicleBase):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class VehicleUpdate(VehicleBase):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class VehicleOut(VehicleBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime


class MaintenanceBase(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    type: str = Field(min_length=1, max_length=50)
    date: date
    mileage: int = Field(ge=0, le=10_000_000)
    cost: float = Field(ge=0, le=99_999_999)

    @field_validator("type")
    @classmethod
    def normalize_type(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Bakım türü boş olamaz.")
        return _reject_control_chars(normalized, "Bakım türü")

    @field_validator("date")
    @classmethod
    def sane_date(cls, value: date) -> date:
        if value < date(1900, 1, 1):
            raise ValueError("Bakım tarihi çok eski.")
        # Saat farkı toleransı için bir günlük pay bırakılır.
        if value > date.today() + timedelta(days=1):
            raise ValueError("Bakım tarihi gelecekte olamaz.")
        return value

    @field_validator("cost")
    @classmethod
    def limit_decimals(cls, value: float) -> float:
        if round(value, 2) != value:
            raise ValueError("Maliyet en fazla 2 ondalık basamak içerebilir.")
        return value


class MaintenanceCreate(MaintenanceBase):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class MaintenanceOut(MaintenanceBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    vehicle_id: int


class DueMaintenance(BaseModel):
    maintenance_id: int
    vehicle_id: int
    plate: str
    vehicle_name: str
    type: str
    last_date: date
    last_mileage: int
    current_mileage: int
    status: Literal["overdue", "upcoming"]
    reason: str


class DashboardOut(BaseModel):
    total_vehicles: int
    total_maintenances: int
    total_cost: float
    no_history: int
    overdue: list[DueMaintenance]
    upcoming: list[DueMaintenance]


class VehicleCostSummary(BaseModel):
    vehicle_id: int
    plate: str
    total_cost: float
    maintenance_count: int


class MonthlyCost(BaseModel):
    """YYYY-MM biçiminde ay ve o aya ait bakım gideri."""

    month: str
    total_cost: float
    maintenance_count: int


class MonthlyCostReport(BaseModel):
    months: list[MonthlyCost]
    total_cost: float
    maintenance_count: int


class CostByType(BaseModel):
    type: str
    total_cost: float
    maintenance_count: int


class VehicleReportOut(BaseModel):
    vehicle: VehicleOut
    total_cost: float
    maintenance_count: int
    average_cost: float
    by_type: list[CostByType]
    maintenances: list[MaintenanceOut]


T = TypeVar("T")


class Paginated(BaseModel, Generic[T]):
    """İsteğe bağlı sayfalama yanıtı. Paramsız isteklerde dizi döner."""

    items: list[T]
    total: int
    page: int
    page_size: int
    pages: int


class VehiclePage(Paginated[VehicleOut]):
    """Araç listesi için somut sayfalama yanıtı."""


class MaintenancePage(Paginated[MaintenanceOut]):
    """Bakım listesi için somut sayfalama yanıtı."""

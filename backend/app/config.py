"""Bakım türüne göre varsayılan eşikler.

Bu değerler örnek/default ayarlardır; gerçek araç bakım aralıklarını
yansıtmaz. Üretici önerileri farklılık gösterebilir.
"""

from __future__ import annotations

from dataclasses import dataclass

UPCOMING_RATIO = 0.8


@dataclass(frozen=True)
class ServiceInterval:
    km: int
    days: int

    @property
    def upcoming_km(self) -> int:
        return int(self.km * UPCOMING_RATIO)

    @property
    def upcoming_days(self) -> int:
        return int(self.days * UPCOMING_RATIO)


# Örnek varsayılanlar (gerçek servis aralığı değildir).
SERVICE_INTERVALS: dict[str, ServiceInterval] = {
    "Yağ Değişimi": ServiceInterval(km=10_000, days=365),
    "Fren Bakımı": ServiceInterval(km=20_000, days=730),
    "Lastik Değişimi": ServiceInterval(km=30_000, days=1_460),
    "Hava Filtresi": ServiceInterval(km=15_000, days=365),
    "Periyodik Servis": ServiceInterval(km=10_000, days=365),
    "Diğer": ServiceInterval(km=10_000, days=365),
}

DEFAULT_INTERVAL = ServiceInterval(km=10_000, days=365)

# Bakım türlerinin tek kaynağı: frontend bu listeyi API'den alır.
MAINTENANCE_TYPES = tuple(SERVICE_INTERVALS)


def get_interval(maintenance_type: str | None) -> ServiceInterval:
    """Bakım türüne ait eşiği döndürür; bilinmeyen türde varsayılana düşer."""
    if maintenance_type is None:
        return DEFAULT_INTERVAL
    return SERVICE_INTERVALS.get(maintenance_type.strip(), DEFAULT_INTERVAL)

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    database_url: str
    min_days_between_donations: int
    low_stock_units: int
    critical_stock_units: int

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            database_url=os.getenv("DATABASE_URL", "sqlite:///./donorlink.db"),
            # Whole blood: 56 days is the shortest interval used by blood services.
            min_days_between_donations=int(os.getenv("MIN_DAYS_BETWEEN_DONATIONS", "56")),
            low_stock_units=int(os.getenv("LOW_STOCK_UNITS", "10")),
            critical_stock_units=int(os.getenv("CRITICAL_STOCK_UNITS", "3")),
        )

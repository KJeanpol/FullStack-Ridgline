"""Single job: read-only access to Ridgeline's nightly reporting export.

This module never writes to products.csv, customers.csv, contract_prices.csv,
approvers.csv, or export_metadata.json, and exposes no method that could
(REQ-P1-014). It only loads and looks things up.
"""
from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Optional

from app.money import to_decimal


@dataclass(frozen=True)
class Product:
    part_number: str
    description: str
    category: str
    unit: str
    list_price: Decimal
    status: str
    replaced_by: Optional[str]
    primary_warehouse: str


@dataclass(frozen=True)
class Customer:
    customer_id: str
    name: str
    region: str
    pricing_tier: str


@dataclass(frozen=True)
class ContractPrice:
    customer_id: str
    part_number: str
    contract_price: Decimal
    valid_from: date
    valid_to: date

    def covers(self, on_date: date) -> bool:
        return self.valid_from <= on_date <= self.valid_to


@dataclass(frozen=True)
class Approver:
    approver_id: str
    name: str
    role: str
    region: str
    backup_approver_id: Optional[str]
    out_of_office_from: Optional[date]
    out_of_office_to: Optional[date]

    def is_out_on(self, on_date: date) -> bool:
        if self.out_of_office_from is None or self.out_of_office_to is None:
            return False
        return self.out_of_office_from <= on_date <= self.out_of_office_to


@dataclass(frozen=True)
class ExportMetadata:
    source: str
    exported_at: datetime
    tables: list[str]
    note: str


class ReportingDB:
    """In-memory, read-only snapshot of the nightly reporting export."""

    def __init__(
        self,
        products: dict[str, Product],
        customers: dict[str, Customer],
        contract_prices: dict[tuple[str, str], list[ContractPrice]],
        approvers: dict[str, Approver],
        export_metadata: ExportMetadata,
    ):
        self._products = products
        self._customers = customers
        self._contract_prices = contract_prices
        self._approvers = approvers
        self._export_metadata = export_metadata

    @property
    def export_metadata(self) -> ExportMetadata:
        return self._export_metadata

    def get_product(self, part_number: str) -> Optional[Product]:
        return self._products.get(part_number)

    def get_customer(self, customer_id: str) -> Optional[Customer]:
        return self._customers.get(customer_id)

    def get_approver(self, approver_id: str) -> Optional[Approver]:
        return self._approvers.get(approver_id)

    def all_approvers(self) -> list[Approver]:
        return list(self._approvers.values())

    def contract_prices_for(
        self, customer_id: str, part_number: str
    ) -> list[ContractPrice]:
        return self._contract_prices.get((customer_id, part_number), [])

    @staticmethod
    def load(reporting_db_dir: Path) -> "ReportingDB":
        products: dict[str, Product] = {}
        with open(reporting_db_dir / "products.csv", newline="") as f:
            for row in csv.DictReader(f):
                products[row["part_number"]] = Product(
                    part_number=row["part_number"],
                    description=row["description"],
                    category=row["category"],
                    unit=row["unit"],
                    list_price=to_decimal(row["list_price"]),
                    status=row["status"],
                    replaced_by=row["replaced_by"] or None,
                    primary_warehouse=row["primary_warehouse"],
                )

        customers: dict[str, Customer] = {}
        with open(reporting_db_dir / "customers.csv", newline="") as f:
            for row in csv.DictReader(f):
                customers[row["customer_id"]] = Customer(
                    customer_id=row["customer_id"],
                    name=row["name"],
                    region=row["region"],
                    pricing_tier=row["pricing_tier"],
                )

        contract_prices: dict[tuple[str, str], list[ContractPrice]] = {}
        with open(reporting_db_dir / "contract_prices.csv", newline="") as f:
            for row in csv.DictReader(f):
                cp = ContractPrice(
                    customer_id=row["customer_id"],
                    part_number=row["part_number"],
                    contract_price=to_decimal(row["contract_price"]),
                    valid_from=date.fromisoformat(row["valid_from"]),
                    valid_to=date.fromisoformat(row["valid_to"]),
                )
                contract_prices.setdefault(
                    (cp.customer_id, cp.part_number), []
                ).append(cp)

        approvers: dict[str, Approver] = {}
        with open(reporting_db_dir / "approvers.csv", newline="") as f:
            for row in csv.DictReader(f):
                approvers[row["approver_id"]] = Approver(
                    approver_id=row["approver_id"],
                    name=row["name"],
                    role=row["role"],
                    region=row["region"],
                    backup_approver_id=row["backup_approver_id"] or None,
                    out_of_office_from=(
                        date.fromisoformat(row["out_of_office_from"])
                        if row["out_of_office_from"]
                        else None
                    ),
                    out_of_office_to=(
                        date.fromisoformat(row["out_of_office_to"])
                        if row["out_of_office_to"]
                        else None
                    ),
                )

        with open(reporting_db_dir / "export_metadata.json") as f:
            meta = json.load(f)
        export_metadata = ExportMetadata(
            source=meta["source"],
            exported_at=datetime.fromisoformat(meta["exported_at"]),
            tables=meta["tables"],
            note=meta["note"],
        )

        return ReportingDB(products, customers, contract_prices, approvers, export_metadata)

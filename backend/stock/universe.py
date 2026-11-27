"""Canonical VN50 stock universe matching BCTC/prompt.md and BCTC/sources.csv."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Dict, List, Optional


class AccountingRegime(str, Enum):
    CORPORATE = "CORPORATE"  # Thông tư 200 (Phi tài chính)
    BANK = "BANK"  # Tổ chức tín dụng / Ngân hàng
    SECURITIES = "SECURITIES"  # Công ty chứng khoán


@dataclass(frozen=True)
class StockUniverseItem:
    symbol: str
    exchange: str
    sector_vi: str
    sector_en: str
    accounting_regime: AccountingRegime


BENCHMARK_SYMBOL = "VNINDEX"

# Exact 50 tickers listed in BCTC/prompt.md across 13 sectors.
VN50_UNIVERSE: tuple[StockUniverseItem, ...] = (
    # 1. Ngân hàng (8)
    StockUniverseItem("VCB", "HOSE", "Ngân hàng", "Banks", AccountingRegime.BANK),
    StockUniverseItem("BID", "HOSE", "Ngân hàng", "Banks", AccountingRegime.BANK),
    StockUniverseItem("CTG", "HOSE", "Ngân hàng", "Banks", AccountingRegime.BANK),
    StockUniverseItem("TCB", "HOSE", "Ngân hàng", "Banks", AccountingRegime.BANK),
    StockUniverseItem("MBB", "HOSE", "Ngân hàng", "Banks", AccountingRegime.BANK),
    StockUniverseItem("ACB", "HOSE", "Ngân hàng", "Banks", AccountingRegime.BANK),
    StockUniverseItem("VPB", "HOSE", "Ngân hàng", "Banks", AccountingRegime.BANK),
    StockUniverseItem("STB", "HOSE", "Ngân hàng", "Banks", AccountingRegime.BANK),
    # 2. Công nghệ thông tin (2)
    StockUniverseItem("FPT", "HOSE", "Công nghệ thông tin", "Technology", AccountingRegime.CORPORATE),
    StockUniverseItem("CMG", "HOSE", "Công nghệ thông tin", "Technology", AccountingRegime.CORPORATE),
    # 3. Bất động sản & KCN (7)
    StockUniverseItem("VIC", "HOSE", "Bất động sản", "Real Estate", AccountingRegime.CORPORATE),
    StockUniverseItem("VHM", "HOSE", "Bất động sản", "Real Estate", AccountingRegime.CORPORATE),
    StockUniverseItem("NVL", "HOSE", "Bất động sản", "Real Estate", AccountingRegime.CORPORATE),
    StockUniverseItem("KDH", "HOSE", "Bất động sản", "Real Estate", AccountingRegime.CORPORATE),
    StockUniverseItem("DIG", "HOSE", "Bất động sản", "Real Estate", AccountingRegime.CORPORATE),
    StockUniverseItem("DXG", "HOSE", "Bất động sản", "Real Estate", AccountingRegime.CORPORATE),
    StockUniverseItem("KBC", "HOSE", "Bất động sản", "Real Estate", AccountingRegime.CORPORATE),
    # 4. Bán lẻ (3)
    StockUniverseItem("MWG", "HOSE", "Bán lẻ", "Retail", AccountingRegime.CORPORATE),
    StockUniverseItem("FRT", "HOSE", "Bán lẻ", "Retail", AccountingRegime.CORPORATE),
    StockUniverseItem("PNJ", "HOSE", "Bán lẻ", "Retail", AccountingRegime.CORPORATE),
    # 5. Thực phẩm & Đồ uống (5)
    StockUniverseItem("VNM", "HOSE", "Thực phẩm & Đồ uống", "Food & Beverage", AccountingRegime.CORPORATE),
    StockUniverseItem("MSN", "HOSE", "Thực phẩm & Đồ uống", "Food & Beverage", AccountingRegime.CORPORATE),
    StockUniverseItem("SAB", "HOSE", "Thực phẩm & Đồ uống", "Food & Beverage", AccountingRegime.CORPORATE),
    StockUniverseItem("KDC", "HOSE", "Thực phẩm & Đồ uống", "Food & Beverage", AccountingRegime.CORPORATE),
    StockUniverseItem("QNS", "UPCOM", "Thực phẩm & Đồ uống", "Food & Beverage", AccountingRegime.CORPORATE),
    # 6. Thép (3)
    StockUniverseItem("HPG", "HOSE", "Thép", "Steel", AccountingRegime.CORPORATE),
    StockUniverseItem("HSG", "HOSE", "Thép", "Steel", AccountingRegime.CORPORATE),
    StockUniverseItem("NKG", "HOSE", "Thép", "Steel", AccountingRegime.CORPORATE),
    # 7. Hóa chất & Phân bón (3)
    StockUniverseItem("DGC", "HOSE", "Hóa chất & Phân bón", "Chemicals & Fertilizers", AccountingRegime.CORPORATE),
    StockUniverseItem("DPM", "HOSE", "Hóa chất & Phân bón", "Chemicals & Fertilizers", AccountingRegime.CORPORATE),
    StockUniverseItem("DCM", "HOSE", "Hóa chất & Phân bón", "Chemicals & Fertilizers", AccountingRegime.CORPORATE),
    # 8. Dầu khí & Năng lượng (5)
    StockUniverseItem("GAS", "HOSE", "Dầu khí & Năng lượng", "Oil & Gas", AccountingRegime.CORPORATE),
    StockUniverseItem("PLX", "HOSE", "Dầu khí & Năng lượng", "Oil & Gas", AccountingRegime.CORPORATE),
    StockUniverseItem("PVD", "HOSE", "Dầu khí & Năng lượng", "Oil & Gas", AccountingRegime.CORPORATE),
    StockUniverseItem("PVS", "HNX", "Dầu khí & Năng lượng", "Oil & Gas", AccountingRegime.CORPORATE),
    StockUniverseItem("BSR", "HOSE", "Dầu khí & Năng lượng", "Oil & Gas", AccountingRegime.CORPORATE),
    # 9. Chứng khoán (4)
    StockUniverseItem("SSI", "HOSE", "Chứng khoán", "Securities", AccountingRegime.SECURITIES),
    StockUniverseItem("VND", "HOSE", "Chứng khoán", "Securities", AccountingRegime.SECURITIES),
    StockUniverseItem("HCM", "HOSE", "Chứng khoán", "Securities", AccountingRegime.SECURITIES),
    StockUniverseItem("VCI", "HOSE", "Chứng khoán", "Securities", AccountingRegime.SECURITIES),
    # 10. Hàng không & Vận tải biển (4)
    StockUniverseItem("VJC", "HOSE", "Hàng không & Vận tải", "Aviation & Logistics", AccountingRegime.CORPORATE),
    StockUniverseItem("HVN", "HOSE", "Hàng không & Vận tải", "Aviation & Logistics", AccountingRegime.CORPORATE),
    StockUniverseItem("GMD", "HOSE", "Hàng không & Vận tải", "Aviation & Logistics", AccountingRegime.CORPORATE),
    StockUniverseItem("HAH", "HOSE", "Hàng không & Vận tải", "Aviation & Logistics", AccountingRegime.CORPORATE),
    # 11. Điện & Hạ tầng (3)
    StockUniverseItem("REE", "HOSE", "Điện & Hạ tầng", "Utilities & Infrastructure", AccountingRegime.CORPORATE),
    StockUniverseItem("POW", "HOSE", "Điện & Hạ tầng", "Utilities & Infrastructure", AccountingRegime.CORPORATE),
    StockUniverseItem("PC1", "HOSE", "Điện & Hạ tầng", "Utilities & Infrastructure", AccountingRegime.CORPORATE),
    # 12. Thủy sản (2)
    StockUniverseItem("VHC", "HOSE", "Thủy sản", "Seafood", AccountingRegime.CORPORATE),
    StockUniverseItem("ANV", "HOSE", "Thủy sản", "Seafood", AccountingRegime.CORPORATE),
    # 13. Dược phẩm (1)
    StockUniverseItem("DHG", "HOSE", "Dược phẩm", "Pharmaceuticals", AccountingRegime.CORPORATE),
)

VN50_SYMBOLS: tuple[str, ...] = tuple(item.symbol for item in VN50_UNIVERSE)
VN50_BY_SYMBOL: Dict[str, StockUniverseItem] = {item.symbol: item for item in VN50_UNIVERSE}


def load_bctc_sources(sources_csv_path: Optional[Path] = None) -> Dict[str, List[dict]]:
    """Load filing citation metadata from BCTC/sources.csv grouped by ticker symbol."""
    if sources_csv_path is None:
        sources_csv_path = Path(__file__).resolve().parent.parent.parent / "BCTC" / "sources.csv"
    if not sources_csv_path.exists():
        return {}

    grouped: Dict[str, List[dict]] = {}
    with sources_csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            code = (row.get("code") or "").strip().upper()
            if not code:
                continue
            report_type = (row.get("report_type") or "").strip()
            source_title = (row.get("source_title") or "").strip()
            note = (row.get("note") or "").strip()
            lower_blob = f"{report_type} {source_title} {note}".lower()
            entry = {
                "period": (row.get("period") or "").strip(),
                "report_type": report_type,
                "local_file": (row.get("file_path") or "").strip(),
                "source_url": (row.get("source_url") or "").strip(),
                "source_title": source_title,
                "note": note or None,
                "is_audited": "kiểm toán" in lower_blob,
                "is_reviewed": "soát xét" in lower_blob,
                "is_standalone_only": "bctc riêng" in lower_blob or "không hợp nhất" in lower_blob,
                "has_restatement_or_adjustment": "điều chỉnh" in lower_blob or "đính chính" in lower_blob,
            }
            grouped.setdefault(code, []).append(entry)
    return grouped

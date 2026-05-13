"""CSV ledger persistence."""

from __future__ import annotations

import yaml

from ledger.csv_store import load_ledger, save_ledger
from portfolio.ledger import PortfolioLedger
from portfolio.loader import load_portfolio_config
from portfolio.registry import PortfolioRuntimeRegistry


def _tiny_config(tmp_path, pid: str = "csv_roundtrip"):
    doc = {
        "schema_version": 1,
        "portfolio_name": "CSV Test",
        "portfolio_id": pid,
        "list_of_assets": ["ZZZ"],
        "initial_capital": 5000.0,
        "position_sizing_strategy": {"type": "fixed_percentage", "fraction": 0.1},
        "risk_tolerance": "low",
        "max_drawdown_threshold": 0.2,
        "stop_loss_rules": [],
        "take_profit_rules": [],
        "trade_frequency": "daily",
        "rebalancing_frequency": "none",
        "max_positions_allowed": 3,
    }
    p = tmp_path / "pf.yaml"
    p.write_text(yaml.safe_dump(doc), encoding="utf-8")
    return load_portfolio_config(p)


def test_save_load_roundtrip(tmp_path) -> None:
    cfg = _tiny_config(tmp_path)
    ledger = PortfolioLedger.from_config(cfg)
    ledger.cash = 4321.0
    ledger.realized_pnl = 12.5
    ledger.positions["ZZZ"] = {
        "quantity": 2.0,
        "avg_entry_price": 100.0,
        "mark_price": 101.0,
        "updated_at": "2026-01-01T00:00:00+00:00",
    }

    base = tmp_path / "csv_root"
    save_ledger(ledger, base)
    loaded = load_ledger(cfg, base)
    assert loaded is not None
    assert loaded.portfolio_id == cfg.resolved_portfolio_id()
    assert loaded.cash == 4321.0
    assert loaded.realized_pnl == 12.5
    assert float(loaded.positions["ZZZ"]["quantity"]) == 2.0
    assert loaded.positions["ZZZ"].get("updated_at") == "2026-01-01T00:00:00+00:00"


def test_positions_history_append(tmp_path) -> None:
    from ledger.csv_store import append_positions_history

    cfg = _tiny_config(tmp_path, pid="hist_pf")
    ledger = PortfolioLedger.from_config(cfg)
    ledger.stamp_positions_after_cycle(["ZZZ"], {"ZZZ": 55.0}, cycle_ts_iso="2026-05-01T12:00:00+00:00")
    base = tmp_path / "hist"
    append_positions_history(
        ledger,
        symbols=["ZZZ"],
        prices={"ZZZ": 55.0},
        cycle_ts="2026-05-01T12:00:00+00:00",
        correlation_id="cid-1",
        run_window_id="manual:x",
        base_dir=base,
    )
    append_positions_history(
        ledger,
        symbols=["ZZZ"],
        prices={"ZZZ": 56.0},
        cycle_ts="2026-05-01T13:00:00+00:00",
        correlation_id="cid-2",
        run_window_id="manual:y",
        base_dir=base,
    )
    hist = (base / "hist_pf" / "positions_history.csv").read_text(encoding="utf-8")
    assert hist.count("cid-1") == 1
    assert hist.count("cid-2") == 1
    assert "2026-05-01T12:00:00" in hist
    assert "2026-05-01T13:00:00" in hist


def test_registry_try_load_from_disk(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("LEDGER_PERSIST", "true")
    monkeypatch.setenv("LEDGER_DIR", str(tmp_path / "led"))
    from config.settings import get_settings

    get_settings.cache_clear()

    cfg = _tiny_config(tmp_path, pid="reg_csv_pf")
    ledger = PortfolioLedger.from_config(cfg)
    ledger.cash = 999.0
    save_ledger(ledger, get_settings().ledger_dir)

    reg = PortfolioRuntimeRegistry()
    pid = reg.register(cfg)
    ent = reg.get(pid)
    assert ent["ledger"].cash == 999.0

    get_settings.cache_clear()

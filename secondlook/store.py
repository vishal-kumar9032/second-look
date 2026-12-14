"""Local storage for scan snapshots and the founder's decision log.

Everything stays on the machine running the app, as plain JSON files.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from .models import Claim, Decision, Insight


class Store:
    def __init__(self, root: Path):
        self.root = Path(root)
        (self.root / "snapshots").mkdir(parents=True, exist_ok=True)
        (self.root / "decisions").mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _slug(company: str) -> str:
        return "".join(c.lower() if c.isalnum() else "-" for c in company).strip("-") or "company"

    def snapshot_path(self, company: str) -> Path:
        return self.root / "snapshots" / f"{self._slug(company)}.json"

    def load_snapshot(self, company: str) -> Optional[dict]:
        path = self.snapshot_path(company)
        if not path.exists():
            return None
        return json.loads(path.read_text())

    def previous_claims(self, company: str) -> list[Claim]:
        snap = self.load_snapshot(company)
        return [Claim.model_validate(c) for c in snap.get("claims", [])] if snap else []

    def previous_hashes(self, company: str) -> dict[str, str]:
        snap = self.load_snapshot(company)
        return dict(snap.get("page_hashes", {})) if snap else {}

    def save_snapshot(self, company: str, claims: list[Claim], page_hashes: dict[str, str]) -> Path:
        path = self.snapshot_path(company)
        data = {
            "saved_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "page_hashes": page_hashes,
            "claims": [c.model_dump() for c in claims if c.verified],
        }
        path.write_text(json.dumps(data, indent=2))
        return path

    def save_decisions(self, company: str, insights: list[Insight], decisions: list[Decision]) -> Path:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        path = self.root / "decisions" / f"{self._slug(company)}-{stamp}.json"
        path.write_text(
            json.dumps(
                {
                    "insights": [i.model_dump() for i in insights],
                    "decisions": [d.model_dump() for d in decisions],
                },
                indent=2,
            )
        )
        return path

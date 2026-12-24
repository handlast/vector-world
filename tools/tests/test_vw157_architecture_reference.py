"""Automated validation gate for VW-157 independent urban architecture reference.

Enforces Vector World Proof step 4 (make errors catchable):
- All 4 required building categories present with >= 3 real public-source cases each
- Required architectural fields (entrance, facade_rhythm, floor_proportion, setback, skyline, uncertainty)
- At least one HTTPS/HTTP public source URL per case
- Red-line policy flags remain false (no TW screenshots, no single style lock, no unlicensed downloads, no commercial copies)
- Negative counterexample checks verifying invalid records are rejected
"""

from __future__ import annotations

import json
import pathlib
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
DATA_PATH = REPO_ROOT / "data" / "VW-157-urban-architecture-reference.json"
ONE_PAGE_PATH = REPO_ROOT / "docs" / "VW-157-urban-architecture-one-page-ref.md"
SOURCES_PATH = REPO_ROOT / "docs" / "VW-157-urban-architecture-sources.md"

REQUIRED_CATEGORIES = ("retail", "apartment", "office", "corner_commercial")
REQUIRED_CASE_FIELDS = (
    "id",
    "name",
    "location",
    "entrance",
    "facade_rhythm",
    "floor_proportion",
    "setback",
    "skyline",
    "source_urls",
    "dimension_source_notes",
    "uncertainty",
    "reference_status",
)
REQUIRED_FALSE_FLAGS = (
    "uses_tw_sample_screenshots",
    "mandates_single_style",
    "downloads_unlicensed_assets",
    "copies_commercial_models",
    "live_browser_tested",
    "modifies_production_code",
)


def validate_reference(payload: dict) -> list[str]:
    """Return a list of validation errors; empty list means PASS."""
    errors: list[str] = []
    if payload.get("task_id") != "VW-157":
        errors.append("task_id must be VW-157")
    constraints = payload.get("constraints") or {}
    for flag in REQUIRED_FALSE_FLAGS:
        if constraints.get(flag) is not False:
            errors.append(f"constraints.{flag} must be explicitly false")

    categories = payload.get("categories") or {}
    seen_ids: set[str] = set()
    for cat in REQUIRED_CATEGORIES:
        if cat not in categories:
            errors.append(f"missing category: {cat}")
            continue
        cases = categories[cat].get("cases") or []
        if len(cases) < 3:
            errors.append(f"category {cat} has {len(cases)} cases (< 3)")
        dirs = categories[cat].get("optional_directions") or []
        if len(dirs) < 2:
            errors.append(f"category {cat} must list >= 2 optional directions (avoid single style lock)")
        for case in cases:
            cid = case.get("id", "<missing>")
            if cid in seen_ids:
                errors.append(f"duplicate case id: {cid}")
            seen_ids.add(cid)
            for field in REQUIRED_CASE_FIELDS:
                val = case.get(field)
                if not val:
                    errors.append(f"{cid}: missing/empty field {field}")
            status = case.get("reference_status")
            if status not in ("PARTIAL_PRIMARY_VERIFIED", "UNVERIFIED_LEAD_ONLY"):
                errors.append(f"{cid}: invalid reference_status")
            if status == "UNVERIFIED_LEAD_ONLY" and any(v != "UNKNOWN" for v in case.get("dimensions", {}).values()):
                errors.append(f"{cid}: unverified dimensions must be UNKNOWN")
            urls = case.get("source_urls") or []
            if not isinstance(urls, list) or not all(
                isinstance(u, str) and u.startswith("https://") for u in urls
            ):
                errors.append(f"{cid}: invalid source_urls")
    return errors


class TestVW157ArchitectureReference(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.payload = json.loads(DATA_PATH.read_text(encoding="utf-8"))

    def test_deliverable_files_exist(self) -> None:
        self.assertTrue(ONE_PAGE_PATH.is_file(), "missing one-page ref doc")
        self.assertTrue(SOURCES_PATH.is_file(), "missing detailed sources doc")
        self.assertTrue(DATA_PATH.is_file(), "missing structured JSON data")

    def test_positive_valid_payload(self) -> None:
        errors = validate_reference(self.payload)
        self.assertEqual(errors, [], f"unexpected validation errors: {errors}")

    def test_total_case_count_and_baseline(self) -> None:
        total = sum(len(v["cases"]) for v in self.payload["categories"].values())
        self.assertGreaterEqual(total, 12)
        self.assertEqual(
            self.payload["baseline_commit"],
            "6b2baf162e0a1d8c781e02e47cd035f457ffc820",
        )
        self.assertEqual(
            self.payload["prior_baseline_commit"],
            "b5661328dafdc4f80858f48e9b88ac65c2ec20ac",
        )

    def test_no_tw_screenshot_or_model_download_in_docs(self) -> None:
        for path in (ONE_PAGE_PATH, SOURCES_PATH):
            text = path.read_text(encoding="utf-8").lower()
            self.assertNotIn("tw_screenshot", text)
            self.assertNotIn(".glb", text)
            self.assertNotIn(".fbx", text)
            import re
            self.assertIsNone(re.search(r"\bfps\b", text))

    def test_negative_missing_source_url_fails(self) -> None:
        bad = json.loads(json.dumps(self.payload))
        bad["categories"]["retail"]["cases"][0]["source_urls"] = []
        errors = validate_reference(bad)
        self.assertTrue(any("source_urls" in e for e in errors))

    def test_negative_unverified_numeric_dimension_fails(self) -> None:
        bad = json.loads(json.dumps(self.payload))
        lead = next(c for g in bad["categories"].values() for c in g["cases"] if c["reference_status"] == "UNVERIFIED_LEAD_ONLY")
        lead["dimensions"]["height_m"] = 100
        self.assertTrue(any("unverified dimensions" in e for e in validate_reference(bad)))

    def test_negative_single_style_lock_fails(self) -> None:
        bad = json.loads(json.dumps(self.payload))
        bad["constraints"]["mandates_single_style"] = True
        errors = validate_reference(bad)
        self.assertTrue(any("mandates_single_style" in e for e in errors))

    def test_negative_fewer_than_three_cases_fails(self) -> None:
        bad = json.loads(json.dumps(self.payload))
        bad["categories"]["apartment"]["cases"] = bad["categories"]["apartment"]["cases"][:2]
        errors = validate_reference(bad)
        self.assertTrue(any("< 3" in e for e in errors))


if __name__ == "__main__":
    unittest.main()

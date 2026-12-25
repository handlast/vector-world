"""Phase-1 Single-Building Unified Research Toolchain (offline read-only).

Pipeline:
  Real urban building generation (planDistrict + generateBuilding)
  -> Real Three.js bakeSector (Node.js)
  -> Unified Building Record (versioned JSON metadata + raw binary TypedArrays)
  -> Independent IR & binary buffer verification
  -> Read-only adapters for the 5 archived tools (extrusion_prep, chc_offline,
     vw_depth_light, numeric_truth, facade_member_period_prep)
  -> Atomic publication & unified acceptance report.

Display and Eye artifacts are derived observations only and never write back to
authoritative geometry, collision, destruction, or world_game.py.
"""

SCHEMA_VERSION = 1
RECORD_SCHEMA = "vw-unified-building-record-v1"
REPORT_SCHEMA = "vw-toolchain-phase1-report-v1"

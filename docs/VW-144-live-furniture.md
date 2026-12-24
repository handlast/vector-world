# Ward live room-furniture trial (VW-144)

Default is **off**. To try it with the normal `/playtest` room, stop the existing
local server and restart it in the same terminal with
`VW_ROOM_FURNITURE_V2=1`. Example, from the checkout in Windows PowerShell:

```powershell
$env:VW_ROOM_FURNITURE_V2='1'
python -X utf8 engine/web_bridge.py --host 127.0.0.1 --port 0 --open-browser --entry '/playtest'
```

Select Shibuya Ward, then visit QFRONT lobby or MAGNET shop. Clear the variable
(`Remove-Item Env:VW_ROOM_FURNITURE_V2 -ErrorAction SilentlyContinue`) and restart
to restore the ordinary layout. The choice is per server start; it is not a
browser toggle. Other settings and browser entrypoints are unchanged.

This adds real existing collision/destruction members to **existing** rooms,
not the separate urban preview. It trades only optional non-solid floor-inlay
glyphs, one for each added furniture glyph, no additional active slot budget.
Non-inlay decoration, signage, authored furnishings, stairs and structure are
kept. A room is eligible only if the original whole room batch fits; otherwise
the previous streamer order is used without the added furniture. A separately
named trimmed non-solid decoration part keeps its local ledger rows distinct
from the untrimmed version. Source geometry, not camera or chunk slot number,
drives placements. The geometric design grid isn't a browser frame check.

No change to `world_game.py`, character physics, skill balance, fixed pool
capacity, supported building types, or the number of interior sites. It is a
trial for rooms that already load in live Ward, not a whole-city interior
release.

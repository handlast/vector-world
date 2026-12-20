"""Black-box smoke against a running bridge: no game script injection or pixel sampling."""
import argparse
import json
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from playwright.sync_api import sync_playwright


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--url", default="http://127.0.0.1:8767")
    ap.add_argument("--chromium", help="Optional Chromium executable; default is Playwright's Chromium")
    ap.add_argument("--default-off", action="store_true", help="Check normal entry without enabling recording")
    args = ap.parse_args()
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=args.chromium, args=["--use-angle=swiftshader"])
        page = browser.new_page(viewport={"width": 320, "height": 180})
        errors = []
        page.on("pageerror", lambda err: errors.append(str(err)))
        page.set_default_timeout(90000)
        if not args.default_off:
            # Change only the first arena document URL. Do not inject game code or modify a WS frame.
            def enable(route):
                u = urlsplit(route.request.url)
                q = dict(parse_qsl(u.query), frame_history="1")
                route.fulfill(status=302, headers={"Location": urlunsplit(u._replace(query=urlencode(q)))})
            page.route("**/?scene=**", enable, times=1)
        page.goto(args.url.rstrip("/") + "/playtest", wait_until="domcontentloaded")
        page.select_option("select[name=fighter]", "gojo")
        page.select_option("select[name=play]", "1")
        page.click("button[type=submit]", no_wait_after=True)
        page.wait_for_url("**/?scene=**", wait_until="commit")
        if args.default_off:
            page.wait_for_function("window.__vwDiag && __vwDiag.frameHistory().enabled === false", polling=250)
            assert not errors, errors
            print('{"default_off":true,"page_errors":[]}')
            return
        result = page.wait_for_function("""() => {
          const d=window.__vwDiag;
          if (!d || !document.querySelector('#socket-dot.online')) return false;
          const h=d.frameHistory();
          if (!h.enabled || h.retained<3 || h.epoch==null) return false;
          const row=d.frameHistory({segment:h.segment,render_frame_id:h.last_render_frame_id}).frames[0];
          if (row?.terrain_alignment!=='matched') return false;
          const old=d.frameHistory({segment:h.segment+'/invalid',render_frame_id:row.render_frame_id});
          return {segment:h.segment,retained:h.retained,render_frame_id:row.render_frame_id,
            state_seq:row.state_seq,terrain:row.terrain_alignment,viewpoint:row.camera.mode,
            matrix_lengths:[row.camera.world?.length,row.camera.projection?.length],
            viewport:row.camera.viewport_px,pixel_contribution:row.pixel_contribution,
            wrong_segment:old.status,page_ms:row.page_ms};
        }""", polling=250, timeout=120000).json_value()
        assert result["terrain"] == "matched" and result["matrix_lengths"] == [16, 16], result
        assert result["wrong_segment"] == "unknown_segment" and result["pixel_contribution"] == "not_measured", result
        assert not errors, errors
        print(json.dumps({"page_errors": errors, **result}))
        browser.close()


if __name__ == "__main__":
    main()

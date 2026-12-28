# CREATIVE-SELECTED-CONTROLS-1
Scope: ordinary creative construction only. No production or other gameplay touched, no main push.
Base tree: 9fff17eee346d4f671d82edab9cf3527b3d6677b
Candidate tree: 38c4db0e3d8158c7706306d7910c01a974d0bc2f
Both forward and reverse patches applied to the staged exact tree with git apply --index; reverse reproduced base, reapply reproduced candidate.
Standalone: Vector-World-Selected-Controls.html, 1,438,659 bytes, SHA256 d1f3fa787fb84592fe9dbddc9bf4cadfa30f9b9e8431926939ed3136724612e1.

## Actual candidate results
Old candidate actual touch selection of the starter roof showed overlapping y/z screen rectangles: x148.28 y349.31 and x148.59 y360.66, both 33x33. Thus the UI overlap was independently reproduced. The old precision rotation entry could open in emulated Chrome, so the user's inability to rotate on physical Android was not independently reproduced.
New selection control tags use the existing real local axes, collision-free screen placement against other controls/overlays and screen-space leader lines. Thin or end-on axes remain independently actionable. Two separately labelled object rotation controls use genuine source edits and controlled transaction previews; apply once or cancel, maintaining true source identity, dimensions/material and exact undo. Existing source rotation preserves real lowest world height; no fictitious physics, third axis, or child support propagation.
Final browser test suite: 32/32 pass, actual offline file:// entry using Chromium software WebGL2, actual mouse and CDP touch input. Checks include starter roof selection, visible leader, disjoint width/height/depth and rotation cluster at 430×900, 360×800, 320×640, camera pinch changed, true yaw and finite tilt preview, confirm, cancel, precise geometry six-buffer comparison, exact undo, dimensions independent, audio untouched during editing, actual new column touch and wall mouse rotation, nearest visible real member selection, no page errors/network.
Final browser evidence: final.log, final-evidence/evidence.json; screenshots captures/touch-roof-controls.png, captures/touch-roof-rotation-pending.png, captures/narrow-roof-controls.png. Screenshot capture used the same standalone and real viewport.
Limitations: emulated mobile touch, not physical Android/native GPU, full third-axis rotation not implemented (current XY polygon / local Z extrusion contract), no child follow or physical support graph. No automatic geometry restrictions added.

Additional previous-generation UI regression on this same standalone: all 21 checks passed, including desktop gradual mouse approach; optional suggestion preview, cancel and off; actual free-angle source rotation on an elevated host; touch tap, drag, cancellation and explicit placement matching exact final source; no errors/network. Evidence: regression-preview.log.

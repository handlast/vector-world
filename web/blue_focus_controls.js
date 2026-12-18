// An existing, owned anchor enables these contextual actions. No seventh loadout slot.
const SHORTCUTS = { BracketLeft: "softer", BracketRight: "stronger", Backslash: "ride" };
const OPTIONS = [["softer", "[", "缓引"], ["stronger", "]", "凝引"], ["ride", "＼", "借势"]];
export function ownedBlue(packet, owner) {
  return owner && packet?.director?.limitless_orbs?.find(o =>
    o.kind === "blue_persistent" && o.owner === owner && o.remaining > 0) || null;
}
export function availableFocus(field, mode) {
  if (!field || field.output_mode === "standby" || field.focus_mode || field.cooldown > 0 || field.remaining <= .60) return false;
  return mode === "ride" || (mode === "stronger" && field.level < 3) || (mode === "softer" && field.level > 1);
}
export function mountBlueFocus(bar, currentOwner, send) {
  const group = document.createElement("span");
  group.id = "blue-focus-controls";
  // A separate centered row keeps all three actions on screen, even when
  // the normal ten-slot strip is wider than a small landscape viewport.
  group.style.cssText = "position:absolute;bottom:calc(100% + 4px);left:50%;transform:translateX(-50%);display:inline-flex;align-items:center;justify-content:center;gap:7px;width:max-content;max-width:92vw;padding:2px 7px;border:1px solid #447783;border-radius:8px;background:#0b1624ee;color:#9deaff";
  const label = document.createElement("small");
  group.append(label);
  let field = null;
  function act(mode) {
    if (field?.owner !== currentOwner() || !availableFocus(field, mode)) return;
    send({type: "blue_focus", actor_id: field.owner, field_id: field.id, mode});
  }
  const buttons = OPTIONS.map(([mode, key, name]) => {
    const button = document.createElement("button");
    button.type = "button"; button.className = "fps-slot";
    button.textContent = key + " " + name;
    button.addEventListener("click", e => { e.stopPropagation(); act(mode); });
    group.append(button);
    return [mode, button];
  });
  window.addEventListener("keydown", e => {
    const mode = SHORTCUTS[e.code];
    if (!mode || e.repeat || e.ctrlKey || e.metaKey || e.altKey || !field || field.owner !== currentOwner() ||
        e.target?.matches?.("input,textarea,select,[contenteditable=true]")) return;
    e.preventDefault(); act(mode);
  });
  return (packet) => {
    field = ownedBlue(packet, currentOwner());
    if (!field) { group.remove(); return; }
    if (group.parentNode !== bar) bar.append(group);
    const standby = field.output_mode === "standby";
    label.textContent = standby ? "苍留场 · 按住 1 续咏／点按引爆" : field.focus_mode ? "苍 · 续咏中" : "苍 · 吸力 " + field.level + "/3";
    for (const [mode, button] of buttons) {
      button.style.display = standby ? "none" : "";
      button.disabled = !availableFocus(field, mode);
    }
  };
}

// Project only an actual server-owned field in view space (-Z forward);
// the wheel setpoint can differ because of walls and finite travel speed.
export function blueBearing({x,y,z}, projection) {
  const metres = Math.hypot(x,y,z);
  const dx = x * projection[0], dy = -y * projection[5];
  const backward = z >= 0;
  const edge = backward || Math.abs(dx) > -.8*z || Math.abs(dy) > -.54*z;
  const k = Math.max(.0001, Math.abs(dx)/.8, Math.abs(dy)/.54, backward ? 0 : -z);
  const straightBack = backward && Math.hypot(x,y) < .01 * Math.max(1, metres);
  const angle = straightBack ? 2 : Math.round(Math.atan2(dy,dx)*4/Math.PI);
  return {
    left: 50 + 50 * dx/k, top: straightBack ? 77 : 50 + 50 * dy/k,
    arrow: edge ? "→↘↓↙←↖↑↗"[(angle+8)%8] : "◇",
    distance: Math.round(metres * 10) / 10,
  };
}

export function mountBlueLocator(viewPoint) {
  const tag = document.createElement("span");
  tag.id = "fps-blue-anchor";
  tag.hidden = true;
  tag.style.cssText = "position:fixed;pointer-events:none;z-index:28;transform:translate(-50%,calc(-100% - 22px));padding:2px 6px;color:#adf7ff;border:1px solid #72f2ff66;border-radius:5px;background:#071423cf;white-space:nowrap;font:bold 12px system-ui";
  document.body.appendChild(tag);
  return (field,camera) => {
    if (!field?.pos) { if (!tag.hidden) tag.hidden = true; return; }
    camera.updateMatrixWorld();
    viewPoint.fromArray(field.pos).applyMatrix4(camera.matrixWorldInverse);
    const hint = blueBearing(viewPoint,camera.projectionMatrix.elements);
    const text = `${hint.arrow} 苍 ${hint.distance}m`;
    if (tag.textContent !== text) tag.textContent = text;
    tag.style.left = hint.left.toFixed(2) + "%";
    tag.style.top = hint.top.toFixed(2) + "%";
    if (tag.hidden) tag.hidden = false;
  };
}

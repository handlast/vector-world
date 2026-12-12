// View ownership is presentation-only; it never changes authoritative aim.
export const orbitInputEnabled = (mode) => mode === "orbit" || mode === "cinematic";
export const firstPersonFov = (aspect) => aspect < 1 ? 66 : 59;

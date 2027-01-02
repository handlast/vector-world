// Standing-to-haunch posture in the existing rat rig's metric coordinates.
// The eye equation is the same two nested rig pivots, not a camera-only offset.
export const RAT_SEAT_POSE=Object.freeze({torsoBase:.135,torsoLift:.011,torsoPitch:.45,headCounterPitch:-.12,hindY:-.012,hindZ:-.018,hindPitch:-.3,foreTuck:.4,tailCounterPitch:-.30});
export function seatWeight(v){return Math.max(0,Math.min(1,Number.isFinite(v)?v:0));}
export function seatedEyeHeight(weight=1){
 const t=seatWeight(weight),a=RAT_SEAT_POSE.torsoPitch*t,b=RAT_SEAT_POSE.headCounterPitch*t;
 const hy=.055+.018*Math.cos(b)+.048*Math.sin(b),hz=-.155+.018*Math.sin(b)-.048*Math.cos(b);
 return RAT_SEAT_POSE.torsoBase+RAT_SEAT_POSE.torsoLift*t+hy*Math.cos(a)-hz*Math.sin(a);
}

import {
  createControlPointWall, evaluateWallSuggestion, moveControlPoint, removeControlPoint,
} from '../creative_corner_stroke_fit/control_point_wall.mjs';
import { gestureControlPoints, planGesture } from './gesture.mjs';

export const CONTROL_PATH_LIMIT_M = 5.00001;

function whenClosed(samples,error) {
  if (samples.length < 4) throw error;
  const [x,z]=samples[0], [lastX,lastZ]=samples.at(-1);
  if (Math.hypot(lastX-x,lastZ-z) > .18) throw error;
  try {
    if (evaluateWallSuggestion(samples).status==='suggest_close') return Error('CONTROL_SUGGEST_CLOSE');
  } catch {}
  return error;
}

// The experimental shape owns only two endpoints and an optional corner.
// The ordinary raw-path topology check always runs before taking a shortcut.
export function proposeControlWall(samples,options) {
  let points;
  try { points=gestureControlPoints(samples); }
  catch (error) { throw whenClosed(samples,error); }
  const distance=Math.hypot(points.at(-1)[0]-points[0][0],points.at(-1)[1]-points[0][1]);
  if (points.length>3 && distance<=.18) throw Error('CONTROL_SUGGEST_CLOSE');
  if (points.length>3) throw Error('CONTROL_ONE_CORNER');
  const {idPrefix,role,construction,height,depthM,baseY}=options;
  return createControlPointWall({id:idPrefix,points,role,construction,height,depthM,baseY});
}

export function planControlWall(wall,options,mode) {
  if (wall.closed || wall.points.length>3) throw Error('CONTROL_ONE_CORNER');
  if (wall.points.some(point=>point.some(value=>Math.abs(value)>CONTROL_PATH_LIMIT_M))) {
    throw Error('CONTROL_OUTSIDE_PLATFORM');
  }
  // Accept the original constructor and recipe, never Helium's segment DTO.
  // A dragged corner can't silently delete a segment or renumber its ID.
  const plan=planGesture(wall.points,{...options,mode,simplifyTolM:0});
  if (plan.specs.length!==wall.points.length-1) throw Error('CONTROL_USE_STRAIGHTEN');
  return plan;
}

export function editControlWall(wall,index,point) {
  return moveControlPoint(wall,index,point);
}

export function straightenControlWall(wall) {
  if (wall.points.length!==3) return wall;
  return removeControlPoint(wall,1);
}

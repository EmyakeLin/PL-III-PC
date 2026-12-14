import { Euler, Quaternion, Vector3, PerspectiveCamera } from '../vendor/three.core.js';

export const xyz=(...args)=>new Vector3(...args);
export const rad=Math.PI/180;
export const clamp=(v,lo=0,hi=1)=>Math.max(lo,Math.min(hi,v));
const turn=angles=>new Quaternion().setFromEuler(new Euler(...angles.map(a=>a*rad),'YXZ'));
export const target=xyz(0,1.13,1.86);

// Fixed bone lengths and a pole direction keep the joint on its authored side
// of the line of action, even at extension.
export function bend(root, goal, pole, a, b) {
  const axis = goal.clone().sub(root);
  const d = clamp(axis.length(), Math.abs(a - b) + .0001, a + b - .0001);
  if (!axis.lengthSq()) axis.set(0,-1,0);
  axis.normalize();
  const forward = (d*d + a*a - b*b) / (2*d);
  let out = pole.clone().addScaledVector(axis, -pole.dot(axis));
  if (out.lengthSq() < 1e-8) out = xyz(1,0,0).cross(axis);
  if (out.lengthSq() < 1e-8) out = xyz(0,1,0).cross(axis);
  const joint = root.clone().addScaledVector(axis, forward)
    .addScaledVector(out.normalize(), Math.sqrt(Math.max(0, a*a - forward*forward)));
  return [joint, root.clone().addScaledVector(axis, d)];
}


export function rig(p) {
  const base=xyz(...p.hip), torso=turn(p.torso), head=torso.clone().multiply(turn(p.head));
  const pelvis=turn(p.pelvis);
  const socket=s=>xyz(.074*s,0,0).applyQuaternion(pelvis);
  // Settle the hips into the available reach before solving either leg.
  // A turn of the shoulders must not pull a planted foot off its mark.
  for(const [s,foot] of [[-1,p.back],[1,p.front]]) {
    const offset=socket(s);
    const dx=base.x+offset.x-foot[0], dz=base.z+offset.z-foot[2];
    const limit=Math.sqrt(Math.max(0,.8498**2-dx*dx-dz*dz));
    base.y=Math.min(base.y,foot[1]+limit-offset.y);
  }
  const local=(...point)=>xyz(...point).applyQuaternion(torso).add(base);
  function arm(s,wrist) {
    const shoulder=local(.148*s,.349+Math.max(0,wrist[1])*.078,.002);
    const direction=xyz(...wrist).applyQuaternion(torso);
    const pole=xyz(s*.23,-.74,-.67).applyQuaternion(torso);
    const [elbow,end]=bend(shoulder,shoulder.clone().add(direction),pole,.276,.27);
    return {shoulder,elbow,end};
  }
  function leg(s,foot) {
    const thigh=base.clone().add(socket(s));
    const kneeOut=s>0 ? -.43+.74*p.focus : -.16-.57*p.focus;
    const [knee,heel]=bend(thigh,xyz(...foot),xyz(kneeOut,0,1),.427,.423);
    const drop=clamp(heel.y-.043,.043,.144);
    const stride=Math.sqrt(.184**2-drop*drop);
    const angle=s<0 ? -.09-.5*p.focus : .18;
    const toe=heel.clone().add(xyz(Math.sin(angle)*stride,-drop,Math.cos(angle)*stride));
    return {thigh,knee,heel,toe};
  }
  const right=arm(-1,p.right),left=arm(1,p.left);
  const direction=xyz(0,1,0).applyQuaternion(turn(p.blade)).applyQuaternion(torso);
  const toward=target.clone().sub(right.end).normalize();
  const correction=new Quaternion().setFromUnitVectors(direction,toward);
  direction.applyQuaternion(new Quaternion().slerp(correction,p.contact));
  const tip=right.end.clone().addScaledVector(direction,1.027);
  return {
    base,waist:local(0,.122,0),neck:local(0,.436,0),
    crown:local(0,.454,.01).add(xyz(0,.219,.007).applyQuaternion(head)),
    up:xyz(0,1,0).applyQuaternion(head),gaze:xyz(0,0,1).applyQuaternion(head),
    right,left,tip,lead:leg(1,p.front),rear:leg(-1,p.back),
  };
}

// Start/end azimuth, elevation, view height, focus y/z, roll and FOV.
const lenses={
  portrait:[-22,-55,2,2.21,.916,-.045,-1,25],
  side:[-66,-56,4,2.25,.946,.73,3,33],
  wide:[-71,-81,3,2.29,.925,.731,5,39],
  below:[-63,-57,-10,2.32,1.021,.48,-8,40],
  rise:[-72,-44,-10,2.73,1.25,.41,5,34],
  fall:[-57,-82,27,2.36,1.12,.76,-14,42],
  break:[-32,-24,12,1.35,1.07,.17,14,30],
  reverse:[-134,-114,12,2.4,.89,.66,4,36],
  end:[-46,-21,0,2.17,.932,.495,-2,25],
  face:[-28,-28,2,.912,0,0,0,21],
  full:[-24,-24,2,2.61,1.114,.212,0,24],
  low:[-49,-49,-17,2.22,1,.39,0,43],
  back:[-142,-142,13,2.5,.87,.56,0,36],
};


export function framing(frame,r,view,w,h) {
  const {segment,ms,effects}=frame;
  const key=view.lens==='auto'?segment.shot:view.lens;
  const [a,b,el,span,y,z,roll,fov]=lenses[key];
  const u=clamp((ms-segment.shotAt)/1180);
  const yaw=(a+(b-a)*u+view.pan)*rad;
  const focus=key==='face' ? r.crown.clone().add(xyz(0,-.081,0)) : xyz(0,y+(key==='portrait' ? .263*u : 0),z);
  const impact=effects.at(-1);
  const force=impact&&view.lens==='auto'? clamp(1-impact.age/172)**2 : 0;
  const size=span*view.zoom*(key==='portrait'?1-.27*u:1)*Math.max(1,(key==='face' ? .81 : ['portrait','full','end'].includes(key) ? 1.03 : 1.47)*h/w);
  const distance=size/(2*Math.tan(fov*rad/2))*(1-force*.061);
  const lower=Math.asin(clamp((.085-focus.y)/distance,-1,0));
  const pitch=Math.max(lower,clamp(el+view.tilt,-48,68)*rad);
  const camera=new PerspectiveCamera(fov,w/h,.01,80);
  camera.position.copy(focus).add(xyz(distance*Math.cos(pitch)*Math.sin(yaw),
    distance*Math.sin(pitch),distance*Math.cos(pitch)*Math.cos(yaw)));
  camera.lookAt(focus);
  const tilt=rad*(roll+force*Math.sin(ms*.19)*1.8);
  camera.rotateZ(tilt);
  camera.updateMatrixWorld();
  const factor=h/(2*Math.tan(fov*rad/2));
  function project(point) {
    const v=point.clone().applyMatrix4(camera.matrixWorldInverse);
    const depth=Math.max(-v.z,distance*.38);
    const scale=factor/depth;
    return {x:w/2+v.x*scale,y:h/2-v.y*scale,depth,scale};
  }
  return {key,project,yaw,pitch,tilt,camera};
}

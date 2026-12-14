import { clamp, xyz } from './rig.js';
import { placeProp } from './prop.js';

// Three flat colours. The projected joints set the contour proportions.
const ink='#101634', blue='#164fea', paper='#fffef9';
function at(c,j,angle,draw) {
  c.save();
  c.translate(j.x,j.y);
  c.rotate(angle);
  c.scale(j.scale/1000,j.scale/1000);
  draw();
  c.restore();
}

function head(p,h,angle,side,front,down,pose) {
  const {c,path}=p;
  at(c,h,angle,()=>{
    path('M-248 133 C-278 -131 -155 -265 4 -265 Q250 -262 240 55 Q234 158 265 220 Q195 178 158 133 Q-52 254 -213 130 L-255 228Z',ink);
    const open=clamp((front+.24)/.61);
    if(!open) return;
    c.save();
    c.translate(side*(101+108*(1-open)),down*47);
    c.scale((1-.29*Math.abs(side))*open,1);
    // The negative space under the fringe is the entire face.
    path('M-170 66 Q-109 62 -55 4 L-80 55 Q-7 36 28 -51 Q54 12 115 48 L98 11 Q139 45 172 49 L168 116 Q155 177 9 216 Q-122 192 -161 119Z',paper,ink,8);
    for(const s of [-1,1]) {
      const visible=clamp((front+.077+Math.max(0,-side*s))/.61);
      c.save();
      c.translate(s*(82-23*Math.abs(side))+side*6,106);
      c.rotate(s*(.095-.21*pose.focus));
      c.scale(s*visible,pose.blink ? .08 : 1);
      path('M-34 -7 Q-22 -17 43 -18 L3 29 Q-21 28 -27 -6Z',blue);
      c.restore();
    }
    c.restore();
    for(const s of [1,-1]) {
      const near=clamp(.8+.72*s*side);
      c.save();
      c.scale(s,1);
      c.translate(61*side*s,-5);
      path('M-180 -97 Q-230 149 -103 291 Q-151 133 -116 -4Z',ink);
      c.globalAlpha=near;
      path('M-208 -65 Q-186 14 -129 41 L-167 32 L-143 84Z',blue);
      c.restore();
    }
  });
}

function hair(p,h,flow,wind,t) {
  const {c,ribbon}=p;
  at(c,h,0,()=>{
    const x=flow*(672+574*wind)+36*Math.sin(t*3.3);
    const y=718-406*wind+31*Math.cos(t*3.8);
    // A broad sweep and its coloured reverse share a line of action.
    ribbon([0,-43,10,510-370*wind,1.34*x,y-227,x*.72,y+203],247,ink);
    ribbon([0,24,-47,489-327*wind,1.38*x,y-220,x*.66,y+270],155,blue);
    ribbon([0,22,58,512-382*wind,1.23*x,y-221,x*.46,y+206],92,ink);
    for(const s of [-1,1]) {
      ribbon([s*162,25,s*208,398-172*wind,x+s*489,y-277,x+s*195,y+144],53,ink);
    }
  });
}

function leg(p,{thigh,knee,heel,toe}) {
  const {c,path}=p;
  at(c,heel,0,()=>{
    const u=heel.scale/1000;
    const point=(j,dx=0,dy=0)=>`${(j.x-heel.x)/u+dx} ${(j.y-heel.y)/u+dy}`;
    const angle=Math.atan2(knee.x-heel.x,heel.y-knee.y);
    const x=Math.cos(angle),y=Math.sin(angle);
    const k=t=>point(knee,t*x,t*y);
    const calf=(r,t)=>`${(knee.x-heel.x)*t/u+x*r} ${(knee.y-heel.y)*t/u+y*r}`;
    path(`M${point(thigh,-78)} Q${k(-51)} ${calf(-64,.91)} C${calf(-71,.78)} ${calf(-47,.47)} ${calf(-43,-.07)} L${calf(44,-.07)} Q${calf(53,.44)} ${k(61)} Q${k(72)} ${point(thigh,82)}Z`,ink);
    const dx=(toe.x-heel.x)/u,dy=(toe.y-heel.y)/u;
    c.scale(dx<0?-1:1,1);
    c.rotate(Math.atan2(Math.max(0,dy-55),Math.max(Math.abs(dx),114)));
    const length=Math.max(69,Math.hypot(dx,dy-43)+27);
    path(`M-40 -22 L41 -20 Q48 10 ${length-19} 29 Q${length+11} 35 ${length+16} 81 L-52 83Z`,ink);
  });
}

function dress(p,base,legs,flow,wind,t,clearance) {
  const {c,path}=p;
  at(c,base,0,()=>{
    const u=base.scale/1000;
    const knees=legs.map(({knee})=>[(knee.x-base.x)/u,(knee.y-base.y)/u]);
    const y=clamp(.77*Math.min(...knees.map(k=>k[1]))+31,66,343);
    const lift=clamp((283-y)/209);
    const drift=flow*(165+784*wind)+33*Math.sin(3*t);
    const edge=s=>{
      const knee=Math.max(0,...knees.map(k=>s*k[0]));
      const spread=Math.max(334,knee+103);
      const height=clamp(.84+s*drift*.00127);
      const drop=y+(Math.min(847-374*wind,1000*clearance-86)-y)*height;
      const outer=s*(spread+62+Math.max(0,drift*s)*.56);
      const corner=`${outer+s*54} ${drop-height*193-14}`;
      const point=`${outer-s*43} ${drop+61}`;
      const hip=`${s*(119+knee*.63)} ${158-257*lift}`;
      const turn=`${s*(spread*.62+height*63)} ${y+36}`;
      return {corner,point,hip,turn};
    };
    const a=edge(-1),b=edge(1);
    // Both halves share the same tangent at the highest point of the hem.
    const rim=`C${a.turn} ${b.turn} ${b.point}`;
    const underside=`M${a.corner} L${a.point} ${rim} L${b.corner}`;
    path(`${underside} Q${b.hip} 111 -111 L-111 -111 Q${a.hip} ${a.corner}Z`,ink);
    path(`${underside} C${b.turn} ${a.turn} ${a.corner}Z`,blue);
  });
}

function torso(p,b,n,side,front) {
  const {c,path}=p;
  at(c,b,Math.atan2(n.x-b.x,b.y-n.y),()=>{
    c.scale(1,Math.max(.6,Math.hypot(n.x-b.x,n.y-b.y)/(.436*b.scale)));
    path('M-117 -64 Q-129 -224 -174 -328 Q-151 -381 -61 -394 L-65 -459 L62 -459 L56 -394 Q167 -370 170 -327 Q119 -174 116 -64Z',paper,ink,12);
    path('M-125 -135 Q0 -101 125 -135 L122 -37 L0 56 L-122 -37Z',ink);
    path('M-65 -436 L-75 -504 L75 -504 L65 -436Z',ink);
    if(front>.04) {
      c.save();
      c.translate(97*side,-358);
      c.scale(clamp(front+.21),1);
      path('M0 1 L-73 -26 L-59 36 L-11 14 L-33 136 L2 83 L38 152 L12 14 L60 36 L72 -26Z',ink);
      c.restore();
    }
    c.translate(-78+27*side,-82);
    path('M0 -43 Q3 -2 37 6 Q3 9 0 52 Q-4 10 -40 6 Q-4 3 0 -43Z M0 51 L11 165 L-32 200Z',blue);
  });
}

// One expanding curve from shoulder to cuff, with no drawn elbow joint.
function arm(p,{shoulder:a,elbow:b,end:h},prop,tip) {
  const {c,path,round}=p;
  const angle=Math.atan2(b.x-h.x,h.y-b.y);
  at(c,h,angle,()=>{
    const u=h.scale/1000;
    const dx=(a.x-h.x)/u,dy=(a.y-h.y)/u;
    const x=dx*Math.cos(angle)+dy*Math.sin(angle);
    const y=dy*Math.cos(angle)-dx*Math.sin(angle);
    const joint=-Math.hypot(b.x-h.x,b.y-h.y)/u;
    const axis=Math.atan2(x,joint-y);
    const top=(r,d=0)=>`${x+Math.cos(axis)*r+Math.sin(axis)*d} ${y+Math.sin(axis)*r-Math.cos(axis)*d}`;
    const edge=`M${top(-57)} C${top(-56,78)} ${top(56,78)} ${top(57)} Q${top(63,-106)} 84 ${joint} Q139 -116 62 -36 L-82 -21 Q-128 -124 -77 ${joint} Q${top(-65,-128)} ${top(-57)}Z`;
    path(edge,paper,ink,8);
    round(x,y,58,58,paper);
    path('M-53 -35 L49 -42 L24 37 L-22 57Z',ink);
  });
  if(prop) {
    placeProp(c,prop,h,tip);
    at(c,h,angle,()=>path('M-33 -27 L30 -23 L32 15 L4 39 L-31 17Z',ink));
  }
}

export function figure(p,frame,r,cam,t,prop) {
  const {project,camera}=cam;
  const map=part=>Object.fromEntries(Object.entries(part).map(([key,j])=>[key,project(j)]));
  const h=project(r.crown),up=project(r.crown.clone().addScaledVector(r.up,.2));
  const angle=Math.atan2(up.x-h.x,h.y-up.y);
  const across=xyz(1,0,0).applyQuaternion(camera.quaternion);
  const view=camera.position.clone().sub(r.crown).normalize();
  const facing=r.gaze.dot(view),side=r.gaze.dot(across);
  const chest=r.left.shoulder.clone().sub(r.right.shoulder).normalize()
    .cross(r.neck.clone().sub(r.base).normalize());
  const flow=-across.z;
  const {pose}=frame;
  const base=project(r.base),neck=project(r.neck),wind=pose.wind;
  const back=facing<-.27;
  const right=map(r.right),left=map(r.left);
  const arms=[right,left].sort((a,b)=>b.shoulder.depth-a.shoulder.depth);
  const drawArm=a=>arm(p,a,a===right?prop:null,project(r.tip));
  if (!back) hair(p,h,flow,wind,t);
  const hidden=arms[0].end.depth>neck.depth+.04;
  if(hidden) drawArm(arms[0]);
  const legs=[map(r.lead),map(r.rear)];
  for (const part of legs) leg(p,part);
  dress(p,base,legs,flow,wind,t,r.base.y);
  torso(p,base,neck,chest.dot(across),chest.dot(view));
  if (back) hair(p,h,flow,wind,t);
  const inFront=a=>a.end.depth<h.depth-.06 && a.end.y<h.y+.241*h.scale;
  const visible=arms.slice(hidden?1:0);
  for (const a of visible) if (!inFront(a)) drawArm(a);
  head(p,h,angle,side,facing,r.up.dot(view),pose);
  for (const a of visible) if (inFront(a)) drawArm(a);
}

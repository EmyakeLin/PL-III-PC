import { clamp, xyz } from './rig.js';
import { placeProp } from './prop.js';

// Work in the camera's unrolled plane at the scale of the pelvis.
const ink='#131d3a', paper='#fffdf7', blue='#215af0', light='#58ceff';

function ease(a,b,x) {
  const u=clamp((x-a)/(b-a));
  return u*u*(3-2*u);
}

// Use the view from each joint, so that an off-axis pose in a wide
// shot and a centred portrait keep the same landmarks at the same yaw.
export function headView(r,camera) {
  const view=camera.position.clone().sub(r.crown).normalize();
  const right=r.up.clone().cross(r.gaze);
  const down=r.up.dot(view);
  const x=-right.dot(view), z=r.gaze.dot(view);
  const len=Math.hypot(x,z) || 1;
  const front=z/len, side=x/len;
  return {front,side,down,profile:ease(.95,.06,front),
    away:ease(.015,-.45,front), farEye:ease(.49,.804,front)};
}

// The heel and toe have different heights in the rig. Project their
// sole contacts separately. In a head-on view the nearer end hides the
// other, and the outline converges to the same shape from either side.
export function sole(foot,cam) {
  const {project,tilt}=cam;
  const origin=project(foot.heel);
  function bottom(joint,rise) {
    const pt=project(joint.clone().add(xyz(0,-rise,0)));
    const x=1000*(pt.x-origin.x)/origin.scale, y=1000*(pt.y-origin.y)/origin.scale;
    return {x:x*Math.cos(tilt)+y*Math.sin(tilt),y:y*Math.cos(tilt)-x*Math.sin(tilt)};
  }
  const rear=bottom(foot.heel,.086), front=bottom(foot.toe,.043);
  const span=Math.abs(front.x);
  const profile=ease(0,97,span);
  const low=Math.max(front.y,rear.y);
  return {dir:front.x<0?-1:1,profile,length:64+span*.81,
    heel:low+(rear.y-low)*profile, toe:low+(front.y-low)*profile};
}


// All of the skirt, including its long side, is one hem. Its middle
// clears the higher knee. Turn it down across both calves from behind.
export function cutSkirt(base,legs,flow,wind,t,clearance,front,side) {
  const knees=legs.map(({knee:k})=>[(k.x-base.x)*1000/base.scale,(k.y-base.y)*1000/base.scale]);
  const rise=clamp((357-Math.min(...knees.map(k=>k[1])))/327);
  const drift=flow*(364+620*wind)+20*Math.sin(t*3);
  const high=488-289*rise,low=clearance*1000-114-wind*224;
  const mid=high+(low-high-17)*ease(.19,-.77,front);
  function edge(s) {
    const reach=Math.max(...knees.map(([x])=>s*x));
    const lift=Math.max(...knees.map(([x,y])=>ease(-151,151,s*x)*clamp((355-y)/294)));
    const air=Math.max(0,drift*s);
    const x=s*Math.max(355+air*.54,reach+122);
    const turn=clamp(air/377+ease(0,-1,front+s*side*.38));
    const y=high+72+turn*(low-high-72)-134*lift;
    const hip=`${s*(160+193*lift)} ${18-146*lift}`, knee=`${x*.94} ${y*.63-147*lift}`;
    return {x,y,hip,knee};
  }
  return {left:edge(-1),right:edge(1),mid,drift};
}

// The sleeve is one curve from shoulder to hand. Leave the inner cap
// open so the shoulder and blouse share the same white shape.
function sleeve(p,s,m,w,pass) {
  const {c,path,line}=p;
  const angle=Math.atan2(s.x-w.x,w.y-s.y);
  const cos=Math.cos(angle),sin=Math.sin(angle);
  const h=Math.max(0,Math.hypot(w.x-s.x,w.y-s.y)-24);
  const bend=clamp(((m.x-s.x)*cos+(m.y-s.y)*sin)*1.67,-h*.79,h*.79);
  const y=clamp((m.y-s.y)*cos-(m.x-s.x)*sin,h*.27,h*.76);
  const bell=97+61*ease(60,350,h);
  const d=`M-64 0 C-65 -88 65 -88 64 0
    C66 ${y*.56} ${bend+bell} ${y+h*.12} 45 ${h}
    Q34 ${h+9} 29 ${h+7} C34 ${h+55} -23 ${h+64} -30 ${h+7}
    L-47 ${h} C${bend-bell} ${y+h*.12} -66 ${y*.56} -64 0Z`;
  c.save();
  c.translate(s.x,s.y);
  c.rotate(angle);
  if(pass==='edge') line(d,ink,17);
  else {
    path(d,paper);
    if(pass==='join') {
      const border=p.wash(0,13,0,Math.min(125,41+h*.29),'#131d3a00',ink);
      line(d,border,9);
    } else line(d,ink,10);
  }
  c.restore();
}

// Curve the leg to the ankle. Its tangent meets the shoe, even on a
// raised heel. The two ends of the sole stay on their projected marks.
function step(p,leg,cam,j) {
  const f=j(leg.heel),k=j(leg.knee),b=j(leg.thigh);
  const {dir,heel,toe,length}=sole(leg,cam);
  const {c,path}=p;
  c.save();
  c.translate(f.x,f.y);
  c.scale(dir*f.scale,f.scale);
  const x=(k.x-f.x)/f.scale*dir, y=(k.y-f.y)/f.scale;
  const u=(b.x-f.x)/f.scale*dir, v=(b.y-f.y)/f.scale;
  const r=Math.max(1,Math.hypot(x,y)),dx=x/r,dy=y/r;
  const shin=(width,t)=>[x*t-width*dy,y*t+width*dx];
  const roll=clamp((toe-heel)/79);
  path(`M${u-75} ${v} Q${x-73} ${y-56} ${shin(-57,.9)}
    C${shin(-89,.65)} ${shin(-44,.27)} ${shin(-44,0)}
    Q${-60+13*roll} ${heel*.52} ${-57+13*roll} ${heel-15*roll} L-10 ${heel}
    L3 ${heel-20*(1-roll)} Q${length*.37} ${toe+7} ${length+5} ${toe-3}
    Q${length+21} ${toe-48} ${length-22} ${toe-64}
    Q${48+roll*37} ${toe-64-roll*62} ${shin(46,.025)}
    Q${shin(46,.47)} ${shin(56,.95)}
    Q${x+76} ${y-35} ${u+65} ${v}Z`,ink);
  c.restore();
}

function hair(p,h,draft,wind) {
  const {c,path,wash}=p;
  const x=Math.abs(draft)+205,y=948-505*wind;
  c.save();
  c.translate(h.x,h.y);
  const fan=ease(0,311,Math.abs(draft));
  c.scale(draft<0?-1:1,1);
  c.globalAlpha=fan;
  // Both feather tips run out along the same arc.
  path(`M-91 50 C${x*.03} ${y*.67} ${x*.96} ${y*.33} ${x*.94} ${y}
    Q${x*.85} ${y*.78} ${x*.53} ${y*.73}
    Q${x*.77} ${y*.86} ${x*.73} ${y*1.11}
    C${x*.61} ${y*.82} ${-152+x*.12} ${y*.88} -160 143Z`,
    wash(0,0,x*.76,y*1.23,light,[.62,'#165ef8'],[.82,'#5736e8'],'#e02590'));
  c.globalAlpha=1;
  // Collapse the split into a symmetric fall when the camera looks
  // along the draft. Crossing that axis must not flip the silhouette.
  const a=(rest,full)=>rest+fan*(full-rest);
  path(`M-184 -68 Q0 -216 184 -68
    C205 ${a(116,y*.43)} ${a(197,x*.99)} ${a(355,y*.19)} ${a(207,x)} ${a(533,y*.72)}
    Q${a(132,x*.81)} ${a(505,y*.49)} ${a(0,x*.46)} ${a(488,y*.50)}
    C${a(0,x*.68)} ${a(488,y*.6)} ${a(0,x*.88)} ${a(488,y*.64)} ${a(0,x*.87)} ${a(488,y*.88)}
    C${a(0,x*.61)} ${a(488,y*.59)} ${a(0,x*.14-60)} ${a(488,y*.83)} ${a(0,-151)} ${a(488,282)}
    Q${a(-132,-181)} ${a(505,472)} ${a(-207,-263)} ${a(533,503)} C-197 355 -205 116 -184 -68Z`,ink);
  c.restore();
}

function head(p,h,angle,v,pose) {
  const {c,path,round,star}=p;
  const {side,profile,away,down,farEye}=v;
  c.save();
  c.translate(h.x,h.y);
  c.rotate(angle);
  c.scale(h.scale,h.scale);
  const dome=path('M-209 44 C-241 -90 -138 -225 -21 -226 C129 -237 229 -112 208 43 Q199 157 9 193 Q-177 193 -209 44Z',ink);
  c.clip(dome);
  if(away<1) {
    const s=side<0?-1:1;
    const shift=side*(65+73*profile+96*away);
    c.translate(shift,down*43);
    c.scale((1-.32*profile)*(1-.64*away),1);
    path('M-167 -56 Q-116 -16 -124 113 Q-167 72 -167 -56',light);
    // The bottom of the fringe, cheek and chin share one outline.
    const face=path('M-151 -19 Q-96 17 -11 -42 Q-9 -14 -27 5 Q26 -3 57 -48 Q87 -1 151 -4 C166 89 89 156 16 178 Q0 183 -15 178 C-92 152 -157 113 -151 -19Z',paper);
    c.clip(face);
    for(const i of [-1,1]) {
      const weight=i===s ? farEye : 1;
      if(!weight) continue;
      c.save();
      c.translate(i*70+side*47*profile+i*93*(1-weight),56);
      c.scale(i*(.64+.36*weight),.85+.15*weight);
      c.rotate(.095-pose.focus*.26);
      if(!pose.blink) {
        round(-1,1,20,27,ink);
        path('M-21 2 Q0 17 19 1 Q18 27 0 28 Q-18 27 -21 2Z',blue);
        star(-6,-4,9,paper,.86);
      }
      path(pose.blink?'M-34 2 Q9 23 42 -8 Q6 7 -34 2':
        'M-35 -6 Q-22 -26 7 -25 Q27 -25 42 -33 Q34 -14 10 -15 Q-16 -16 -35 -6',ink);
      c.restore();
    }
    c.translate(side*(28+profile*49),116);
    path(`M-15 0 Q0 ${4-6*pose.focus} 16 -2 Q1 ${10-7*pose.focus} -15 0`,ink);
  }
  c.restore();
}

function dress(p,n,h,hem,front,side) {
  const {c,path,wash,star}=p;
  const {left:l,right:r,mid,drift}=hem;
  const waist=-87, offset=drift*.21;
  const d=`M${h.x-46} ${h.y+84} L${n.x-46} ${n.y+2}
    C${n.x-154} ${n.y+38} ${n.x-202} ${n.y+22} ${n.x-190} ${n.y+119} Q${n.x-164} ${n.y+198} -126 ${waist}
    C${l.hip} ${l.knee} ${l.x} ${l.y}
    C${l.x*.56} ${l.y-19} ${offset-95} ${mid-53} ${offset+12} ${mid}
    Q${r.x*.72} ${mid+28} ${r.x} ${r.y}
    C${r.knee} ${r.hip} 126 ${waist}
    Q${n.x+164} ${n.y+198} ${n.x+190} ${n.y+119}
    C${n.x+202} ${n.y+22} ${n.x+154} ${n.y+38} ${n.x+46} ${n.y+2} L${h.x+46} ${h.y+84}Z`;
  // One outline contains all three colour fields, even as the waist turns.
  c.save();
  c.clip(path(d,wash(0,waist,drift*.43,Math.max(l.y,r.y),ink,'#183995','#2851cc','#6c37c8')));
  path('M-500 -651 H500 V-97 Q18 -58 -500 -109Z',paper);
  path('M-252 -124 Q0 -88 252 -123 V-54 Q0 -21 -252 -57Z',ink);
  path(`M-72 -37 Q${offset+85} ${mid*.81} ${r.x} ${r.y+36} L${offset+24} ${mid+24}Z`,'#58d6ff46');
  c.translate(-75,-55);
  const x=drift*.12;
  p.line(`M0 0 Q${x*.25} 57 ${x} 130`,light,6);
  star(x,131,45,light,.63);
  if(front>0) {
    c.translate(n.x*.8+74+side*71,n.y+150);
    c.scale(ease(0,.58,front),1);
    path('M0 0 Q-64 -38 -57 18 Q-49 28 -7 6 L-24 77 L-11 71 L0 13 L17 86 L24 74 L7 6 Q63 40 55 -18 Q48 -23 0 0Z',ink);
  }
  c.restore();
  p.line(d,wash(0,n.y+58,0,n.y+135,'#131d3a00',ink),10);
}

export function figure(p,frame,r,cam,t,prop,wind) {
  const {c}=p;
  const {camera,project,tilt}=cam;
  const base=project(r.base),u=base.scale/1000;
  const j=joint=>{
    const q=project(joint),x=(q.x-base.x)/u,y=(q.y-base.y)/u;
    return {x:x*Math.cos(tilt)+y*Math.sin(tilt), y:y*Math.cos(tilt)-x*Math.sin(tilt),scale:q.scale/base.scale,depth:q.depth};
  };
  const h=j(r.crown),n=j(r.neck),top=j(r.crown.clone().addScaledVector(r.up,.2));
  const view=headView(r,camera), towards=camera.position.clone().sub(r.base).normalize();
  const across=xyz(1,0,0).applyQuaternion(camera.quaternion);
  const facing=r.lead.thigh.clone().sub(r.rear.thigh).cross(xyz(0,1,0)).normalize();
  const chest=r.left.shoulder.clone().sub(r.right.shoulder)
    .cross(r.neck.clone().sub(r.base)).normalize();
  const flow=across.x*(1-wind)*.86-across.z*wind;
  const hem=cutSkirt({x:0,y:0,scale:1000},[r.lead,r.rear].map(l=>({knee:j(l.knee)})),
    flow,wind,t,r.base.y,facing.dot(towards),facing.dot(across));
  const arms=[r.left,r.right].sort((a,b)=>j(b.shoulder).depth-j(a.shoulder).depth);
  const arm=(a,pass)=>{
    const f=j(a.end);
    if(pass!=='edge'&&a===r.right) {
      // The stage transform already accounts for roll and perspective.
      placeProp(c,prop,{...f,scale:f.scale*1000},j(r.tip));
    }
    sleeve(p,j(a.shoulder),j(a.elbow),f,pass);
  };
  c.save();
  c.translate(base.x,base.y);
  c.rotate(tilt);
  c.scale(u,u);
  const draft=across.x*786*(1-wind)-across.z*(170+905*wind)+24*Math.sin(t*3);
  hair(p,h,draft,wind);
  const behind=j(arms[0].end).depth>n.depth+.192;
  if(behind) arm(arms[0]);
  const near=behind ? [arms[1]] : arms;
  step(p,r.rear,cam,j);
  step(p,r.lead,cam,j);
  near.forEach(a=>arm(a,'edge'));
  dress(p,n,h,hem,chest.dot(towards),chest.dot(across));
  near.forEach(a=>arm(a,'join'));
  if(view.front<.32) {
    // Reveal the near edge of the hair progressively over the shoulders.
    c.save();
    c.translate(h.x,h.y);
    const s=view.side<0?-1:1;
    const x=-s*1100*(view.front+.18);
    c.clip(new Path2D(`M${-s*1800} -260 H${x} Q${x+s*43} 287 ${x+draft} 1120 H${-s*1800}Z`));
    c.translate(-h.x,-h.y);
    hair(p,h,draft,wind);
    c.restore();
  }
  head(p,h,Math.atan2(top.x-h.x,h.y-top.y),view,frame.pose);
  c.restore();
}

import { clamp, xyz } from './rig.js';
import { placeProp } from './prop.js';

// Layout is in millimetres at the joint depth. Keep the large colour
// shapes legible from afar and taper the inside edges in close-up.
const ink='#101630', blue='#1653f1', white='#fffef9';
const ice='#a1dfff', fold='#c1cdef', seam='#334471';
function at(c,j,angle,draw) {
  c.save();
  c.translate(j.x,j.y);
  c.rotate(angle);
  c.scale(j.scale/1000,j.scale/1000);
  draw();
  c.restore();
}

// Interpolate the front and profile control points in head space.
// The rear lock closes over the face as the view passes the ear.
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
    away:ease(.015,-.45,front), farEye:ease(.37,.745,front)};
}

function head(p, h, angle, {side,front,down,profile,away,farEye}, pose, t) {
  const {c,path,line,wash,star}=p;
  const dir=side<0 ? -1 : 1;
  const focus=pose.focus;
  at(c,h,angle,()=>{
    c.scale(dir,1);
    const x=(a,b)=>a+(b-a)*profile;
    // The far contour ends at the brow in profile. On the way to
    // the back view the outer silhouette rounds out again.
    const brow=207-24*profile*(1-away);
    const jaw=x(172,133)+away*23;
    const dome=`M-204 175 C-185 47 -257 -65 -132 -184 C-66 -245 66 -245 132 -184 Q${brow} -114 ${brow} 11 Q${brow-3} 119 ${jaw} 158 Q${113-47*away} ${183+66*away} -163 155Z`;
    path(dome,wash(-70,-208,0,137,'#24315b',ink,'#0d152f'),ink,4.5);
    c.save();
    c.clip(new Path2D(dome));
    c.scale(dir,1);
    path('M-212 35 C-211 -173 -103 -240 20 -241 Q-88 -206 -124 -107 L-126 -135 Q-180 -95 -212 35', '#304269');
    path('M-177 -107 Q-132 -177 -87 -187 L-126 -151 L-99 -165 Q-131 -128 -177 -107Z','#869ed1');
    c.restore();
    if(away>0) {
      // The turned-away temple sweeps back into the flying hair.
      c.save();
      c.globalAlpha=away*ease(0,.65,Math.abs(side));
      const lift=pose.wind*108;
      path(`M${brow-1} -3 C${brow+5} 162 121 ${267-lift} -42 ${291-lift} Q69 ${238-lift} 37 119 Q-15 212 -129 200 L-156 85 Q59 4 ${brow-1} -3Z`,ink);
      path('M106 -137 Q225 21 114 161 Q160 52 144 9 L139 35 Q151 -62 106 -137Z','#1c2a4e');
      path('M142 59 Q135 152 68 188 Q115 139 142 59Z','#244797');
      c.restore();
    }
    if(away>=1) return;

    const yaw=Math.abs(side);
    const chin=x(0,137)+31*yaw*(1-profile);
    const lift=down*43;
    c.save();
    c.translate(0,lift);
    if(away>0) {
      // Move the occluding hairline across the cheek. A shrinking
      // mask also covers the chin below the bottom edge of the dome.
      const edge=245*away;
      c.clip(new Path2D(`M${edge-30} -110 Q${edge-4} 68 ${edge+28} 145 L${edge+53} 244 H303 V-110Z`));
    }
    const skin=`M${x(-141,21)+41*yaw*(1-profile)} -20 Q${x(-135,44)+52*yaw*(1-profile)} 103 ${x(-101,63)+49*yaw*(1-profile)} 148 Q${x(-71,82)+38*yaw*(1-profile)} 179 ${chin-10} 199 Q${chin} 202 ${chin+10} 198 Q${x(116,172)+22*yaw*(1-profile)} 159 ${x(142,182)+31*yaw*(1-profile)} 116 L${x(145,197)+31*yaw*(1-profile)} 109 Q${x(151,185)+24*yaw*(1-profile)} 87 ${x(146,182)+29*yaw*(1-profile)} -27 L${chin} -67Z`;
    const face=path(skin,'#fff6eb',ink,4);
    c.clip(face);
    c.save();
    c.translate(52*yaw+74*profile,0);
    c.scale(dir,1);
    path('M-184 112 Q-149 64 -65 39 L-85 67 Q-19 53 9 8 Q34 51 87 61 L75 37 Q150 42 186 113 L185 -86 H-184Z', '#eadce3');
    c.restore();
    c.save();
    c.translate(x(64*yaw,164),145+focus);
    c.scale(dir*(1-.35*profile),1);
    path(`M-15 2 Q-3 ${-3+focus*4} 15 0 Q-3 ${5+focus*3} -15 2Z`,'#ab7f8e');
    c.restore();
    for (const s of [-1,1]) {
      const visible=s===1 ? farEye : 1;
      if(!visible) continue;
      c.save();
      const center=x(s*77+49*yaw,s<0?119:171);
      c.translate(center+(1-visible)*14,82-(1-visible)*4);
      c.rotate(s*(.085-.215*focus));
      c.scale(s*x(1,.77)*visible,pose.blink ? .11 : (1-focus*.21)*Math.sqrt(visible));
      if (!pose.blink) {
        path('M-22 -14 Q-27 30 -2 34 Q25 33 22 -19Z', wash(0,-16,0,34, '#0e205b',blue,'#71d3ff'));
        star(-5,0,11,white,.63);
      }
      path('M-40 -3 Q-29 -24 11 -22 Q33 -22 55 -33 L43 -20 L53 -22 Q38 -9 20 -10 Q-16 -16 -40 -3',ink);
      c.restore();
    }
    c.restore();

    c.save();
    c.clip(new Path2D(dome));
    c.globalAlpha=1-ease(.79,1,away);
    c.translate(53*yaw+65*profile,lift*.84);
    c.scale(dir*(1-.32*profile),1);
    // Asymmetry of the fringe belongs to the character, not the camera.
    path('M-155 61 Q-153 -69 -84 -113 Q4 -153 87 -111 Q165 -68 158 59 Q129 56 72 6 Q76 30 97 47 Q43 36 8 -24 Q5 20 -66 53 L-46 14 Q-78 47 -123 49 L-100 15 Q-131 38 -155 61Z',ink);
    path('M-19 -144 Q-12 -47 -69 13 Q-44 5 -29 -22 L-34 1 Q10 -35 -19 -144Z M33 -102 Q59 -38 106 -10 Q65 -13 33 -102Z','#1f2e54');
    c.restore();

    const far=ease(.26,.84,front);
    if (far>0) {
      c.save();
      c.translate(x(125+29*yaw,187),0);
      c.scale(far,.54+.46*far);
      path('M11 -116 C-54 78 52 157 -13 263 Q59 204 43 72 L70 136 Q69 -61 11 -116Z', ink);
      c.restore();
    }
    c.save();
    c.translate(x(41*yaw,166)+84*away,0);
    c.scale(1,1-.51*away);
    path('M-197 -19 C-191 98 -112 153 -161 262 Q-108 208 -122 128 Q-112 145 -100 156 Q-140 59 -114 -45Z',ink);
    c.restore();

    for (const s of [-1,1]) {
      const visible=s<0 ? 1-away : far;
      if(!visible) continue;
      c.save();
      c.globalAlpha=visible;
      c.translate(s<0 ? -164+55*yaw+111*profile : 164+28*yaw, 99);
      c.scale(-s,1);
      path('M-37 -152 Q-25 -105 33 -81 L2 -88 L29 -53 Q-19 -79 -37 -152',blue);
      path('M-32 -137 L-8 -100 L-20 -109Z', ice);
      c.rotate(s*dir*angle*.79 + Math.sin(t*4.5)*.098 + s*dir*pose.wind*.42);
      line('M0 0 V76',ice,3);
      star(0,76,33,ice,.47);
      star(0,76,16,white,.53);
      c.restore();
    }
  });
}

// Bend one continuous hair silhouette and its blue lining together.
// Deflect the cubic controls with the locks, keeping their roots still.
function hair(p, h, flow, wind, t, front, side, foreground=false) {
  const {c,path,wash} = p;
  at(c,h,0,()=>{
    const force=flow*clamp((wind-.16)/.7,-.1,1);
    const arc=Math.abs(force);
    const offset=flow*98 + (211*front-155*side)*(1-arc) + 931*force;
    const ripple=Math.sin(t*3.7)*42;
    const point=(x,y)=>{
      const k=clamp(y/843);
      const w=k*k*(3-2*k);
      return [
        x*(1-.28*arc*k-.31*Math.abs(side)) + offset*(.59*k+.41*w)+ripple*w,
        y*(1-.48*arc)+k*(21*Math.sin(3*t+x/332)-x*force*.35)
      ];
    };
    if(foreground) {
      // Reveal the hair along its own curve. Clipping in screen space
      // would cut the sleeve vertically when the locks fly sideways.
      const dir=side<0?-1:1;
      const x=dir*1000*(-.14-.87*front-1.88*front**3);
      const mask=new Path2D();
      mask.moveTo(...point(-2200*dir,-60));
      mask.lineTo(...point(x,-60));
      mask.bezierCurveTo(...point(x+124*dir,215), ...point(x-147*dir,365), ...point(x+75*dir,687));
      mask.quadraticCurveTo(...point(x+4*dir,624), ...point(x-37*dir,558));
      mask.quadraticCurveTo(...point(x+15*dir,810), ...point(x-266*dir,1120));
      mask.lineTo(...point(-2200*dir,1140));
      c.clip(mask);
    }
    function lock(color, first, ...curves) {
      const shape=new Path2D();
      shape.moveTo(...point(...first));
      for(const [x,y,a,b,u,v] of curves) {
        shape.bezierCurveTo(...point(x,y),...point(a,b),...point(u,v));
      }
      path(shape,color);
    }
    const lining=wash(0,0,offset*.85,770-250*arc,'#0d1e50','#143ab2',blue,'#528dff');
    lock(ink,[-200,-2],
      [-225,326,-499,414,-333,779],
      [-377,623,-270,549,-259,523],
      [-245,676,-266,760,-194,844],
      [-204,731,-89,677,97,665],
      [306,593,390,714,359,778],
      [369,850,415,779,385,658],
      [431,715,466,756,456,793],
      [629,599,323,536,251,295],
      [208,169,230,102,192,-8]);
    lock(lining,[-174,65],
      [-200,372,-462,518,-343,793],
      [-418,587,-230,580,-242,892],
      [-165,822,-164,628,125,694],
      [406,757,334,882,171,933],
      [372,907,426,777,365,609],
      [422,669,491,691,469,806],
      [544,689,382,569,274,458],
      [184,355,187,200,146,89]);
    lock(ink,[89,52],
      [371,437,136,759,416,866],
      [274,758,488,576,277,355],
      [420,510,645,568,523,711],
      [696,582,481,535,337,328],
      [253,209,232,63,194,8]);
    lock(ink,[-179,15],
      [-242,351,-86,528,-237,757],
      [-132,685,-96,629,-66,558],
      [-38,694,-102,782,-181,887],
      [3,783,94,730,125,618],
      [122,751,133,800,207,856],
      [117,677,250,334,118,113]);
    lock(blue,[207,143],
      [241,454,659,631,450,889],
      [699,632,249,458,207,143]);
    lock(ink,[-165,95],
      [-215,412,-522,443,-408,684],
      [-496,444,-181,397,-165,95]);
  });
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

function leg(p, {thigh,knee,heel,shoe}, far, tilt) {
  const {c, path, line, wash} = p;
  along(c,thigh,knee,n=>{
    path(`M-79 -12 L79 -15 L56 ${n+4} Q0 ${n+83} -56 ${n+4}Z`,
      far?'#c3bfd8':'#f4e9e7',ink,5);
  });
  along(c,knee,heel,n=>{
    const calf=wash(0,-3,0,n,far?'#232741':'#31395d',ink);
    path(`M-57 -8 C-93 104 -42 ${n*.52} -43 ${n*.85} L-48 ${n+32} L44 ${n+26} Q28 ${n*.76} 60 -9 Q5 -25 -57 -8Z`,calf,ink,6);
    line('M-56 6 Q3 0 55 10','#7583ac',4);
    c.translate(0,n);
    path('M-72 -149 Q0 -115 68 -151 Q49 -69 62 -26 L51 -7 L-58 21 Q-50 -65 -72 -149Z',ink);
    path('M-62 -141 L-10 -116 L-49 -42Z','#374678');
    line('M-34 -102 L27 -68 M-18 -67 L25 -100','#7f96c6',5);
  });
  at(c,heel,tilt,()=>{
    const {dir,profile,length:x,heel:a,toe:b}=shoe;
    const arch=a-23*profile;
    c.scale(dir,1);
    path(`M-51 -59 L47 -56 Q${x*.48+16} ${b-80} ${x-9} ${b-68}
      Q${x+18} ${b-59} ${x+8} ${b-16} Q${x+3} ${b-3} ${x-14} ${b-3}
      Q${x*.43} ${b-3} ${x*.18} ${(b+arch)/2-3}
      L-8 ${arch-3} L-17 ${a-3} H-56 Q-72 ${a-6} -63 ${a-46}Z`,ink,ink,6);
    path(`M-51 -19 L-34 ${a-58} L-52 ${a-28}Z M13 -9 Q${x*.5} ${b-68} ${x-6} ${b-54} L${x*.35} ${b-54}Z`,'#344571');
    line(`M-59 ${a-29} Q-14 ${arch-19} 13 ${(arch+b)/2-26} Q${x*.5} ${b-15} ${x+5} ${b-26}`, '#50649c',5);
  });
}

// The two returned shapes meet at the waist. The long reverse passes
// behind the legs, the front opens around the projected knees.
export function cutSkirt(base,legs,flow,wind,t,clearance,front,side) {
  const u=base.scale/1000;
  const knees=legs.map(({knee})=>[(knee.x-base.x)/u,(knee.y-base.y)/u]);
  const rise=clamp((340-Math.min(...knees.map(k=>k[1])))/354);
  const drift=flow*(110+854*wind);
  // Turn the high front hem out of sight as the long train comes
  // forward. The near corner of the hem turns before the centre.
  const high=295-165*rise;
  const length=Math.min(1000*clearance-72,932)-wind*335;
  const back=ease(.08,-.8,front);
  const mid=high+(length-121-high)*back;
  const split=drift*(.16+.44*back);
  function edge(s) {
    const knee=Math.max(0,...knees.map(k=>s*k[0]));
    const air=Math.max(0,s*drift);
    const reach=Math.max(knee+63,258+air*.32);
    // A raised knee passing across the centre lifts both edges briefly.
    const lift=Math.max(...knees.map(([x,y])=>
      clamp((280-y)/259)*ease(-97,97,x*s)));
    const turn=ease(.15,-.76,front+s*side*.59);
    const x=s*(reach+60)+turn*(drift*.38-s*26);
    const short=high+96+air*.08-141*lift+24*Math.sin(3*t+s);
    const y=short+(length-62-short)*turn;
    const control=`${s*(144+.67*knee+air*.16)} ${104-lift*204}`;
    const tx=s*319+drift*.81;
    const ty=length+35*Math.sin(t*3+2*s);
    return {s,x,y,control,tx,ty};
  }
  return {left:edge(-1),right:edge(1),mid,split,drift};
}

function train(p,base,{left:a,right:b,drift}) {
  const {c,path,wash,line,star}=p;
  at(c,base,0,()=>{
    const y=(a.ty+b.ty)*.5;
    const under=`M-118 -50 Q-212 204 ${a.tx-99} ${a.ty-202} L${a.tx+25} ${a.ty+22} Q${drift*.79} ${y-288} ${b.tx-12} ${b.ty+27} L${b.tx+139} ${b.ty-217} Q208 156 114 -52Z`;
    path(under,wash(0,97,drift*.43,y,'#07143f','#213d91','#7696ea9e'));
    for(const {s,tx,ty} of [a,b]) {
      const back=`M${112*s} -37 Q${212*s} 241 ${tx+s*156} ${ty-217} L${tx+s*74} ${ty-163} L${tx+s*89} ${ty+24} Q${tx+s*5} ${ty-67} ${tx-s*133} ${ty-78} Q${tx-s*212} ${ty*.69} 0 83Z`;
      path(back,wash(0,85,tx,ty,ink,'#263868','#526fb5e0'),seam,4);
      path(`M${91*s} 76 Q${tx} ${ty*.75} ${tx+s*156} ${ty-217} L${tx+s*74} ${ty-163} L${tx+s*89} ${ty+24} Q${tx-s*58} ${ty-213} ${91*s} 76Z`,wash(0,115,tx,ty,'#0f1f69',blue,'#7cbcff'));
      line(`M${tx+s*130} ${ty-222} L${tx+s*53} ${ty-174} L${tx+s*66} ${ty-41}`,ice,3);
      star(tx+s*56,ty-146,34,white,.46);
    }
  });
}

function skirt(p,base,{left:a,right:b,split,mid}) {
  const {c,path,line,star,wash}=p;
  at(c,base,0,()=>{
    const rim=`M${a.x} ${a.y} C${a.x*.55} ${a.y-21} ${split-78} ${mid-51} ${split+35} ${mid} Q${b.x*.63} ${b.y-26} ${b.x} ${b.y}`;
    const edge=`${rim} Q${b.control} 112 -96 L-113 -96 Q${a.control} ${a.x} ${a.y}Z`;
    const shape=path(edge,wash(0,-62,split,mid+93,ink,'#1b284d','#2a4182'),ink,5);
    c.clip(shape);
    for(const {s,x,y} of [a,b]) {
      path(`M${s*81} -3 Q${x*.55} ${y*.67} ${x} ${y+30} L${x*.49} ${y} Q${x*.55} ${y*.81} ${s*81} -3Z`,'#0b1437b7');
      path(`M${s*40} 24 Q${x*.35} ${y*.73} ${x*.54} ${y+11} L${x*.31} ${y+17}Z`,'#4a69a63f');
    }
    c.translate(0,-23);
    line(rim,'#6f9cf0',4);
    const x=(b.x+split)*.56;
    const y=mid*.65+b.y*.35;
    star(x,y-31,55,ice,.57);
    star(x+43,y-75,23,white,.61);
    star(x-46,y-44,15,white,.72);
    star((a.x+split)*.6,mid*.54+a.y*.46-33,27,ice,.55);
  });
}

// Draw the outside edges first, then join the lit area across the
// shoulders. The sleeve can fold back toward the chest without a socket.
function blouse(p, b, n, side, front, wind, flow, t, outline) {
  const {c, path, line, wash, star} = p;
  at(c,b,Math.atan2(n.x-b.x,b.y-n.y),()=>{
    c.scale(.72 + .28*Math.abs(front),Math.max(.65,Math.hypot(n.x-b.x,n.y-b.y)/(.436*b.scale)));
    const edge='M-114 -63 C-138 -158 -177 -244 -170 -345 Q-159 -376 -48 -405 L-49 -456 L49 -456 L49 -401 Q155 -380 170 -344 C178 -244 136 -156 112 -65Z';
    if (outline) {
      line(edge,ink,11);
      return;
    }
    path(edge,white);
    path('M-159 -310 Q-136 -194 -59 -166 L-73 -208 Q-31 -157 14 -141 Q82 -146 148 -256 L114 -111 L-113 -99Z',fold);
    path('M-111 -122 Q8 -100 114 -126 L124 -14 Q10 7 -130 -11Z',ink);
    path('M-53 -412 L-59 -533 L62 -533 L52 -411Z','#efdee2');
    path('M-94 -385 L-74 -433 L-42 -419 L-25 -439 Q-6 -409 26 -431 L40 -414 L77 -430 L90 -377 Q17 -349 -94 -385Z',white,seam,4);
    path('M-87 -384 L-75 -424 L-56 -382 L-38 -409 L-8 -372 Q-52 -374 -87 -384',fold);
    if(front>0) {
      c.save();
      c.translate(side*64,-366);
      c.scale(clamp(front*1.48,0,.86),1);
      // A single calligraphic loop with two trailing ends.
      path('M-4 0 Q-21 29 -59 106 L-30 94 Q-17 58 5 5 Q13 74 36 145 L49 130 L63 139 Q20 63 13 0Z',ink);
      line('M0 2 C-81 -34 -104 63 -62 43 Q-40 39 0 2 C68 -37 95 57 62 42 Q36 33 0 2Z',ink,11);
      path('M-16 -8 L16 -9 L11 16 L-10 16Z',ink);
      c.restore();
    }
    const k=flow*(39+88*wind)+Math.sin(4*t)*13;
    line(`M99 -85 Q16 -38 -86 -83 L${k-78} 32`, '#93b4e0',3.5);
    path('M-86 -110 L-69 -85 L-86 -56 L-103 -85Z',blue,ice,4);
    star(99,-85,21,ice,.68);
    c.translate(k-78,35);
    c.rotate(-flow*.72*wind+.127*Math.sin(t*4));
    star(0,0,31,ice,.63);
    path('M0 16 L27 154 L2 143 L-27 161Z',wash(0,15,0,161, '#548fff',blue));
    path('M0 16 L-5 123 L-27 161Z', '#66caff');
  });
}

function along(c,a,b,draw) {
  at(c,a,Math.atan2(a.x-b.x,b.y-a.y),()=>{
    draw(Math.hypot(a.x-b.x,a.y-b.y)*1000/a.scale);
  });
}

function sleeve(p, {shoulder,elbow,end}, outline) {
  const {c, path, line} = p;
  const paint = d=>outline ? line(d,ink,10) : path(d,white);
  along(c,shoulder,elbow,h=>{
    const mid=h*.56;
    const inner=`Q54 ${mid} 76 ${h} C60 ${h+81} -82 ${h+81} -78 ${h-5} Q-53 ${mid} -65 4`;
    if(outline==='inner') {
      // Taper just below the cap instead of drawing a ring at the joint.
      path(`M66 3 Q63 ${mid} 81 ${h} L71 ${h} Q53 ${mid} 66 3Z M-65 3 Q-48 ${mid} -73 ${h} L-83 ${h} Q-57 ${mid} -65 3Z`,ink);
      return;
    }
    paint(`M-65 4 C-63 -65 61 -69 66 5 ${inner}Z`);
    if(!outline) path(`M-61 39 Q-51 ${mid} -71 ${h} L-25 ${h+8} Q-59 ${mid} -61 39Z`,fold);
  });
  along(c,elbow,end,h=>{
    // Keep the bell offset toward the elbow in a foreshortened view.
    const n=Math.max(116,h)-52;
    c.translate(0,h-n-52);
    paint(`M-72 3 C-61 -81 60 -75 76 -4 C79 ${n*.35} 157 ${n-43} 60 ${n} Q-4 ${n+24} -61 ${n} C-143 ${n-43} -83 ${n*.34} -72 3Z`);
    if(outline) return;
    path(`M-81 ${n*.22} Q-87 ${n*.63} -49 ${n-37} L-47 ${n*.52} Q-28 ${n-18} 39 ${n-9} Q83 ${n-11} 91 ${n-50} Q78 ${n+33} -56 ${n} Q-118 ${n-38} -81 ${n*.22}Z`,fold);
    c.translate(0,n);
    path('M-57 -3 Q-3 9 56 -4 L78 40 L38 32 L21 48 L0 36 L-59 50 L-52 32 L-79 31Z',white,seam,4);
    path('M-51 2 L-25 4 L-42 34 L-39 19 L-63 26Z',fold);
    line('M-55 -5 Q-2 9 52 -5', ink, 11);
  });
}

function hand(p, a, prop, tip) {
  const {c,path}=p;
  if(prop) placeProp(c,prop,a.end,tip);
  at(c,a.end,Math.atan2(a.elbow.x-a.end.x,a.end.y-a.elbow.y),()=>{
    const d=prop ? 'M-18 -25 L18 -25 Q46 -16 40 5 L27 30 Q19 39 -8 32 L-34 13 L-36 -4Z'
      : 'M-24 -23 L23 -23 Q18 8 26 23 L25 72 Q15 78 7 61 Q-16 57 -24 20 Q-42 28 -35 9Z';
    path(d,'#fff0e7',ink,5);
    path(prop ? 'M-33 -7 L-14 -22 L16 -20 L-9 -12 L-28 5Z M-12 7 L15 -6 L-5 10 L-1 25Z'
      : 'M-23 -19 L21 -17 L-9 -9 L-11 42Z','#d6bdce');
  });
}

export function figure(p,frame,r,cam,t,prop,wind) {
  const {project,camera}=cam;
  const map=part=>Object.fromEntries(Object.entries(part).map(([key,j])=>[key,project(j)]));
  const h=project(r.crown),up=project(r.crown.clone().addScaledVector(r.up,.2));
  const angle=Math.atan2(up.x-h.x,h.y-up.y);
  const across=xyz(1,0,0).applyQuaternion(camera.quaternion);
  const view=camera.position.clone().sub(r.crown).normalize();
  const orientation=headView(r,camera);
  const {front:facing,side}=orientation;
  const chest=r.left.shoulder.clone().sub(r.right.shoulder).normalize()
    .cross(r.neck.clone().sub(r.base).normalize());
  const flow=-across.z;
  const {pose}=frame;
  const base=project(r.base),neck=project(r.neck);
  const chestFront=chest.dot(view);
  const right=map(r.right),left=map(r.left);
  const arms=[right,left].sort((a,b)=>b.shoulder.depth-a.shoulder.depth);
  const drawHand=a=>hand(p,a,a===right?prop:null,project(r.tip));
  hair(p,h,flow,wind,t,facing,side);
  const hidden=arms[0].end.depth>neck.depth+.04;
  if(hidden) {
    sleeve(p,arms[0],true);
    sleeve(p,arms[0],false);
    drawHand(arms[0]);
  }
  const legs=[r.lead,r.rear].map(part=>({...map(part),shoe:sole(part,cam)}))
    .sort((a,b)=>b.knee.depth-a.knee.depth);
  const pelvis=r.lead.thigh.clone().sub(r.rear.thigh).cross(xyz(0,1,0)).normalize();
  const hem=cutSkirt(base,legs,flow,wind,t,r.base.y,pelvis.dot(view),pelvis.dot(across));
  train(p,base,hem);
  legs.forEach((part,i)=>leg(p,part,i===0,cam.tilt));
  skirt(p,base,hem);

  const visible=arms.slice(hidden ? 1 : 0);
  const inFront=a=>facing>.12 && a.end.depth<h.depth-.06
    && a.end.y<h.y+.23*h.scale && Math.abs(a.end.x-h.x)<.32*h.scale;
  const body=outline=>blouse(p,base,neck,chest.dot(across),chestFront,wind,flow,t,outline);
  body(true);
  for(const a of visible) sleeve(p,a,true);
  body(false);

  const drawArm=a=>{
    // A half-turned shoulder shares its upper edge with the blouse.
    // Only the part crossing the torso needs a second outline.
    const edge=inFront(a) ? .9 : ease(.5,-.22,chestFront);
    if(edge) {
      p.c.save();
      p.c.globalAlpha=edge;
      sleeve(p,a,'inner');
      p.c.restore();
    }
    sleeve(p,a,false);
    drawHand(a);
  };
  for (const a of visible) if (!inFront(a)) drawArm(a);
  if(facing<.54) hair(p,h,flow,wind,t,facing,side,true);
  head(p,h,angle,orientation,pose,t);
  for (const a of visible) if (inFront(a)) drawArm(a);
}

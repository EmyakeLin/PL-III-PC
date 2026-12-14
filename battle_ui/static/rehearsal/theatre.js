import { rig, framing, xyz, target, clamp } from './rig.js';
import { pen } from './pen.js';
import { figure } from './figure.js';
import { loadProp } from './prop.js';
import { sample } from './score.js';

const tau=Math.PI*2;
const seed=i=>Math.sin(i*161.17+87.22)*18472.39%1*.5+.5;
function sky(p,w,h,cam,t) {
  const {c,wash,star,path,round,line}=p;
  c.fillStyle=wash(0,0,0,h,'#b5c9ef','#e3ebff','#fafaff');
  c.fillRect(0,0,w,h);
  c.save();
  c.translate(w*.5,h*.5);
  c.rotate(cam.tilt);
  const scale=Math.max(h/924,w/1960);
  c.scale(scale,scale);
  const ground=253-423*cam.pitch,shift=Math.cos(cam.yaw)*165;
  c.save();
  c.translate(shift-115,-146-213*cam.pitch);
  round(0,0,363,363,'#fcfdff94');
  c.rotate(t*.04);
  for(const r of [363,438]) {
    c.beginPath();c.arc(0,0,r,0,tau);
    c.strokeStyle=r===363?'#ffffff':'#7b95cc78';
    c.lineWidth=r===363?3:1.4;
    c.stroke();
  }
  for(let i=0;i<8;i++) {
    c.rotate(tau/8);
    star(0,438,i%2?63:17,'#ffffff',.49);
    if(i%2) star(0,438,21,'#9abaff',.5);
  }
  c.restore();
  c.fillStyle=wash(0,ground,0,ground+410,'#fbfcffad','#afc7ed');
  c.fillRect(-1800,ground,3600,1300);
  line(`M-1800 ${ground} h3600`,'#ffffff',2);
  for(let i=0;i<39;i++) {
    const x=(seed(i+38)-.5)*2750+33*Math.cos(t*.37+i);
    const r=seed(i*17)*224;
    const y=ground+seed(i*7)**2*541;
    path(`M${x-r} ${y} l${2*r} -2 l${-1.2*r} 5Z`,'#ffffff9c');
    const fy=ground-seed(i+88)*969+Math.sin(t*.93+i)*29;
    if(i%5) star(x,fy,4+seed(i)*11,'#ffffff',.54);
    else {
      c.save();c.translate(x+shift*1.7,fy);c.rotate(.18-.00042*x);
      path('M0 -77 L13 7 L0 42 L-6 10Z','#ffffffbf');
      path('M0 -77 L-6 10 L0 21Z','#678cea8a');
      c.restore();
    }
  }
  c.restore();
}

function orbit(p,frame,r,cam,w,h,t) {
  const final=frame.effects.find(e=>e.kind==='final');
  const intensity=Math.max(clamp((r.base.y-.94)*3.5),final ? 1-final.age/470 : 0);
  if(!intensity || !['fall','rise'].includes(cam.key)) return;
  const a=cam.project(r.waist);
  const {c,star,glow}=p;
  c.save();
  c.globalAlpha=intensity;
  c.fillStyle=glow(a.x,a.y,w*.72,'#a2c9ff15','#4069ea85','#1c2986af');
  c.fillRect(0,0,w,h);
  c.translate(a.x,a.y);
  c.rotate(cam.tilt+t*.54);
  c.scale(a.scale,a.scale);
  const radius=.78+.29*intensity;
  c.beginPath();c.arc(0,0,radius,0,tau);c.strokeStyle='#fff';c.lineWidth=.007;c.stroke();
  for(let i=0;i<12;i++) {
    c.rotate(tau/12);
    star(0,radius,i%3 ? .055 : .217,'#fff',.41);
  }
  c.restore();
}

function prism(p,point,t,kick) {
  const {c,path,star}=p;
  c.save();c.translate(point.x,point.y);c.scale(point.scale,point.scale);
  c.rotate(t*.56+kick*.31);
  for(let i=0;i<4;i++) {
    c.rotate(tau/4);
    c.save();c.translate(0,-.277-kick*.17+.022*Math.cos(t*2));
    path('M0 -.16 L.044 0 L0 .09 L-.044 0Z','#e74b6b');
    c.restore();
  }
  c.rotate(-t*.93);
  path('M0 -.20 L.183 0 L0 .20 L-.183 0Z','#5b2049');
  star(0,0,.175,'#fffaf7',.7);
  c.restore();
}

function feedback(p,center,{age,kind}) {
  const {c,path,star}=p;
  const u=clamp(age/470),k=1-(1-u)**3;
  const big=kind==='final',lost=kind==='break';
  const color=kind==='counter'||lost ? '#ea3b60' : kind==='parry' ? '#755c98' : '#164fea';
  c.save();c.translate(center.x,center.y);
  c.globalAlpha=(1-u)**1.5;
  const size=center.scale*(big?1.51:1);
  c.scale(size,size);
  if(!lost && kind!=='shift') {
    c.rotate(-.91);
    star(0,0,1.69*(1-k),'#fff',.065);
    star(0,0,.44*(1-u),'#fff',.85);
  }
  c.beginPath();c.arc(0,0,.08+k*.57,0,tau);
  c.strokeStyle='#fff';c.lineWidth=.038*(1-k);c.stroke();
  for(let i=0;i<13;i++) {
    c.rotate(2.4);
    c.save();
    c.translate(0,(lost ? .33 : .05)+k*(seed(i)*.62+.3));
    c.rotate(lost?k*4:0);
    const s=.019+seed(81+i)*.035;
    c.scale(s,s);
    path('M0 -1 L.76 .26 L0 5 L-.54 0Z',i%2?color:'#fff');
    c.restore();
  }
  c.restore();
}

// Re-sample in the current lens so seeking and orbiting do not leave
// screen-space streaks from an earlier shot.
function trail(p,cam,s,frame) {
  const {segment,ms}=frame;
  if(!['出手','追击','随势','命中','追加命中'].includes(segment.label)) return;
  const outer=[],inner=[];
  for(let n=0;n<=12;n++) {
    const pose=rig(sample(s,ms-n*12).pose);
    const q=cam.project(pose.tip);
    const v=cam.project(pose.tip.clone().lerp(pose.right.end,.45*(1-n/12)));
    outer.push([q.x,q.y]);inner.push([v.x,v.y]);
  }
  const d=outer.join(' L');
  p.path('M'+d+' L'+inner.reverse().join(' L')+'Z','#235bf93b');
  p.line('M'+d,'#ffffffc7',2.4);
}

export async function theatre(canvas) {
  const prop=await loadProp();
  const c=canvas.getContext('2d',{alpha:false}),p=pen(c);
  function resize() {
    const scale=Math.min(2,window.devicePixelRatio);
    canvas.width=Math.round(canvas.clientWidth*scale);
    canvas.height=Math.round(canvas.clientHeight*scale);
    c.lineCap=c.lineJoin='round';
  }
  function draw(score,frame,view,idle=0) {
    const {width:w,height:h}=canvas;
    const t=frame.ms*.001+idle;
    const r=rig(frame.pose),cam=framing(frame,r,view,w,h);
    const {project}=cam;
    sky(p,w,h,cam,t);
    orbit(p,frame,r,cam,w,h,t);
    for(const leg of [r.lead,r.rear]) {
      const foot=leg.heel.clone().lerp(leg.toe,clamp(.5+(leg.heel.y-.086)*4));
      const f=project(xyz(foot.x,0,foot.z));
      const altitude=clamp(leg.toe.y-.043);
      const radius=(.23+altitude*.24)*f.scale;
      c.save();c.translate(f.x,f.y);c.rotate(cam.tilt);
      c.globalAlpha=1-.91*altitude;
      c.scale(1,clamp(.17+cam.pitch*.24,.11,.5));
      p.round(0,0,radius,radius,p.glow(0,0,radius,'#13256962','#20439a00'));
      c.restore();
    }
    const impact=frame.effects.find(e=>['hit','final'].includes(e.kind));
    const kick=impact?Math.sin(impact.age/470*Math.PI)*.94:0;
    const center=project(target);
    const show=!['portrait','full','end','face','break'].includes(cam.key);
    if(show) prism(p,project(target.clone().add(xyz(0,.06*kick,.23*kick))),t,kick);
    if(cam.key!=='full' && cam.key!=='face') trail(p,cam,score,frame);
    // Evaluate secondary motion from the score, never the previous draw.
    // A scrubbed frame and a continuously played one must agree.
    const wind=frame.pose.wind*.54 + sample(score,frame.ms-61).pose.wind*.32
      + sample(score,frame.ms-137).pose.wind*.14;
    figure(p,frame,r,cam,t,prop,wind);
    if(cam.key==='full') return;
    for(const e of frame.effects) {
      const point=['hit','final'].includes(e.kind)?center:
        project(e.kind==='parry'?r.right.end:r.waist.clone().lerp(r.neck,.61));
      feedback(p,point,e);
    }
  }
  return {resize,draw};
}

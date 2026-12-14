import { poses, blend } from './poses.js';

// A round is fed in stages. A live client can stop after approach() or
// verdict() and sample the last pose until the next confirmed fact arrives.
// This lab plays recorded facts, without guessing results from the numbers.
const windups = {
  折影交织: [
    ['draw','low','side','引势'],
    ['lift','high','below','回身'],
    ['pivot','low','side','折返'],
    ['high','suspend','rise','腾空'],
  ],
  闪回识破: [['recover','slip','reverse','闪回'],['pivot','low','side','回望']],
};
const contacts = {
  折影交织: [['cut','cross'],['plunge','fall'],['drive','sweep','echo','cross'],['descend','finish']],
  闪回识破: [[],['sweep','finish']],
};

export class Score {
  constructor() {
    this.segments = [];
    this.gates = [];
    this.time = 0;
    this.current = poses.set;
    this.caption = {};
    this.shot = 'portrait';
    this.shotAt = 0;
  }
  cue(ms, pose, label, shot=this.shot, fx=null, ease='smooth') {
    if (shot !== this.shot) this.shotAt = this.time;
    this.shot = shot;
    const to = typeof pose === 'string' ? poses[pose] : pose;
    this.segments.push({start:this.time, end:this.time+ms, from:this.current, to,
      label, shot, shotAt:this.shotAt, fx, ease, ...this.caption});
    this.current = to;
    this.time += ms;
  }
  approach({skill,die,type}) {
    this.caption = {skill,die,type};
    const [start,hold,shot,label]=windups[skill][die-1];
    this.cue(340,start,label,shot);
    this.cue(330,hold,'待拼点',shot);
    this.gates.push(this.time);
  }
  verdict({result,scores}) {
    this.caption = {...this.caption,result,scores};
    const label = {win:'拼赢',lose:'拼输',draw:'拼平'}[result];
    this.cue(175,this.current,label);
  }
  hit(side, index) {
    const {skill,die} = this.caption;
    if (side===2) {
      this.cue(132,'brace','迎击','side');
      this.cue(102,'recoil','受击','side','counter','out');
      this.cue(206,'recoil','失衡');
      return;
    }
    const path=contacts[skill][die-1];
    const last = skill==='折影交织' && die===4;
    const shot=last ? 'fall' : skill==='闪回识破' ? 'reverse' : 'wide';
    if(index) this.cue(115,index%2 ? 'cross' : 'lift','借势',shot,null,'out');
    this.cue(last ? 295 : 148,path[Math.min(index,path.length-1)],index ? '追击' : '出手',shot,null,'in');
    this.cue(last ? 136 : 85,this.current,index ? '追加命中' : '命中',shot,last?'final':'hit');
  }
  close({skill,die,type,hits,destroyed}) {
    if (destroyed) {
      this.cue(310,'recover','折影交织被摧毁','break','break','out');
    } else if (!hits.length) {
      if (type==='evade') this.cue(345,'pivot','无受击载体','reverse','shift');
      else if (this.caption.result==='draw') this.cue(360,'brace','双方收势','side','parry','out');
      else this.cue(350,'recover','未命中','side');
    } else if (hits.at(-1)===2) {
      this.cue(340,'recover','稳住重心','side');
    } else {
      const out = contacts[skill][die-1].at(-1);
      this.cue(out==='finish' ? 410 : 275,out,'随势',this.shot,null,'out');
    }
  }
}

export function stage(rounds) {
  const s=new Score();
  s.cue(850,'sight','凝神');
  s.cue(310,'sight','起手');
  for(const r of rounds) {
    s.approach(r);
    s.verdict(r);
    r.hits.forEach((side,index)=>s.hit(side,index));
    s.close(r);
  }
  s.caption={};
  s.cue(780,'rest','收势','end');
  s.cue(470,'rest','落定');
  return s;
}

const smooth = u=>u*u*(3-2*u);
export function sample(score,ms) {
  const t=Math.min(score.time,Math.max(0,ms));
  const segment=score.segments.find(c=>t<c.end) ?? score.segments.at(-1);
  const u=(t-segment.start)/((segment.originalEnd ?? segment.end)-segment.start);
  const k=segment.ease==='in' ? u*u*u*(4-3*u)
    : segment.ease==='out' ? 1-(1-u)**3*(1+3*u) : smooth(u);
  const pose=blend(segment.from,segment.to,k);
  pose.blink=(t>=193 && t<270) || (segment.fx==='counter' && u>.4) || (segment.from.blink && u<.2);
  // Transient effects survive follow-through, with a bounded lifetime.
  const effects=score.segments.filter(c=>c.fx && c.start<=t && t<c.start+470 &&
    !(score.cutTime<=t && c.start<score.cutTime))
    .map(c=>({kind:c.fx,age:t-c.start}));
  return {segment,pose,effects,ms:t};
}

// An authoring stress test. Drop every future cue and retain the sampled
// pose, including the exact state of the garment controls at interruption.
export function cutAt(score,ms) {
  const {pose,segment,ms:t}=sample(score,ms);
  const s = new Score();
  s.segments=score.segments.filter(c=>c.start<t);
  if (s.segments.length && s.segments.at(-1).end>t) {
    s.segments[s.segments.length-1]={...segment,originalEnd:segment.end,end:t};
  }
  s.cutTime=t;
  s.time=t;
  s.gates=score.gates.filter(g=>g<t);
  s.shot=segment.shot;
  s.shotAt=segment.shotAt;
  s.current=pose;
  // Interrupting in the air must not snap either foot to a generic stance.
  // Keep one support while the other foot steps back under the hips.
  const airborne=Math.min(pose.front[1],pose.back[1])>.18;
  const land=([x,,z])=>[x,.086,z];
  const front=land(pose.front), back=land(pose.back);
  const center=[(front[0]+back[0])/2,.713,(front[2]+back[2])/2];
  const react={...poses.recoil,front:pose.front,back:pose.back,
    hip:[pose.hip[0],pose.hip[1]-.032,pose.hip[2]],wind:pose.wind};
  s.cue(155,react,'试演中断',s.shot,'break','out');
  s.cue(airborne ? 278 : 198,{...poses.recover,hip:center,front,back},
    airborne?'落地缓冲':'缓冲',airborne?'rise':'side');
  const foot=[front[0]-.126,.086,front[2]-.314];
  s.cue(306,{...poses.draw,front,back:foot,hip:[front[0]-.061,.82,front[2]-.176]},
    '撤步','end');
  s.cue(421,{...poses.set,front,back:foot,hip:[front[0]-.052,.903,front[2]-.16]},
    '收势','end');
  return s;
}

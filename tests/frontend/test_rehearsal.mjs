import { test } from 'node:test';
import assert from 'node:assert/strict';
import { replays } from '../../battle_ui/static/rehearsal/replays.js';
import { Score, stage, sample, cutAt } from '../../battle_ui/static/rehearsal/score.js';
import { poses } from '../../battle_ui/static/rehearsal/poses.js';
import { bend, xyz, rig, framing, target } from '../../battle_ui/static/rehearsal/rig.js';
import { placeProp } from '../../battle_ui/static/rehearsal/prop.js';

test('waiting at the second roll reveals neither score nor branch, even with late results', () => {
  const common = stage(replays.win);
  const gate = common.gates[1];
  for (const rounds of Object.values(replays)) {
    const score = stage(rounds);
    assert.equal(score.gates[1], gate);
    for (let t=0;t<gate;t+=17) assert.deepEqual(sample(score,t),sample(common,t));
    assert.equal(sample(score,gate-1).segment.scores,undefined);
    assert.deepEqual(sample(score,gate).segment.scores,rounds[1].scores);
  }
  const live = new Score();
  live.approach({skill:'折影交织',die:2,type:'slash'});
  const hold = live.time;
  assert.equal(sample(live,hold+50000).segment.label,'待拼点');
  assert.deepEqual(sample(live,hold+50000).pose,sample(live,hold).pose);
  live.verdict({scores:[3,9],result:'win'});
  assert.equal(sample(live,hold).segment.label,'拼赢');
  assert.deepEqual(sample(live,hold+1000).effects,[]);
});

test('identical loss and hit continue differently only after card destruction', () => {
  const a = stage(replays.loss), b = stage(replays.break);
  const broken = b.segments.find(c=>c.fx==='break');
  assert.deepEqual(sample(a,broken.start-1),sample(b,broken.start-1));
  assert.equal(sample(a,a.gates[2]).segment.die,3);
  assert.equal(sample(b,b.gates[2]).segment.skill,'闪回识破');
  assert.equal(sample(b,b.gates[2]).segment.type,'evade');
  assert.equal(b.segments.some(c=>c.fx==='final'),false);
  assert.equal(b.segments.filter(c=>c.fx==='counter').length,1);
  assert.equal(b.segments.filter(c=>c.fx==='hit').length,2);
});

test('a win, a blocked hit and a tie never synthesize impacts', () => {
  for(const [key,rounds] of Object.entries(replays)) {
    const s = stage(rounds);
    assert.equal(s.gates.length,rounds.length);
    for(let i=0;i<rounds.length;i++) {
      const interval=s.segments.filter(c=>c.start>=s.gates[i] && c.start<(s.gates[i+1]??s.time));
      const hits = interval.filter(c=>['hit','final','counter'].includes(c.fx));
      assert.deepEqual(hits.map(c=>c.fx==='counter'?2:1),rounds[i].hits,key+' die '+(i+1));
    }
  }
  assert.equal(stage(replays.win).segments.filter(c=>c.label==='追加命中').length,2);
});

test('cuts keep the exact pose, preserve earlier motion and discard pending impacts', () => {
  const s=stage(replays.win);
  for(const c of s.segments) {
    const t=c.start+(c.end-c.start)*.63;
    const cut=cutAt(s,t);
    assert.deepEqual(sample(cut,t/2).pose,sample(s,t/2).pose);
    assert.deepEqual(sample(cut,t/2).effects,sample(s,t/2).effects);
    assert.deepEqual(sample(cut,t-1).pose,sample(s,t-1).pose);
    assert.deepEqual(sample(cut,t).pose,sample(s,t).pose);
    assert.deepEqual(sample(cut,t+1).effects,[{kind:'break',age:1}]);
    assert.ok(cut.segments.filter(k=>k.start>=t).every(k=>!k.scores));
    assert.equal(sample(cut,cut.time).segment.label,'收势');
  }
});

test('every pose is finite and two-bone IK keeps lengths under extension and folded poles', () => {
  assert.ok(Object.keys(poses).length>15);
  for(const replay of Object.values(replays)) {
    const s=stage(replay);
    for (let t=0;t<=s.time;t+=16) {
      const p=sample(s,t).pose;
      for(const [key,value] of Object.entries(p)) {
        if(key!=='blink') assert.ok([value].flat().every(Number.isFinite),key);
      }
      const r=rig(p);
      for(const a of [r.right,r.left]) {
        assert.ok(Math.abs(a.shoulder.distanceTo(a.elbow)-.276)<1e-8);
        assert.ok(Math.abs(a.elbow.distanceTo(a.end)-.27)<1e-8);
      }
      for(const [leg,goal] of [[r.lead,p.front],[r.rear,p.back]]) {
        assert.ok(Math.abs(leg.thigh.distanceTo(leg.knee)-.427)<1e-8);
        assert.ok(Math.abs(leg.knee.distanceTo(leg.heel)-.423)<1e-8);
        assert.ok(leg.heel.distanceTo(xyz(...goal))<1e-7);
        assert.ok(leg.toe.y>=.043-1e-7);
      }
    }
  }
  for(const d of [0,.04,2]) {
    const [joint,end]=bend(xyz(),xyz(0,d,0),xyz(0,1,0),.4,.4);
    assert.ok(Math.abs(joint.length()-.4)<1e-8);
    assert.ok(Math.abs(joint.distanceTo(end)-.4)<1e-8);
  }
});

test('torso twists do not move the stance and each contact reaches the prism', () => {
  const low=rig(poses.low);
  for(const yaw of [-82, 0, 72]) {
    const twist=rig({...poses.low,torso:[21,yaw,15]});
    assert.deepEqual(twist.lead,low.lead);
    assert.deepEqual(twist.rear,low.rear);
    assert.ok(twist.right.shoulder.distanceTo(low.right.shoulder)>.015);
  }
  for (const pose of [poses.cut,poses.plunge,poses.drive,poses.sweep,poses.echo]) {
    const hit=rig(pose);
    assert.ok(hit.lead.heel.distanceTo(low.lead.heel)<1e-7);
    assert.ok(hit.rear.toe.distanceTo(low.rear.toe)<.003);
    assert.ok(hit.tip.distanceTo(target)<.105);
  }
  assert.ok(rig(poses.descend).tip.distanceTo(target)<.105);
});

test('an airborne interruption lands before stepping back and never resumes the last hit', () => {
  const score=stage(replays.win), t=score.gates[3]-1;
  const cut=cutAt(score,t);
  const poseAt=ms=>rig(sample(cut,ms).pose);
  assert.ok(poseAt(t).lead.toe.y>.5);
  assert.deepEqual(poseAt(t),rig(sample(score,t).pose));
  const landing=cut.segments.find(c=>c.label==='落地缓冲');
  const planted=poseAt(landing.end).lead.heel;
  assert.ok(Math.abs(planted.y-.086)<1e-7);
  for(let ms=landing.end;ms<cut.time;ms+=13) {
    assert.ok(poseAt(ms).lead.heel.distanceTo(planted)<1e-7);
    assert.ok(!sample(cut,ms).effects.some(e=>e.kind==='final'));
  }
});

test('orbit changes joint projection while the original prop only gets a rigid pose and uniform size', () => {
  const score=stage(replays.win), frame=sample(score,score.gates[0]);
  const r=rig(frame.pose), prop={image:{},x:103,y:105.25};
  const seen=[];
  for(const pan of [0,90,180,270]) {
    const {project}=framing(frame,r,{lens:'full',pan,tilt:0,zoom:1},1200,800);
    const hand=project(r.right.end),tip=project(r.tip);
    const calls=[];
    const c=Object.fromEntries(['save','translate','rotate','scale','drawImage','restore']
      .map(name=>[name,(...args)=>calls.push([name,...args])]));
    placeProp(c,prop,hand,tip);
    assert.deepEqual(calls.map(a=>a[0]),['save','translate','rotate','scale','drawImage','restore']);
    assert.deepEqual(calls[1],['translate',hand.x,hand.y]);
    assert.ok(Number.isFinite(calls[2][1]));
    assert.ok(calls[3][1]>0 && calls[3][1]===calls[3][2]);
    assert.deepEqual(calls[4],['drawImage',prop.image,-103,-105.25,160,160]);
    seen.push(hand.x);
  }
  assert.ok(Math.max(...seen)-Math.min(...seen)>280);
});

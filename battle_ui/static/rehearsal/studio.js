import { replays } from './replays.js';
import { stage, sample, cutAt } from './score.js';
import { theatre } from './theatre.js';

const find = selector=>document.querySelector(selector);
const canvas=find('canvas');
const scene=await theatre(canvas);
const notes={
  win:'林羽持有两层羽流·终。第三骰只拼一次，命中后再追加两次命中。',
  loss:'第二骰拼输，林羽受击后压低重心，借下一次踏步接回第三骰。',
  break:'第二骰拼输，对手命中后摧毁折影交织。林羽收回原牌，改用闪回识破。',
  draw:'第二骰拼平，双方都没有命中。林羽收住动作，准备下一骰。',
  cancel:'第二骰拼赢，命中却被取消。保留拼点结果，略过这次命中反馈。',
};
const decisions={win:'胜',lose:'负',draw:'平'};
const view={lens:'auto',pan:0,tilt:0,zoom:1};
let take='win', score=stage(replays[take]), clock=0, speed=1, playing=false, waiting=false;
let previous=0, request=null, idle=0, spinning=false;
const motion=matchMedia('(prefers-reduced-motion: reduce)');
const time=find('#time'),toggle=find('#toggle'),stop=find('#interrupt');
const cut=()=>score.cutTime !== undefined;
function refresh() {
  time.max=score.time;
  find('#marks').replaceChildren(...score.gates.map(g=>{
    const mark=document.createElement('i');
    mark.style.left=g/score.time*100+'%';
    return mark;
  }));
  find('#note').textContent=cut()?'临时中断仅用于检查动作衔接。恢复原片后可以继续查看对局记录。'
    :waiting?'停在第二骰出结果之前。选择一条记录，观察同一个起势怎样接到不同结局。':notes[take];
  find('#takes').querySelectorAll('button').forEach(button=>{
    button.setAttribute('aria-pressed',String(!waiting&&!cut()&&button.dataset.take===take));
  });
  find('#await').setAttribute('aria-pressed',String(waiting));
  stop.querySelector('span').textContent=cut()?'恢复原片':'试演中断';
  toggle.querySelector('use').setAttribute('href',playing?'#pause':'#play');
  toggle.querySelector('span').textContent=playing?'暂停':clock>=score.time?'重播':'播放';
}

function draw() {
  const frame=sample(score,clock);
  const {skill,die,scores,result,label}=frame.segment;
  const info=find('#card');
  info.textContent=skill ? skill+' · 第'+die+'骰' : '';
  const roll=find('#roll');
  roll.hidden=!scores;
  if (scores) {
    roll.firstElementChild.textContent=scores[0];
    roll.lastElementChild.textContent=scores[1];
    info.textContent+=' · '+decisions[result];
  }
  find('#action').textContent=waiting?'待拼点':label;
  time.value=clock;
  time.style.setProperty('--t',clock/score.time*100+'%');
  const seconds=ms=>(ms/1000).toFixed(2);
  find('output').textContent=seconds(clock)+' / '+seconds(score.time)+' s';
  Array.from(find('#marks').children).forEach((el,i)=>el.classList.toggle('past',clock>=score.gates[i]));
  scene.draw(score,frame,view,idle);
}

function step(now) {
  request=null;
  const dt=previous ? Math.min(100,now-previous) : 0;
  previous=now;
  if(spinning) view.pan=(view.pan-.036*dt)%360;
  if(playing) {
    clock=Math.min(clock+dt*speed,score.time);
    if(clock===score.time) {playing=false;refresh();}
  } else if(waiting) idle+=dt/1000;
  draw();
  if(playing || spinning || (waiting&&!motion.matches)) request=requestAnimationFrame(step);
}
function run(play,hold=false) {
  if(request!==null) cancelAnimationFrame(request);
  request=null;
  playing=play;
  waiting=hold;
  previous=0;
  if(!hold&&!play) idle=0;
  refresh();
  step(performance.now());
}
function restart() {
  score=stage(replays[take]);
  clock=0;
  idle=0;
  run(true);
}
toggle.onclick=()=>{
  if(clock>=score.time) {restart();return;}
  run(!playing);
};
find('#restart').onclick=restart;
time.oninput=()=>{
  clock=Number(time.value);
  run(false);
};
find('#speed').onclick=event=>{
  const rates=[1,.5,.25,1.5];
  speed=rates[(rates.indexOf(speed)+1)%rates.length];
  event.currentTarget.textContent=speed+'×';
};
find('#await').onclick=()=>{
  score=stage(replays[take]);
  clock=score.gates[1]-1;
  run(false,true);
};
stop.onclick=()=>{
  if(cut()) {
    clock=score.cutTime;
    score=stage(replays[take]);
    run(false);
  } else {
    score=cutAt(score,clock);
    run(true);
  }
};
for (const button of document.querySelectorAll('[data-take]')) {
  button.onclick=()=>{
    take=button.dataset.take;
    score=stage(replays[take]);
    clock=waiting?score.gates[1]-1:Math.min(score.gates[1]-500,clock);
    if(!waiting) idle=0;
    run(true);
  };
}

const lenses=document.querySelectorAll('[data-view]');
const spin=find('#spin');
function orbit(active) {
  spinning=active;
  spin.setAttribute('aria-pressed',String(active));
  spin.textContent=active?'停转':'环视';
  if(active && request===null) {
    previous=performance.now();
    request=requestAnimationFrame(step);
  }
}
function resetView(lens) {
  orbit(false);
  Object.assign(view,{lens,pan:0,tilt:0,zoom:1});
  lenses.forEach(el=>el.setAttribute('aria-pressed',String(el.dataset.view===lens)));
  draw();
}
lenses.forEach(el=>el.onclick=()=>resetView(el.dataset.view));
spin.onclick=()=>{
  if(view.lens!=='full'&&view.lens!=='face') resetView('full');
  orbit(!spinning);
};
let drag=null;
const viewport=find('main');
viewport.onpointerdown=event=>{
  orbit(false);
  canvas.setPointerCapture(event.pointerId);
  drag={x:event.clientX,y:event.clientY,pan:view.pan,tilt:view.tilt};
};
viewport.onlostpointercapture=()=>{drag=null;};
viewport.onpointermove=event=>{
  if(!drag) return;
  view.pan=drag.pan+(drag.x-event.clientX)*.43;
  view.tilt=Math.max(-48,Math.min(62,drag.tilt+(event.clientY-drag.y)*.27));
  draw();
};
viewport.onwheel=event=>{
  event.preventDefault();
  view.zoom=Math.min(2.35,Math.max(.48,view.zoom*Math.exp(event.deltaY*.001)));
  draw();
};
viewport.ondblclick=()=>resetView(view.lens);
window.addEventListener('keydown',event=>{
  if(event.altKey||event.metaKey||event.ctrlKey||event.target.matches('input,button')) return;
  if(event.code==='Space') {event.preventDefault();toggle.click();}
  if(event.code==='ArrowLeft'||event.code==='ArrowRight') {
    event.preventDefault();
    clock=Math.max(0,Math.min(score.time,clock+(event.code==='ArrowLeft'?-1:1)*1000/60));
    run(false);
  }
});
new ResizeObserver(()=>{scene.resize();draw();}).observe(viewport);
scene.resize();
resetView('auto');
run(false);

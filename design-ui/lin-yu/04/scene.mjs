// 虚空障壁 · 第一次招架，时间单位为秒。后脚在原地，前脚在受力前落地。
import { still, n } from '../03/portraits.mjs'
import { base, face } from './face.mjs'
import { defs, figure, wrist, group, move, gleam, fill, ramp } from './figure.mjs'

export const duration = 5
export const contact = 1.95
const pulse = (t,a,b,c,d) => ramp(t,a,b) - ramp(t,c,d)
const cycle = t => Math.sin(t * Math.PI * 2 / duration)
const fade = (alpha,art) => alpha <= 0 ? '' : `<g opacity="${n(alpha)}">${art}</g>`
const ellipse = (x,y,w,h,c) => `<ellipse cx="${n(x)}" cy="${n(y)}" rx="${n(w)}" ry="${n(h)}" fill="${c}"/>`

export function poseAt(t) {
  const lift = pulse(t,.57,.84,3.58,3.98)
  const focus = pulse(t,.8,1.08,2.77,3.71)
  const load = pulse(t,.98,1.76,3.01,4.04)
  const step = ramp(load,.075,.925)
  const foot = 59*Math.sin(Math.PI*step)
  const arm = pulse(t,1.06,1.73,2.96,4.21)
  const recoil = pulse(t,contact,contact+.115,contact+.165,contact+.56)
  const breath = 2.6*cycle(t)
  const dx = -240*load + 19*recoil + 16*pulse(t,.79,.99,1.02,1.35)
  const dy = 75*load + 13*recoil + 19*pulse(t,.84,1.07,1.1,1.38)
  const wind = .12*cycle(2*t) + .34*pulse(t,1.2,1.61,1.61,1.95)
    + .82*pulse(t,contact,2.21,2.24,2.86) - .31*pulse(t,3.24,3.89,3.9,4.6)
  return {lift,focus,step,foot,load,arm,recoil,breath,dx,dy,wind}
}

const blues = `
    <linearGradient id="blouse" x1=".9" y1=".09" x2=".6" y2=".77">
      <stop stop-color="#fffefa"/><stop offset=".45" stop-color="#eef4ff"/><stop offset="1" stop-color="#b9ccef"/>
    </linearGradient>
    <linearGradient id="air" x2="0" y2="1">
      <stop stop-color="#acbfee"/><stop offset=".48" stop-color="#cedff9"/><stop offset=".9" stop-color="#f4faff"/>
    </linearGradient>
    <linearGradient id="floor" x2="0" y2="1">
      <stop stop-color="#e7f1ff"/><stop offset="1" stop-color="#b0caf9"/>
    </linearGradient>
    <linearGradient id="ice" x2=".18" y2="1">
      <stop stop-color="#9fc6ff"/><stop offset=".55" stop-color="#d6e7ff"/><stop offset="1" stop-color="#f7fdff"/>
    </linearGradient>
    <linearGradient id="barrier" x1="0" x2="1">
      <stop stop-color="#1537cf" stop-opacity=".88"/>
      <stop offset=".36" stop-color="#009bff" stop-opacity=".46"/>
      <stop offset=".84" stop-color="#67ffff" stop-opacity=".12"/>
      <stop offset="1" stop-color="#fcffff" stop-opacity=".94"/>
    </linearGradient>
    <linearGradient id="ray" x1="0" x2="1">
      <stop stop-color="#b275ff" stop-opacity="0"/><stop offset=".49" stop-color="#a24cff"/>
      <stop offset=".89" stop-color="#fc518a"/><stop offset="1" stop-color="#ffb772"/>
    </linearGradient>
    <radialGradient id="glow">
      <stop stop-color="white"/><stop offset=".22" stop-color="#d4ffff" stop-opacity=".82"/>
      <stop offset="1" stop-color="#70f9ff" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="spark">
      <stop stop-color="white"/><stop offset=".26" stop-color="#fff5b5" stop-opacity=".98"/>
      <stop offset="1" stop-color="#ff73b4" stop-opacity="0"/>
    </radialGradient>`

function stage(t,{step,foot,dx}) {
  const sole = 396-411*step
  const stars = [[-607,4,1.2],[-809,768,.84],[-530,946,.41],[-211,94,.4],[803,61,.63],
    [1138,658,1.3],[1319,858,.69],[1000,198,.38],[1395,187,1.6],[896,1022,.61]]
  return fill('air','M-1100 -150H1670V1360H-1100Z') +
    `<g fill="none" stroke="#fff" stroke-width="2" opacity=".51">
      <circle cx="290" cy="138" r="1001"/><circle cx="290" cy="138" r="1031"/>
      <path d="M-809 -140V911 M1395 -142V583 M1138 504V794"/>
    </g>` +
    stars.map(([x,y,s],i)=>gleam(x,y,s*(.86+.17*cycle(t*2+i)))).join('') +
    fill('ice','M-1060 652L-606 1134L-918 999L-735 1175H1407L1263 967L1321 1001L1579 606V1221H-1060Z') +
    fill('#fff','M-1060 652L-606 1134L-726 1052Z M1407 1175L1263 967L1309 1033Z M1246 1126L1579 606L1341 1070Z') +
    fill('floor','M-1100 1179H1700V1370H-1100Z') +
    fill('#fff','M-940 1173H1560L1184 1183H-259L-462 1191Z M-990 1264L-203 1277H-990Z M800 1247L1600 1235L1426 1252Z') +
    fade(.27,ellipse(dx+500,1226,454+step*228,19,'#8ca0d8')) +
    ellipse(538,1220,105,6,'#7f96d2') + fade(.94-foot/100,ellipse(sole-41,1240,116+foot*.2,7,'#7a90c7'))
}


// 光幕跟随掌心。光点到达左缘才开始散开，接触后和手一起回弹。
function guard(t,{dx,dy,arm,recoil}, [x,y] = wrist(arm)) {
  const radius = pulse(t,1.48,1.84,2.57,3.02)
  const hit = pulse(t,contact-.012,contact+.045,contact+.075,contact+.38)
  const scaleX = radius*(1-.21*recoil)
  const scaleY = radius*(.93+.07*hit)
  const cx=x+dx-40-58*scaleX, cy=y+dy-41
  const transform = move(cx,cy)+` rotate(13) scale(${n(scaleX)} ${n(scaleY)})`
  const rim = `<g fill="none">
    <ellipse rx="77" ry="386" stroke="#87faff" stroke-width="5"/>
    <ellipse rx="63" ry="313" stroke="#fff" stroke-width="3"/>
    <path stroke="#346aff" stroke-width="3" d="M-41 -366 C-115 -280 -119 218 -54 343 M50 -324 Q119 -28 48 361"/>
  </g>`
  const screen = radius < .01 ? '' : fade(Math.min(1,radius*2),group(transform,
    ellipse(0,0,78,388,'url(#barrier)') + rim +
    fill('#215fee','M46 -325 C-63 -640 -139 129 -14 382 C-164 149 -44 -683 46 -325Z') +
    fill('#fff','M-63 230 Q-19 562 47 307 Q-21 579 -63 230Z M-72 -114 Q-46 -484 38 -335 Q-38 -511 -72 -114Z') +
    gleam(2,-383,1.93) + gleam(-51,302,1.52) + gleam(59,-109,.8,'#6dfaff') +
    gleam(-78,-168,.68) + gleam(23,363,1.04,'#63fbff')))
  const strike = cx-80*scaleX
  const age = t-contact
  const burst = fade(hit,ellipse(strike,cy,254,190,'url(#glow)') +
    gleam(strike,cy,4.25,'#fff',10) + gleam(strike,cy,3.7,'#fff',94))
  const shards = Array.from({length:10},(_,i)=>{
    const u=ramp(age,.008,.51+i%4*.073)
    if (u<=0 || u>=1) return ''
    const a = (i%2?1:-1)*(.47+i*.084)
    const r = (350 + 98*(i%4))*Math.sqrt(u)
    const size = (1-u)*(.75+.35*(i%3))*ramp(age,0,.082)
    return group(move(strike-40-Math.cos(a)*r,cy+Math.sin(a)*r+45*u*u)+` rotate(${n(82-a*57+u*66)}) scale(${n(size)})`,
      fill(i%3===0?'#ff789f':'#2978ff','M0 -48 L11 4 L0 33 L-8 -8Z') +
      fill('#fff','M0 -48 L11 4 L0 31Z'))
  }).join('')
  return screen + incoming(t,strike,cy) + shards + burst
}

function incoming(t,strike,y) {
  const glow=pulse(t,.36,.78,contact+.06,contact+.28)
  if (glow===0) return ''
  const travel = Math.min(1,Math.max(0,(t-1.12)/(contact-1.12)))
  const approach = travel**2*(1.5-.5*travel)
  const x = -818 + (strike+22+818)*approach
  const cy = 365 + (y-365)*approach - 28*Math.sin(approach*Math.PI)
  const stretch = .24 + .76*ramp(t,.99,contact)
  const streak = fill('ray','M-956 -88 C-388 -231 -303 68 0 0 C-313 148 -497 -168 -956 11Z') +
    fill('ray','M-853 109 C-425 39 -258 77 0 -18 C-249 146 -532 37 -853 150Z') +
    fill('#fff','M-788 -99 C-440 -150 -360 68 -6 0 C-276 88 -451 -139 -788 -99Z') +
    fill('#ff829f','M-405 -91 C-279 -76 -102 28 -10 -6 Q-122 8 -405 -91Z')
  return fade(glow,group(move(x,cy),
    group(`scale(${n(stretch)} ${n(stretch)})`,streak) +
    ellipse(-26,0,138,101,'url(#spark)') + gleam(-30,0,2.11,'#f56592',-12) +
    gleam(-30,0,1.57,'#fff',-12) + gleam(-30,0,2.2,'#fff',90)))
}

const svg = (title,box,art) => `<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="1920" height="1080" viewBox="${box}">
  <title>林羽 · ${title}</title>
  ${defs.replace(/\s*<\/defs>/,blues+'\n  </defs>')}
  ${art}
</svg>`

export function frame(t) {
  const pose = poseAt(t)
  return svg('虚空障壁','-950 -86 2496 1404',stage(t,pose) + guard(t,pose) + figure(pose))
}

export const standingDuration = 3
export function standingFrame(t) {
  const lift = pulse(t,.55,.82,2.18,2.59)
  const body = still.slice(still.indexOf('<g id="hair-flow">'),still.indexOf('</svg>'))
  return svg('凝神','34 -45 800 450',fill('air','M-100 -50H960V485H-100Z') + body.replace(base,face(lift)))
}

export { svg, stage, guard, pulse }

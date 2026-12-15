// 07 · 凝神。以 02 的闭眼立绘为唯一原画。首帧和末帧都落回原画坐标。
import { readFileSync, writeFileSync } from 'node:fs'
import { pathToFileURL } from 'node:url'

const original = readFileSync(new URL('../02/LinYu-Pause.svg', import.meta.url),'utf8').replaceAll('\r\n','\n')
export const still = original.replace(/^ +<path fill="#fbd8d6" .*\/>\n/m,'')
export const duration = 8
const keys = 48
const round = value => Number(value.toFixed(2))
const smooth = (x,a,b) => {
  const t = Math.min(1,Math.max(0,(x-a)/(b-a)))
  return t*t*(3-2*t)
}

// 吸气略短于呼气。相位只沿发束和衣料变化，头部、领结与胸前的手一起升降。
export function motion(t) {
  const phase = 2*Math.PI*(t%duration)/duration
  const breath = 2*phase + .28*(1-Math.cos(2*phase))
  const rise = 2*(Math.cos(breath)-1)
  const wave = lag => .72*Math.sin(phase) + .28*(Math.sin(2*phase-lag)+Math.sin(lag))
  const breeze = wave(.5)
  return {
    rise,
    'hair-flow'(x,y) {
      const right = smooth(x,488,974)
      const left = 1-smooth(x,108,264)
      const curl = right*wave(.55*right + .55*smooth(y,310,550))
      return [x+5*curl+7*left*breeze, y+rise-19*curl-4*left*breeze]
    },
    'hair-front'(x,y) {
      const tip = smooth(y,213,522)
      return [x+10*tip*wave(.8*tip),y+rise-6*tip*breeze]
    },
    shirt(x,y) {
      // 上臂到手腕逐渐减弱，掌心与原剑的坐标始终不动。
      return [x,y+rise*(1-smooth(y,365,445))]
    },
    hands(x,y) {
      return [x,y+(y<400 ? rise : 0)]
    },
    bow(x,y) {
      if (y<400) return [x,y+rise]
      return [x+5*smooth(y,485,694)*wave(.9),y]
    },
    hem(x,y) {
      // 里外两层共用同一条位移曲线，腰线锁定。
      const edge = smooth(y,520,960)
      const gust = edge*wave(.78+.65*edge)
      return [x+7*gust,y-10*gust*smooth(x,250,920)]
    }
  }
}

const tracks = Array.from({length:keys+1},(_,i) => motion(i*duration/keys))
const clock = `dur="${duration}s" repeatCount="indefinite"`

// 只处理下列图层的绝对坐标曲线。其余图层连同原始变换和渐变直接保留。
function points(d,warp) {
  return d.replace(/(-?\d+) (-?\d+)/g,(_,x,y) => warp(+x,+y).map(round).join(' '))
}

function draw(time) {
  const live = time === undefined
  const pose = live ? null : motion(time)
  const shape = still.replace(/<g id="(hair-flow|hair-front|shirt|bow|hands|skirt|lining)">([\s\S]*?)<\/g>/g,
    (group,layer) => {
      const key = layer==='lining' || layer==='skirt' ? 'hem' : layer
      return group.replace(/ d="([^"]+)"\/>/g,(tag,d) => {
        if (!live) return ` d="${points(d,pose[key])}"/>`
        const frames = tracks.map(p=>points(d,p[key]))
        if (frames.every(frame=>frame===d)) return tag
        return ` d="${d}"><animate attributeName="d" ${clock} values="${frames.join(';')}"/></path>`
      })
    })
  const lift = live
    ? `<g id="breath"><animateTransform attributeName="transform" type="translate" ${clock} values="${tracks.map(p=>'0 '+round(p.rise)).join(';')}"/>`
    : `<g id="breath" transform="translate(0 ${round(pose.rise)})">`
  return shape.replace('<g id="head"',lift+'<g id="head"')
    .replace('<g id="hair-front">','</g><g id="hair-front">')
}

export const idle = draw()
export const frame = seconds => draw(seconds)

// 预览底色与脚下的接触阴影只用于短片。立绘本身始终透明。
export function preview(seconds) {
  const art = frame(seconds)
  return art.replace('<g id="hair-flow">',`<defs>
    <linearGradient id="air" x2="0" y2="1">
      <stop stop-color="#b7cbf2"/><stop offset=".69" stop-color="#e6edfc"/><stop offset="1" stop-color="#fafbff"/>
    </linearGradient>
    <radialGradient id="light">
      <stop stop-color="white" stop-opacity=".36"/><stop offset="1" stop-color="white" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="floor">
      <stop stop-color="#365694" stop-opacity=".2"/><stop offset="1" stop-color="#587cbe" stop-opacity="0"/>
    </radialGradient>
  </defs>
  <rect x="-24" y="-59" width="1090" height="1210" fill="url(#air)"/>
  <ellipse cx="276" cy="375" rx="630" ry="630" fill="url(#light)"/>
  <g fill="url(#floor)">
    <ellipse cx="466" cy="1088" rx="424" ry="30"/>
    <ellipse cx="333" cy="1091" rx="109" ry="7"/>
    <ellipse cx="491" cy="1073" rx="97" ry="6"/>
  </g>
  <g id="hair-flow">`)
}

if (process.argv[1] && import.meta.url===pathToFileURL(process.argv[1]).href) {
  writeFileSync(new URL('LinYu-Pause.svg',import.meta.url),still)
  writeFileSync(new URL('LinYu-Idle.svg',import.meta.url),idle)
}

// 05 · 头先转向左侧，肩和腰随后。这里的坐标沿用凝神稿的头部局部坐标。
import { n, between } from '../03/portraits.mjs'
import { base } from '../04/face.mjs'
import { ramp, lerp, move, group, fill, gleam } from '../04/figure.mjs'

// 保留原预览第 0.84 秒的朝向作为起点。
export const rest = ramp(.84,.76,1.44)
const idleEyes = between(base,'<g id="eyes">','<path fill="#a96065"')
const brow = between(idleEyes,'<path fill="#52405a"','</g>')
const closed = between(idleEyes,'<path fill="#141533"','<path fill="#52405a"')

// 同一条上睑展开。眼尾收短，瞳色收在睑内，眼神跟随目标，开合量不参与瞳心位置。
function lid(side, lift, yaw, look) {
  const turn = rest + .25*yaw
  if (!lift) return closed
  const p = (a,b) => n(lerp(a,b,lift))
  const id = side===1 ? 'near' : 'far'
  const h = 17-2*turn
  const arc = `M${p(-33,-30)} ${p(4,5)} C${p(-13.8,-16)} ${p(11.6,-h)} ${p(7,9)} ${p(10.5,-h-3)} ${p(30,26)} ${p(2.2,-4-turn*2)}`
  const top = arc + ` Q${p(35,31)} ${p(.4,-1-turn*2)} ${p(40,36)} ${p(-2,-5-turn*3)}
    Q${p(34,33)} ${p(4,2-turn*2)} ${p(27,24)} ${p(6,-turn*2)} L${p(32,24)} ${p(6,-turn*2)}
    C${p(14,8)} ${p(17.33,-h+2)} ${p(-7.67,-13)} ${p(16.67,-h+5)} ${p(-33,-30)} ${p(4,5)}Z`
  const opening = arc + ` C${p(7,19)} ${p(10.5,1+(20+1.4*yaw)*lift*lift)} ${p(-13.8,-11)} ${p(11.6,2+(21+2*yaw)*lift*lift)} ${p(-33,-30)} ${p(4,5)}Z`
  const cx = n(side===1 ? -6.81-4.3*look : 2.67+3*look)
  return `<clipPath id="${id}"><path d="${opening}"/></clipPath>
    <g clip-path="url(#${id})">
      <path fill="#fff" d="${opening}" opacity=".92"/>
      <g transform="translate(${cx} ${n(-1.72+2.6*look)})">
        <ellipse rx="${n(15.91-1.9*yaw)}" ry="${n(17.9-3.3*yaw)}" fill="url(#eye-tone)"/>
        <ellipse rx="${n(7-1.2*turn)}" ry="9" cy="${n(-3+2.3*look)}" fill="#141a39"/>
        <circle cx="${-side*(6-2*turn)}" cy="${n(-1.2-1.1*look)}" r="3" fill="white"/>
      </g>
    </g>${fill('#171635',top)}`
}

function eyes(lift,yaw,look) {
  const eye = (side,x,y,sx,sy) => {
    const angle = n(side*(2.89*lift-yaw*2))
    const iris = group(`rotate(${angle})`,lid(side,lift,yaw,look))
    return group(move(x,y)+` scale(${n(sx)} ${n(sy)})`,iris+brow)
  }
  const farEye = eye(-1,326.64-46*yaw,260.35-1.3*yaw,-.81+.255*yaw,.94-.115*yaw)
  const nearEye = eye(1,422.27-67*yaw,261.85-.7*yaw,1.03-.09*yaw,1)
  return `<g id="eyes">${farEye}${nearEye}</g>`
}


// 两张同构的原画。第一列保留选定的睁眼稿，第二列画到左前方，双眼始终可见。
function contour(from,to,u) {
  const coords = /-?\d+(?:\.\d+)?/g
  const targets = to.match(coords)
  let index=0
  return from.replace(coords,s=>n(lerp(Number(s),Number(targets[index++]),u)))
}

export function face(lift,turn=0,look=0) {
  const at = (a,b) => n(lerp(a,b,turn))
  const path = (from,to) => contour(from,to,turn)
  const skull = path(
    'M245.5 238.86 C223.69 91.58 318.85 32.73 413.5 35.92 Q568.38 44.96 574.11 221.11 L511.38 311.55 Q410.99 348.4 303.44 296.33Z',
    'M249 222 C228 99 311 32 418 35 Q571 43 575 222 L508 301 Q438 266 338 236Z')
  const jaw = path(
    'M278.16 205.31 L496.94 158.43 L507.91 247.39 C546.06 218.89 556.52 262.58 520.06 280.66 Q509.1 285.58 500.68 284.66 Q486.52 332.96 391.14 369.58 Q378.02 374.62 364.36 365.43 Q334.32 344.77 317.93 325.08 Q305.12 310.42 300.24 300.27 Q292.62 291.27 289.39 280.54 L285.32 261.88 Q281.31 236.5 278.16 205.31Z',
    'M258 203 L461 153 L464 238 C502 204 514 253 476 273 Q461 280 452 278 Q430 327 341 358 Q321 365 308 351 Q285 329 273 306 Q265 298 263 284 Q257 274 257 259 L257 242 Q256 220 258 203Z')
  const ear = path(
    'M508.17 260.27 Q536.48 229.85 534.21 258.5 Q527.17 253.35 519.17 268.54 Q518.17 257.39 508.17 260.27Z',
    'M462 252 Q490 216 490 249 Q481 243 474 260 Q473 250 462 252Z')
  const plane = path(
    'M280.7 217.39 Q316.01 247.74 342.35 221.16 Q358.7 241.31 398.97 223.12 Q434.24 245.04 474.59 219.27 L487.14 248.15 Q480.6 313.5 394.91 363.69 Q377.14 374.39 364.4 364.43 Q334.32 344.77 317.93 325.08 Q305.12 310.42 300.24 300.27 Q292.62 291.27 289.39 280.54 L285.32 261.88 Q281.31 236.5 280.7 217.39Z',
    'M258 206 Q296 234 316 212 Q345 229 362 211 Q389 233 430 208 L441 241 Q430 306 344 352 Q321 364 308 350 Q285 329 273 306 Q265 298 263 284 Q257 274 257 259 L257 242 Q256 220 258 206Z')
  const bridge = path(
    'M358.04 280.72 Q356.9 288.59 350.95 293.59 L361.81 297.45 L355.99 292.54Z',
    'M296 278 Q295 285 287 291 L300 294 L293 289Z')
  const lips = path(
    'M352.66 319.63 Q362.56 321.41 371.5 318.68 Q362.61 324.47 352.66 319.63Z',
    'M298 314 Q306 313 315 313 Q307 316 298 314Z')
  const bangs = path(
    'M243.04 235.54 C213.15 118.62 287.54 26 388.96 32.92 C472.5 10.38 578.08 84.15 582.85 212.92 Q535.86 218.81 502.94 253.27 Q496.79 212.39 445.87 173.39 Q453.98 203.77 480.21 221.04 Q429.1 213.81 400.36 165.85 Q405.44 197.69 435.14 208.73 Q394.48 211.66 374.4 186.54 Q384.21 214.5 402.21 229.31 Q365.4 224.73 348.75 188.89 Q334.98 212.96 301.55 224.85 Q313.47 209.89 313.55 200.89 Q291.28 228.81 279.09 229.34 Q270.16 287.78 295.29 302.51 Q258.35 311.7 243.04 235.54Z',
    'M224 235 C218 120 282 25 387 32 C476 19 576 82 580 201 Q498 198 461 245 Q451 205 400 164 Q414 198 444 218 Q391 210 350 155 Q358 193 392 210 Q344 204 323 174 Q331 203 352 214 Q313 209 305 177 Q294 205 264 218 Q280 201 274 191 Q263 215 249 221 Q235 249 208 263 Q225 244 224 235Z')
  const strand = path(
    'M479.68 165.54 C488.67 182.54 490.22 199.14 499.47 215.82 C487.45 210.67 482.98 192.88 479.68 165.54Z',
    'M401 173 C446 206 385 282 500 323 C391 313 431 219 401 173Z')
  const rim = path(
    'M247.16 175.73 Q256.81 77.73 361.73 41.81 Q312.54 64.89 289.39 124.81 L290.43 105.85 L267.23 164.62 L267.31 146.66 L247.89 207.77Z',
    'M236 171 Q243 80 354 39 Q306 61 278 119 L281 99 L256 158 L257 138 L234 200Z')
  const clip = group(move(at(526.94,464),at(209.27,193))+` rotate(${at(.46,7)}) translate(-531 -210)`,
    fill('#215bff','M476 140 Q494 167 534 187 L517 157 L563 205 L519 217 Q512 196 476 140Z') + fill('#49e3ff','M508 217 L572 197 L530 218Z') + gleam(531,210,.8))
  const crest = group(move(at(-1.34,-20),0),`<path opacity=".55" fill="#343e79" d="M270 157 Q289 104 326 80 L320 93 Q358 66 392 68 Q355 74 337 102 L341 88 L301 134 L305 119Z M386 45 Q452 23 508 87 Q486 67 433 53 L445 64Z"/>`)
  return `<g id="head" transform="translate(405 150) scale(.90) rotate(-12) translate(-416 -211)">
    <linearGradient id="eye-tone" x1="0" x2="0" y1="0" y2="1">
      <stop stop-color="#14142f"/><stop offset=".52" stop-color="#1d2955"/><stop offset="1" stop-color="#5fafee"/>
    </linearGradient>
    ${fill('#0e1332',skull)}${fill('#f1d8cb',jaw)}${fill('#dab9b3',ear)}${fill('#fff6ed',plane)}
    ${fill('#debcab',bridge)}${eyes(lift,turn,look)}${fill('#ae6661',lips)}
    ${fill('hair',bangs)}${fill('#101535',strand)}${crest}${fill('rime',rim)}${clip}
  </g>`
}

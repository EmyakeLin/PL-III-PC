// 造型稿 03 只从 02 的闭眼站姿取脸。眼睑开合与身体动作互相独立。
import { readFileSync, writeFileSync } from 'node:fs'

function original(pose) {
  return readFileSync(new URL(`../02/LinYu-${pose}.svg`, import.meta.url), 'utf8').replaceAll('\r\n', '\n')
}

export const still = original('Pause')
export const leap = original('Leap')
export const n = x => Number(x.toFixed(2))
export const open = 0.98

export function between(svg, start, end) {
  const from = svg.indexOf(start)
  const to = svg.indexOf(end, from + start.length)
  if (from < 0 || to < 0) throw new Error(`图层缺失 ${start} → ${end}`)
  return svg.slice(from, to).trimEnd()
}

const head = svg => between(svg, '<g id="head"', '<g id="hair-front"')
const master = head(still)

// 腾空时露出侧颈，收进耳后暗面和鬓角，避免在颊边留一个黑色尖角。
const flying = master
  .replace('translate(405 150)', 'translate(711 209)')
  .replace('M245 241 C223 92 319 33 413 36 Q568 45 574 221 L511 313 Q409 352 300 300Z',
           'M247 211 C239 106 305 43 413 39 Q550 46 572 206 L513 290 Q421 304 337 209Z')
  .replace('Q272 289 299 304 Q260 314 244 235Z', 'Q264 250 251 244 Q245 244 244 235Z')

function expression(head, lift) {
  if (lift <= 0) return head
  const t = Math.min(1, lift / open)
  const p = (closed, raised) => n(closed + (raised - closed) * t)
  // 把原闭眼弧线在眼尾处拆开，保持内眼角和原来那一小笔睫毛。
  const arch = `M-33 4 C${p(-15.19, -16)} ${p(11.01, -18)} ${p(4.14, 8)} ${p(11.04, -22)} 25 ${p(4.08, -10)}`
  const lash = arch +
    ` Q${p(32.37, 32)} ${p(1.62, -7.6)} 40 ${p(-2, -10)} Q34 ${p(4, -5)} 27 ${p(6, -4)} L32 ${p(6, -4)}` +
    ` Q${p(26.71, 27)} ${p(9.33, -2.75)} 21 ${p(11.28, -4)} C${p(5.37, 8)} ${p(16.61, -14)} ${p(-12.63, -14)} ${p(14.19, -14)} -33 4Z`
  const opening = arch +
    ` L${p(25, 28)} ${p(4.08, -4.6)} C${p(4.14, 24)} ${p(11.04, 23)} ${p(-15.19, -18)} ${p(11.01, 23)} -33 4Z`

  // 虹膜固定在原眼位，开合只改变上眼睑、露出的面积和反光。
  const eye = far => {
    const id = far ? 'far-eye' : 'near-eye'
    return `<clipPath id="${id}"><path d="${opening}"/></clipPath>
        <g clip-path="url(#${id})">
          <path fill="#fffefa" d="${opening}"/>
          <g transform="translate(${far ? 0 : -4} .25)">
            <ellipse rx="18.8" ry="17.3" fill="url(#iris)"/>
            <ellipse rx="11.3" ry="14.3" cy="-4.8" fill="#15193b"/>
            <path fill="#88ebff" d="M-9 11 Q2 15 13 6 Q4 20 -9 11Z"/>
            <use xlink:href="#lumen" transform="translate(${far ? 7.2 : -7.2} ${p(12, -3.1)}) scale(${p(.1, .315)} ${p(.09, .18)})" fill="white"/>
          </g>
        </g>
        <path fill="#141533" d="${lash}"/>`
  }
  const closed = between(master, '<path fill="#141533"', '<path fill="#52405a"')
  return head.replace(closed, eye(true)).replace(closed, eye(false))
}

export function standing(lift) {
  if (lift <= 0) return still
  return still.replace('林羽 · 凝神', '林羽 · 抬眸').replace(master, expression(master, lift))
}

// 锚点在发顶与下颌的中间。动作只能平移、转动整颗头，不能拉伸脸或挪动五官。
export function portrait(x, y, tilt, lift) {
  return expression(flying, lift).replace('translate(711 209)', `translate(${n(x)} ${n(y)}) rotate(${n(tilt)})`)
}

export function drawings() {
  const duet = original('Duet')
  const right = group => group.replaceAll('id="', 'id="b_').replace(/url\(#(far-eye|near-eye)\)/g, 'url(#b_$1)')
  return {
    Pause: still,
    Gaze: standing(open),
    Leap: leap.replace(head(leap), flying),
    Duet: duet.replace(right(head(leap)), right(flying))
  }
}

if (process.argv.includes('--draw')) {
  for (const [name, svg] of Object.entries(drawings())) {
    writeFileSync(new URL(`LinYu-${name}.svg`, import.meta.url), svg)
  }
}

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
  let i = 0
  return head.replace(/<path fill="#141533" [^>]*\/>/g, () => {
    const far = i++ === 0
    const id = far ? 'far-eye' : 'near-eye'
    const arc = 17 - 38 * lift
    const lid = `M-33 4 Q0 ${n(arc)} 40 -2 Q34 ${n(4 - 6 * lift)} 27 ${n(6 - 10 * lift)} L32 ${n(6 - 9 * lift)} Q5 ${n(23 - 35 * lift)} -33 4Z`
    const opening = `M-33 4 Q0 ${n(arc + 3)} 32 2 Q6 ${n(20 + 4 * lift)} -33 4Z`
    return `<clipPath id="${id}"><path d="${opening}"/></clipPath>
        <g clip-path="url(#${id})">
          <path fill="#fffefa" d="${opening}"/>
          <g transform="translate(${far ? 1 : -5} ${n(4 + 7.5 * (1 - lift / open))})">
            <ellipse rx="15.4" ry="13.8" fill="url(#iris)"/>
            <ellipse rx="6.2" ry="9.2" cy="-2" fill="#0f1c55"/>
            <use xlink:href="#lumen" transform="translate(${far ? 6 : -6} -1) scale(.216 .102)" fill="white"/>
          </g>
        </g>
        <path fill="#141533" d="${lid}"/>`
  })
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
    Gaze: still.replace('林羽 · 凝神', '林羽 · 抬眸').replace(master, expression(master, open)),
    Leap: leap.replace(head(leap), flying),
    Duet: duet.replace(right(head(leap)), right(flying))
  }
}

if (process.argv.includes('--draw')) {
  for (const [name, svg] of Object.entries(drawings())) {
    writeFileSync(new URL(`LinYu-${name}.svg`, import.meta.url), svg)
  }
}

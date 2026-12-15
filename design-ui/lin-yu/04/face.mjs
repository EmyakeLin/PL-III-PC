import {still, between, n} from '../03/portraits.mjs'

// 从凝神原稿取得整颗头。新稿的脸部轮廓、眉毛和嘴角始终共用这份路径。
export const base = between(still, '<g id="head"', '<g id="hair-front">')
const closed = between(base, '<path fill="#141533"', '<path fill="#52405a"')

export function face(lift, focus = 0) {
  if (!lift) return base
  const p = (a,b) => n(a + (b-a)*lift)
  const arch = `M-33 4 C${p(-13.8,-15)} ${p(11.6,-11)} ${p(7,9)} ${p(10.5,-15)} 30 ${p(2.2,-3)}`
  const lash = arch +
    ` Q${p(35,34)} ${p(.4,-2)} ${p(40,38)} ${p(-2,-5)} Q${p(34,32)} ${p(4,.5)} ${p(27,23)} ${p(6,.5)}` +
    ` L${p(32,23)} ${p(6,.5)} C${p(14,9)} ${p(17.33,-8.9)} ${p(-7.67,-10)} ${p(16.67,-7.8)} -33 4Z`
  const opening = arch +
    ` L${p(30,26)} ${p(2.2,1)} C${p(7,8)} ${p(10.5,1 + 19*lift*lift)} ${p(-13.8,-11)} ${p(11.6,2 + 19*lift*lift)} -33 4Z`
  // 视线先落到来光一侧。两只眼睛在画面上同向移动，开合不拖动瞳心。
  function eye(side) {
    const near = side === 1
    const id = near ? 'near-eye' : 'far-eye'
    const width = p(1,near ? .9 : .975)
    const cx = n(((near ? -3.5 : -1.6) - side*(3.9 + 3.7*focus))/width)
    return `<g transform="scale(${width} 1)">
      <clipPath id="${id}"><path d="${opening}"/></clipPath>
      <g clip-path="url(#${id})">
        <path d="${opening}" fill="#fff" opacity=".49"/>
        <g transform="translate(${cx} -0.6)">
          <ellipse rx="15.9" ry="13.8" fill="#202959"/>
          <path d="M-12 6 Q0 10 13 4 Q6 17 -12 6Z" fill="#3977d4"/>
          <circle cx="${-side*4.8}" cy="-.6" r="2.6" fill="#fff"/>
        </g>
      </g>
      <path fill="#141533" d="${lash}"/>
    </g>`
  }
  return base.replace(closed, eye(-1)).replace(closed, eye(1))
}

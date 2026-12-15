import { duration, contact, pulse, poseAt as steps, guard, stage, svg } from '../04/scene.mjs'
import { n } from '../03/portraits.mjs'
import { figure, wrist, headAnchor } from './figure.mjs'

export {duration, contact}
export function poseAt(t) {
  const pose = steps(t)
  const lift = pulse(t,.55,.84,3.8,4.15)
  const focus = pulse(t,.86,1.1,3.53,3.99)
  const turn = pulse(t,.90,1.56,3.18,4.02)
  const carry = pulse(t,1.01,1.78,2.99,4.16)
  const arm = pulse(t,.94,1.72,2.95,4.18)
  return {...pose, lift, focus, turn, carry, arm}
}

export function frame(t, shot = "full", portrait) {
  const pose = poseAt(t)
  const [x,y] = headAnchor(pose)
  const center = [x+pose.dx,y+pose.dy]
  const box = (w,h) => [n(center[0]-.51*w),n(center[1]-.46*h),w,h].join(' ')
  const view = shot==='face' ? box(512,432) : shot==='close' ? box(864,486) : '-950 -86 2496 1404'
  const drawing = stage(t,pose) + guard(t,pose,wrist(pose)) + figure(pose, portrait)
  return svg('虚空障壁',view,drawing)
}

import { frame as render, poseAt as basePose } from '../05/scene.mjs'
import { face } from './face.mjs'

export { duration, contact } from '../05/scene.mjs'

export function poseAt(t) {
  const pose = basePose(t)
  // 前后发层共享位移。颈部、肩线和取景框沿用原轨迹。
  return { ...pose, headShift: 40 * pose.turn }
}

export function frame(t, shot) {
  return render(t, shot, face, poseAt(t))
}

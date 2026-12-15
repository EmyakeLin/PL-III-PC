import { frame as render } from '../05/scene.mjs'
import { face } from './face.mjs'

export { duration, contact, poseAt } from '../05/scene.mjs'

export function frame(t, shot) {
  return render(t, shot, face)
}

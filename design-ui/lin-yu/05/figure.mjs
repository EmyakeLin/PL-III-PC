import { n } from '../03/portraits.mjs'
import { body, legs, skirt, originalProp, draw, trace, arc, move, group, fill, ramp } from '../04/figure.mjs'
import { face, rest } from './face.mjs'

const white = '#fffefa'
const ink = '#0e1332'

export function headAnchor({load, turn, breath}) {
  return [427 - 48*load-11*rest-10*turn, 150 + 14*load+19*rest+8*turn-breath]
}

function hair({turn,load,wind,breath,lift,focus,headShift=0}, portrait) {
  const [x,y]=headAnchor({turn,load,breath})
  const lead = rest + (1-rest)*turn
  const tilt = 4*rest-1.5*turn+4*load
  const anchor = move(x+headShift,y)+` rotate(${n(tilt)}) translate(-405 -150)`
  const flow = .7*load+.3*lead
  // 面前的发束先被带到耳后。发尾随后扬起，留出侧脸与肩线。
  const locks = draw(flow,(x,y,u,v)=>{
    const wave = ramp(u,500,990)*wind
    return [x+wave*14, y-wave*57-flow*ramp(u,492,861)*(v>395 ? 140-36*load : 80-21*load)]
  })
  const start = ramp(rest,0,.72)
  const fringe = draw(start + (1-start)*ramp(turn,0,.98))
  const back = locks('quill',
    'M419 237 C524 494 745 728 926 500 Q853 553 717 427 C820 492 941 481 982 325 C803 483 638 219 470 70Z',
    'M419 213 C610 323 893 430 1129 254 Q1013 318 835 202 C942 216 1067 189 1143 46 C897 188 639 84 469 50Z') +
    locks('ink',
      'M377 269 C542 488 724 651 926 500 C769 535 757 438 657 340 C836 482 954 437 982 325 C801 476 638 141 494 24 Q387 -3 303 69Z',
      'M409 246 C602 292 881 408 1129 254 C936 298 927 233 785 158 C917 209 1081 166 1143 46 C920 153 712 53 474 18 Q391 12 305 71Z') +
    locks('sky',
      'M572 293 C704 345 711 557 880 512 Q767 566 653 401 L682 417 Q617 306 572 293Z',
      'M582 165 C791 139 871 312 1063 269 Q907 322 762 216 L787 222 Q659 161 582 165Z') +
    fringe('quill',
      'M264 175 C242 267 152 332 145 455 Q207 398 306 369 Q380 340 419 237 L470 70Z',
      'M320 83 C310 102 320 155 337 178 Q353 171 399 170 Q411 144 419 132 L470 70Z') +
    fringe('ink',
      'M239 121 C230 242 121 245 104 403 Q177 358 222 286 C203 330 162 378 161 427 Q256 373 333 301 L415 250 L472 64 Q387 -3 303 69Z',
      'M310 98 C300 110 300 126 275 170 Q300 148 306 131 C312 158 316 178 312 181 Q340 177 396 143 L445 140 L472 64 Q387 32 303 82Z')
  const strand = fringe(ink,
    'M254 160 C270 296 376 290 254 416 C330 295 213 326 254 160Z',
    'M310 132 C282 168 256 188 235 217 C253 177 258 148 310 132Z') +
    locks(ink,
      'M506 195 C506 335 699 333 721 563 C638 368 460 366 506 195Z',
      'M521 173 C608 298 746 220 880 320 C752 262 541 344 521 173Z')
  const head = portrait ? portrait(lift,turn,focus) : face(lift,turn,focus) + strand
  return { back: group(anchor,back), front: group(anchor,head) }
}


// 右臂在躯干的远侧，转身时有一段由裙摆遮住。道具只随手整体平移、旋转。
export function rightHand({carry,wind}) {
  const at=arc(carry)
  return [at(226,442,741),at(652,560,446)-7*carry*wind,at(8,-42,-91)-2*wind*carry]
}

function rightArm(pose) {
  const [x,y,angle]=rightHand(pose)
  const sleeve=draw(pose.carry,(a,b,u,v)=>{
    const distal=ramp(v,385,605)
    return [a+distal*(x-(240+470*pose.carry)),b+distal*(y-(662-197*pose.carry))]
  })
  const silk = sleeve(white,
    'M388 328 Q318 310 298 475 Q237 522 229 596 L204 632 L285 671 L309 618 Q376 579 364 494 Q403 402 388 328Z',
    'M379 338 Q459 293 535 363 Q603 352 659 419 L716 413 L694 503 L640 492 Q581 517 511 447 Q371 439 379 338Z') +
    sleeve('shade',
      'M204 632 Q238 648 299 614 L274 602 Q302 610 328 561 L323 583 Q347 557 364 494 Q376 579 309 618 L285 671Z',
      'M716 413 Q701 458 643 463 L662 448 Q620 471 568 423 L586 452 Q542 440 511 447 Q581 517 640 492 L694 503Z')
  const hand = fill('#fdc8b0','M180 526 L197 565 L212 569 L229 550 L203 526Z') +
    originalProp + fill('#ffe5d5','M186 530 L213 543 L204 568 Q198 579 183 571 L174 566 Q165 558 176 539Z') +
    fill('#e99583','M185 539 L180 551 L180 566 L175 562 L176 547Z')
  return group(move(x,y)+` rotate(${n(angle)}) translate(-193 -550)`,hand) + silk
}


// 左手从裙侧经过腰前。袖口和掌心取同一个腕点，掌根不会随袖子拉长。
export function wrist({arm}) {
  const at = arc(arm)
  return [at(607,305,57),at(650,488,375)]
}

function leftArm(pose) {
  const {arm} = pose
  const at = arc(arm)
  const [x,y] = wrist(pose)
  function curve(a,m,b) {
    const mid=m.match(/\d+/g), end=b.match(/\d+/g)
    let i=0
    return a.replace(/\d+/g,s=>n(at(+s,+mid[i],+end[i++])))
  }
  const contour=curve(
    'M506 326 C462 365 515 441 536 492 Q512 542 561 608 L556 650 L657 658 L646 613 Q693 524 623 463 C615 380 555 306 506 326Z',
    'M512 327 C455 344 521 406 468 448 Q397 417 346 450 L307 437 L300 535 L360 522 Q420 568 530 529 C618 484 609 318 512 327Z',
    'M451 325 C386 311 334 355 279 364 Q178 318 99 341 L57 326 L50 422 L107 415 Q163 477 299 451 C460 460 558 342 451 325Z')
  const shadow=curve(
    'M556 650 L580 603 L576 619 Q622 591 615 532 L630 552 Q631 512 623 463 Q694 530 646 613 Q654 644 657 658Z',
    'M300 535 L332 490 L338 510 Q383 516 431 496 L420 510 Q529 491 579 408 Q585 491 528 530 Q407 575 360 522Z',
    'M50 422 L82 383 L93 402 Q178 448 244 404 L226 422 Q396 414 500 361 Q447 442 299 451 Q195 483 107 415Z')
  const spread = ramp(arm,.37,.92)
  const palm = trace(
    'M16 -11 L14 -33 Q12 -55 7 -73 L2 -84 L-4 -86 Q-7 -94 -12 -96 L-17 -94 L-15 -74 L-23 -88 Q-29 -88 -28 -82 L-26 -54 Q-28 -42 -25 -35 L-33 -50 L-39 -48 L-37 -38 Q-35 -10 -14 3 L13 16Z',
    'M21 -9 L-3 -34 Q-4 -58 -14 -76 L-21 -90 L-27 -92 Q-31 -104 -36 -108 L-42 -106 L-33 -77 L-45 -97 Q-51 -96 -49 -88 L-40 -59 Q-44 -46 -40 -36 L-56 -53 L-63 -52 L-60 -42 Q-47 -10 -19 6 L19 25Z',spread)
  const angle = at(-150,-53,0)
  const hand = group(move(x,y)+` rotate(${n(angle)})`,fill('#ffe5d5',palm)+
    fill('#efa994',trace('M-25 -35 L-21 -27 L-13 -22 L-22 -24Z','M-40 -36 L-30 -30 L-15 -26 L-34 -29Z',spread)))
  return hand + fill(white,contour) + `<clipPath id="sleeve">${fill(white,contour)}</clipPath>
    <g clip-path="url(#sleeve)">${fill('shade',shadow)}</g>`
}

export function figure(pose, portrait) {
  const cloth=skirt(pose)
  const locks=hair(pose, portrait)
  const root=move(pose.dx,pose.dy)
  return group(root,locks.back+rightArm(pose)+cloth.back) + legs(pose) +
    group(root,cloth.top + body(pose) + locks.front + leftArm(pose))
}

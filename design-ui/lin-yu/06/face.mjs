// 同一个头部坐标系中，三列依次是正面、转头中途、侧面。
import { n } from '../03/portraits.mjs'
import { arc, group, move, fill, gleam, ramp, trace } from '../04/figure.mjs'

const ink = '#0e1332'
const skin = '#fff6ed'
const shade = '#f5dbcf'

// 每个控制点经过三张原画，取相同的转头进度。眨眼不影响轮廓。
function contours(at) {
  return (front, middle, side) => {
    const coords = /-?\d+(?:\.\d+)?/g
    const m = middle.match(coords), s = side.match(coords)
    let i = 0
    return front.replace(coords, a => n(at(+a, +m[i], +s[i++])))
  }
}

// 上睑从一条弧线提起，瞳孔通过眼睑开口裁切。
function eye(id, lift, x, y, width, cx, radius, focus) {
  const open = trace('M-26 3 C-9 10 10 10 25 1','M-25 4 C-13 -13 4 -17 22 -7',lift)
  const lid = open + trace(
    ' Q30 -1 33 -4 Q30 2 26 4 C12 13 -9 14 -26 3Z',
    ' Q27 -5 31 -9 Q28 -2 21 -3 C7 -12 -11 -9 -25 4Z',lift)
  const cut = open + trace(' C10 10 -9 10 -26 3Z',' C16 16 -7 17 -25 4Z',lift)
  const glint = width<0 ? 4.6 : -4.6
  const iris = `<clipPath id="${id}"><path d="${cut}"/></clipPath>
    <g clip-path="url(#${id})">
      ${fill('#fff',cut)}
      <g transform="${move(cx,0)}">
        <ellipse rx="${n(radius)}" ry="11.3" fill="url(#eye-tone)"/>
        <ellipse rx="${n(radius*.46)}" ry="6.5" cy="-1.2" fill="#101737"/>
        <circle cx="${glint}" cy="-2.6" r="2.2" fill="white"/>
      </g>
    </g>`
  const brow = fill('#4c405e',trace(
    'M-21 -22 Q0 -33 22 -22 Q1 -29 -21 -22Z',
    'M-21 -15 Q2 -29 24 -26 Q0 -25 -21 -15Z',focus))
  return group(move(x,y)+` scale(${n(width)} 1)`,brow + (lift ? iris : '') + fill('#141635',lid))
}

function features(lift, turn, look, at, path) {
  const nose = path(
    'M405 220 Q404 224 402 227 L408 229 L405 227Z',
    'M334 218 Q333 224 329 227 L337 229 L334 226Z',
    'M259 207 Q259 211 255 214 L266 219 L257 214Z')
  const mouth = path(
    'M395 251 Q405 253 415 251 Q405 256 395 251Z',
    'M333 248 Q343 249 353 247 Q344 251 333 248Z',
    'M279 231 Q289 230 297 233 Q289 232 279 231Z')
  const line = at(197,196,190)
  // 远眼完全退到脸缘外才停止绘制。两眼的开合量始终相同。
  const far = turn < .84 ? eye('far',lift,at(361,311,210),line,-at(1,.76,.5),3+3*look,12.25,.74*look) : ''
  const near = eye('near',lift,at(449,387,325),line,at(1,1,.83),-3-(3+turn*4)*look,at(12.25,12.25,10),.74*look)
  return `<g id="eyes">${far}${near}</g>
    <g opacity="${n(1-ramp(turn,.64,.94))}">${fill('#debbaa',nose)}</g>${fill('#a65e60',mouth)}`
}

export function face(lift, turn = 0, look = 0) {
  const at = arc(turn)
  const path = contours(at)
  const outline = path(
    'M305 128 Q304 165 307 194 Q309 212 315 224 Q317 229 320 234 Q323 239 326 243 Q329 247 332 250 Q341 259 354 269 C372 282 394 295 405 295 C416 295 438 282 456 269 C485 247 500 226 503 194 L506 106Z',
    'M278 124 Q279 166 282 190 Q284 206 289 220 Q291 225 294 230 Q296 234 299 238 Q302 242 305 246 Q313 256 320 263 C334 277 346 291 359 291 C373 291 404 274 424 258 C445 242 456 218 467 190 L486 103Z',
    'M295 119 Q278 151 281 180 Q282 191 266 209 Q263 213 275 217 Q279 219 278 228 Q277 233 281 238 Q284 241 285 246 C287 258 294 272 306 272 C327 272 371 256 386 242 C397 234 397 216 410 183 L422 99Z')
  const ear = path(
    'M487 193 C514 169 533 187 518 208 Q507 222 481 222Z',
    'M441 187 C477 156 504 175 486 203 Q475 219 436 222Z',
    'M380 179 C413 149 444 167 427 197 Q418 214 381 214Z')
  const inner = path(
    'M500 200 Q514 180 516 197 Q510 194 506 205 Q504 200 500 200Z',
    'M461 197 Q480 167 483 190 Q475 186 471 203 Q468 198 461 197Z',
    'M401 193 Q419 160 423 185 Q415 180 409 198 Q406 193 401 193Z')
  const sideShade = path(
    'M489 162 Q505 224 461 257 Q428 286 405 295 L526 295 L530 172Z',
    'M446 151 Q466 217 422 250 Q395 272 359 291 L502 295 L502 155Z',
    'M386 145 Q411 204 373 235 Q350 253 306 272 L460 293 L460 153Z')
  const bangs = path(
    'M234 175 C219 63 304 0 399 0 C504 0 562 65 566 163 Q537 159 498 189 Q492 163 464 133 Q470 151 485 158 Q443 154 426 120 Q430 142 453 151 Q421 154 404 132 Q411 154 431 167 Q401 164 383 133 Q370 155 329 167 Q343 152 343 141 Q328 159 299 177 C290 207 297 248 331 270 C293 251 257 229 234 175Z',
    'M242 173 C231 66 300 0 396 0 C498 0 560 61 569 154 Q514 151 461 188 Q450 162 436 153 Q439 154 443 155 Q396 154 368 118 Q376 141 402 151 Q366 153 346 129 Q350 150 371 163 Q335 161 321 133 Q305 154 278 164 Q281 159 281 155 Q278 162 274 168 C273 210 260 228 234 239 C246 221 248 193 242 173Z',
    'M239 163 C240 62 300 0 390 0 C496 0 550 52 568 138 Q476 131 400 182 Q389 157 365 144 Q373 151 379 154 Q338 151 303 118 Q313 143 345 155 Q308 154 289 131 Q292 149 309 161 Q286 157 282 139 Q282 152 274 161 Q276 154 274 151 Q270 162 264 174 C253 189 241 195 222 199 C237 188 239 174 239 163Z')
  const cap = path(
    'M234 175 Q226 30 391 6 Q554 5 565 161 C571 196 574 240 603 279 C551 294 504 244 489 197 L430 134 L311 174Z',
    'M246 173 Q224 26 390 6 Q546 4 566 151 C574 189 587 248 618 282 C510 285 461 260 425 197 L402 123 L303 162Z',
    'M239 163 Q236 17 381 6 Q543 3 564 133 C580 183 584 253 644 290 C482 289 442 284 407 194 L351 117 L285 143Z')
  const lock = path(
    'M463 124 C478 146 492 168 497 185 C496 161 489 147 463 124Z',
    'M407 119 C446 162 441 180 464 208 C457 179 456 156 407 119Z',
    'M336 112 C393 159 366 222 431 252 C389 217 409 157 336 112Z')
  // 转身时鬓发晚半拍，远眼从发束后退出。
  const lag = 24*ramp(turn,.46,.68)*(1-ramp(turn,.68,.91))
  const farLock = `M${n(at(339,298,273))} ${n(at(125,124,114))}
    C${n(at(275,282,297)+lag*.66)} ${n(at(197,169,153))} ${n(at(283,289,281)+lag)} ${n(at(262,222,185))}
    ${n(at(357,249,250))} ${n(at(292,251,198))}
    ${path('C280 268 262 164 339 125Z','C278 211 253 164 298 124Z','C266 181 275 155 273 114Z')}`
  const rim = path(
    'M257 150 Q261 57 354 16 Q311 41 288 102 L289 83 L269 141 L269 121 L257 173Z',
    'M255 146 Q260 52 350 15 Q308 42 287 100 L288 79 L268 139 L268 120 L255 168Z',
    'M249 143 Q256 49 344 14 Q302 41 281 99 L282 80 L262 138 L263 119 L249 168Z')
  const clip = group(move(at(512,473,405),at(151,144,138))+` rotate(${n(at(0,7,12))}) translate(-531 -210)`,
    fill('#215bff','M476 140 Q494 167 534 187 L517 157 L563 205 L519 217 Q512 196 476 140Z') + fill('#49e3ff','M508 217 L572 197 L530 218Z') + gleam(531,210,.74))
  const crest = group(move(at(0,-5,-12),0),`<path opacity=".57" fill="#343e79" d="M275 126 Q296 73 325 60 L320 72 Q349 45 374 43 Q346 53 333 77 L335 65 L300 107 L303 94Z M364 16 Q423 -9 488 40 Q454 23 412 22 L425 28Z"/>`)
  return `<g id="head" transform="${move(6*turn,8*turn)} rotate(${n(at(-5,-7,-10))} 405 160)">
    <linearGradient id="eye-tone" x1="0" x2="0" y1="0" y2="1">
      <stop stop-color="#131537"/><stop offset=".45" stop-color="#253872"/><stop offset="1" stop-color="#62b6fb"/>
    </linearGradient>
    ${fill(ink,cap)}${fill(shade,ear)}${fill('#dbbab3',inner)}
    <clipPath id="face"><path d="${outline}"/></clipPath>
    ${fill(skin,outline)}
    <g clip-path="url(#face)">
      ${fill(shade,sideShade)}${group(move(1,8),fill(shade,bangs))}
      ${features(lift,turn,look,at,path)}
    </g>
    ${fill('hair',bangs)}${fill(ink,lock)}${fill(ink,farLock)}${crest}${fill('rime',rim)}${clip}
  </g>`
}

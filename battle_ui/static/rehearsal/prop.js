// Keep the artist's group and all of its paint servers intact. Both the
// local server and the offline export read the very same pack asset.
export async function loadProp() {
  const response=await fetch(document.body.dataset.sprite || '/sprites/emyake_lin_yu.svg');
  if (!response.ok) throw new Error('无法载入林羽的原始图层');
  const svg=new DOMParser().parseFromString(await response.text(),'image/svg+xml');
  const group=svg.getElementById('bone_weapon');
  const [x,y]=group.dataset.pivot.split(',').map(Number);
  const root=svg.documentElement;
  root.replaceChildren(root.querySelector('defs'),group);
  root.setAttribute('width','1920');
  root.setAttribute('height','1920');
  const image=new Image();
  image.src='data:image/svg+xml;charset=utf-8,'+encodeURIComponent(new XMLSerializer().serializeToString(root));
  await image.decode();
  // Grip centre relative to the attachment pivot, in source coordinates.
  return {image,x:x+1,y:y+3.25};
}

// Only a similarity transform is allowed, even under foreshortening.
export function propTransform({x,y},hand,tip) {
  const dx=tip.x-hand.x, dy=tip.y-hand.y;
  const sx=154-x, sy=57.4-y;
  const scale=Math.max(hand.scale*.34,Math.hypot(dx,dy))/Math.hypot(sx,sy);
  return {angle:Math.atan2(dy,dx)-Math.atan2(sy,sx),scale};
}

export function placeProp(c,prop,hand,tip) {
  const {angle,scale}=propTransform(prop,hand,tip);
  c.save();
  c.translate(hand.x,hand.y);
  c.rotate(angle);
  c.scale(scale,scale);
  c.drawImage(prop.image,-prop.x,-prop.y,160,160);
  c.restore();
}

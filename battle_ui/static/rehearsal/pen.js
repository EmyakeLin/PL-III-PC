// Layout units are independent of the output resolution. A pen draws into
// the current coordinate system, including nested joints and camera rolls.
export function pen(c) {
  c.lineCap = c.lineJoin = 'round';
  function path(d,fill,stroke,width=1.8) {
    const shape=typeof d==='string' ? new Path2D(d) : d;
    if (fill) {c.fillStyle=fill;c.fill(shape);}
    if (stroke) {c.strokeStyle=stroke;c.lineWidth=width;c.stroke(shape);}
    return shape;
  }
  function line(d,color,width=1.5) {return path(d,null,color,width);}
  function round(x,y,w,h,fill,angle=0) {
    c.beginPath();
    c.ellipse(x,y,w,h,angle,0,Math.PI*2);
    c.fillStyle=fill;
    c.fill();
  }
  function gradient(g,colors) {
    colors.forEach((entry,i)=>{
      const [stop,color]=Array.isArray(entry)?entry:[i/(colors.length-1),entry];
      g.addColorStop(stop,color);
    });
    return g;
  }
  const wash=(x,y,u,v,...colors)=>gradient(c.createLinearGradient(x,y,u,v),colors);
  const glow=(x,y,r,...colors)=>gradient(c.createRadialGradient(x,y,0,x,y,r),colors);
  function star(x,y,r,color,aspect=.36) {
    c.save();
    c.translate(x,y);c.scale(r*aspect,r);
    path('M0 -1 Q.054 -.09 1 0 Q.054 .09 0 1 Q-.054 .09 -1 0 Q-.054 -.09 0 -1',color);
    c.restore();
  }
  return {c,path,line,round,wash,glow,star};
}

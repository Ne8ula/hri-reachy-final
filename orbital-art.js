/* The globe uses an equirectangular painted surface and an orthographic sphere.
   Longitude advances during a scan. Lighting and the ring stay in world space. */
const orbitalArt = (() => {
  const tau = Math.PI * 2;
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  // Sample continuous 3D noise on a sphere, so the painted map joins at both poles and seam.
  function lattice(x,y,z){
    let h=Math.imul(x,374761393)+Math.imul(y,668265263)+Math.imul(z,69069);
    h=Math.imul(h^(h>>>13),1274126177);
    return ((h^(h>>>16))>>>0)/4294967296;
  }
  function noise(x,y,z){
    const ix=Math.floor(x),iy=Math.floor(y),iz=Math.floor(z);
    const fade=t=>t*t*(3-2*t), mix=(a,b,t)=>a+(b-a)*t;
    const fx=fade(x-ix),fy=fade(y-iy),fz=fade(z-iz);
    const layer=k=>mix(mix(lattice(ix,iy,k),lattice(ix+1,iy,k),fx),
                       mix(lattice(ix,iy+1,k),lattice(ix+1,iy+1,k),fx),fy);
    return mix(layer(iz),layer(iz+1),fz);
  }
  const terrains=[
    [[73,38,36],[157,66,39],[223,118,66],[248,178,111]],
    [[31,62,68],[54,111,112],[126,177,161],[210,219,175]],
    [[50,45,69],[93,87,119],[157,143,166],[220,202,213]]
  ];
  const surfaces=terrains.map((ramp,index)=>{
    const data=new Uint8ClampedArray(768*384*4);
    for(let y=0;y<384;y++){
      const lat=(y/384-.5)*Math.PI, radius=Math.cos(lat), ny=Math.sin(lat);
      for(let x=0;x<768;x++){
        const lon=x*tau/768;
        const nx=radius*Math.cos(lon),nz=radius*Math.sin(lon);
        const feature=(scale,offset=0)=>noise(nx*scale+index*17+offset,ny*scale-3,nz*scale+5);
        const broad=feature(2.6), hills=feature(7), detail=feature(22), sand=feature(77);
        let v=(broad*.49+hills*.27+detail*.16+sand*.08-.5)*2.1+.52;
        if(index===0)v+=Math.pow(Math.abs(ny),18)*.5;
        if(index===1)v=.38+.21*Math.sin(ny*27+4*broad+2*hills)+.5*(v-.25);
        if(index===2)v+=.28-Math.max(0,1-Math.abs(hills-.5)*13)*.35;
        v=Math.min(2.999,Math.max(0,v*3));
        const band=Math.floor(v),weight=v-band, p=4*(y*768+x);
        for(let c=0;c<3;c++)data[p+c]=ramp[band][c]*(1-weight)+ramp[band+1][c]*weight+(lattice(x,y,index)-.5)*15;
        data[p+3]=255;
      }
    }
    return data;
  });
  const size=172, pixels=[];
  for(let y=0;y<size;y++)for(let x=0;x<size;x++){
    const nx=(x+.5-size/2)/(size/2), ny=(y+.5-size/2)/(size/2), r=nx*nx+ny*ny;
    if(r>=1)continue;
    const nz=Math.sqrt(1-r);
    pixels.push([4*(y*size+x),384+Math.atan2(nx,nz)*768/tau,
      Math.min(383,Math.floor((.5+Math.asin(ny)/Math.PI)*384))*768,
      .38+.67*Math.max(0,.45*nx-.43*ny+.76*nz)+.11*(1-nz)**3]);
  }
  function chart(index,clues){
    const sheet=document.createElement('canvas');
    sheet.width=720;sheet.height=540;
    sheet.className='route-chart';sheet.setAttribute('aria-hidden','true');
    const ink=sheet.getContext('2d');
    ink.scale(2,2);
    const stock=['#141923','#131d23','#1a1a26'][index];
    ink.fillStyle=stock;ink.fillRect(0,0,360,270);
    for(let i=0;i<8500;i++){
      const x=lattice(i,index,1)*360, y=lattice(i,index,2)*270;
      ink.fillStyle=i%67===0?'#f4e5c799':'#e7dac90a';
      ink.fillRect(x,y,i%67===0?1.2:1,.9);
    }
    const routes=[
      'M 348 -12 L 348 104 Q 348 242 237 242 L 192 242 Q 145 242 128 268 L 115 287',
      'M -16 232 L 48 232 Q 91 232 117 248 Q 143 265 178 265 L 231 265 Q 333 265 333 185 L 333 -12',
      'M 325 -12 L 325 59 Q 325 91 345 118 Q 363 143 353 180 Q 335 242 273 242 L 241 242 Q 208 242 193 276'
    ];
    const route=new Path2D(routes[index]);
    ['#ad634e','#e8bc77','#a4bdb2'].forEach((color,i)=>{
      ink.save();ink.translate(-4*i,-2*i);ink.strokeStyle=color;ink.lineWidth=4.5;ink.stroke(route);ink.restore();
    });
    const cx=[172,152,195][index], cy=[156,145,164][index];
    for(const radius of [104,129,159,201,240]){
      ink.strokeStyle='#e4d9b953';ink.lineWidth=.65;
      ink.beginPath();ink.arc(cx,cy,radius,0,tau);ink.stroke();
    }
    ink.strokeStyle='#e3dac9aa';ink.lineWidth=.6;
    ink.beginPath();ink.ellipse(cx,cy,198,54,[-.48,.41,-.68][index],0,tau);ink.stroke();
    // Registration ticks and reticle stay fixed while the sphere turns.
    for(let i=0;i<29;i++){ink.fillStyle='#e9dec694';ink.fillRect(6,45+i*6,i%4===0?7:3,.8);}
    const tx=[281,82,276][index], ty=[59,62,65][index];
    ink.strokeStyle='#ebdab4';ink.lineWidth=.8;ink.beginPath();ink.arc(tx,ty,7,0,tau);
    ink.moveTo(tx-12,ty);ink.lineTo(tx+12,ty);ink.moveTo(tx,ty-12);ink.lineTo(tx,ty+12);ink.stroke();
    for(let i=0;i<4;i++){
      const px=16+i*10;
      ink.beginPath();ink.arc(px,250,3.1,0,tau);
      ink.fillStyle=i<clues?'#ebc895':stock;ink.fill();ink.strokeStyle='#ebc895';ink.stroke();
    }
    return sheet;
  }
  function mount(canvas,index=0,poster=false){
    canvas.width=360;canvas.height=240;
    const ctx=canvas.getContext('2d'), disk=document.createElement('canvas');
    disk.width=disk.height=size;
    const brush=disk.getContext('2d'), img=brush.createImageData(size,size), surface=surfaces[index];
    function ring(front){
      ctx.save();ctx.translate(180,121);ctx.rotate(-.24);
      for(const [radius,width,color] of [[142,5,'#f0d7ac'],[135,2,'#db9673'],[151,1,'#f7e6b4']]){
        ctx.beginPath();ctx.ellipse(0,0,radius,24*radius/142,0,front?0:Math.PI,front?Math.PI:tau);
        ctx.strokeStyle=color;ctx.lineWidth=width;ctx.stroke();
      }ctx.restore();
    }
    function frame(turn){
      for(const [p,u,row,light] of pixels){
        const q=(row+(Math.floor(u+turn*768)%768))*4;
        for(let c=0;c<3;c++)img.data[p+c]=surface[q+c]*light;
        img.data[p+3]=255;
      }
      brush.putImageData(img,0,0);ctx.clearRect(0,0,360,240);
      if(!poster)ring(false);ctx.save();ctx.translate(180,121);ctx.rotate(-.11);
      const r=poster?110:90;ctx.drawImage(disk,-r,-r,2*r,2*r);ctx.restore();if(!poster)ring(true);
    }
    frame(0);
    canvas.spin=()=>{
      if(reduced.matches)return;
      const start=performance.now();
      function tick(now){
        if(!canvas.isConnected)return;
        const t=Math.min(1,(now-start)/840);
        frame(reduced.matches?0:t*t*(3-2*t));
        if(t<1&&!reduced.matches)requestAnimationFrame(tick);
      }
      requestAnimationFrame(tick);
    };
  }
  return {mount,chart};
})();

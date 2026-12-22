/* Coordinates are in master pixels. Footage crops use the browser's CSS pixels. */
(() => {
  const canvas = document.querySelector("canvas")
  const ctx = canvas.getContext("2d", { alpha:false })
  const id = document.documentElement.lang === "id"
  const copy = (a,b) => id ? a:b
  const cues = window.cues[document.documentElement.lang]
  const ink = "#15151b", blue = "#3050fa", gold = "#ffbd0e", paper = "#faf9f6"
  const fresh = "#0a9965", lava="#d34419"
  const frames = {}, stills = {}
  const duration = cues.duration
  const {sin,cos,PI,exp,abs,max,min} = Math
  const mix = (a,b,k) => a+(b-a)*k
  const clamp = v => max(0,min(1,v))
  const u = (time,a,b) => clamp((time-a)/(b-a))
  const soft = gsap.parseEase("power2.inOut")
  const glide = gsap.parseEase("power3.out")
  const whip = gsap.parseEase("power3.inOut")
  const spring = gsap.parseEase("back.out(1.16)")
  const e = (t,a,b,curve=glide) => curve(u(t,a,b))
  const between = (t,a,b,c,d,curve=glide) => mix(c,d,e(t,a,b,curve))
  const step = (start,end,rule=soft) => t => e(t,start,end,rule)
  const rad = PI/180
  const group = (x,y,k,fn,angle=0,opacity=1) => {
    if(opacity<=0 || k<=0) return
    ctx.save()
    ctx.translate(x,y)
    if(angle)ctx.rotate(angle*rad)
    if(k!==1)ctx.scale(k,k)
    ctx.globalAlpha *= clamp(opacity)
    fn()
    ctx.restore()
  }
  const cut = (x,y,w,h,r,fn) => {
    if(w<=0||h<=0)return
    ctx.save()
    ctx.beginPath()
    ctx.roundRect(x,y,w,h,r)
    ctx.clip()
    fn()
    ctx.restore()
  }
  const rect = (x,y,w,h,color,r=0) => {
    if(w<=0||h<=0)return
    ctx.fillStyle=color
    if(r===0)ctx.fillRect(x,y,w,h)
    else {ctx.beginPath();ctx.roundRect(x,y,w,h,r);ctx.fill()}
  }
  const fill = c => rect(0,0,1920,1080,c)
  const circle = (x,y,r,color) => {
    if(r<=0)return
    ctx.fillStyle=color;ctx.beginPath();ctx.arc(x,y,r,0,PI*2);ctx.fill()
  }
  const stroke = (d,color,weight=5) => {
    ctx.lineWidth=weight;ctx.strokeStyle=color;ctx.lineCap="round";ctx.lineJoin="round"
    ctx.stroke(typeof d==="string"?new Path2D(d):d)
  }
  const shape=(d,color)=>{ctx.fillStyle=color;ctx.fill(typeof d==="string"?new Path2D(d):d)}
  const gradient=(x,y,x2,y2,...colors)=>{
    const g=ctx.createLinearGradient(x,y,x2,y2)
    colors.forEach((c,i)=>g.addColorStop(i/(colors.length-1),c))
    return g
  }
  const wash = (a="#fffefb",b="#f3f0ea") => fill(gradient(83,0,1870,960,a,b))
  const shadow = (x,y,w,h,opacity=.13,rgb="31,25,20") => {
    if(w<=0||h<=0||opacity<=0)return
    group(x,y,1,()=>{
      ctx.scale(w,h)
      const g=ctx.createRadialGradient(0,0,0,0,0,1)
      g.addColorStop(0,"rgba("+rgb+","+opacity+")")
      g.addColorStop(.44,"rgba("+rgb+","+opacity*.49+")")
      g.addColorStop(1,"rgba("+rgb+",0)")
      rect(-1,-1,2,2,g)
    })
  }
  const drop=(x,y,w,h,r,c,alpha=.10,blur=70,dy=22)=>{
    ctx.save()
    ctx.shadowColor="rgba(20,23,32,"+alpha+")"
    ctx.shadowBlur=blur;ctx.shadowOffsetY=dy
    rect(x,y,w,h,c,r)
    ctx.restore()
  }
  const font=(size,weight=675,track=-.041,family="Inter")=>{
    ctx.font=weight+" "+size+'px "'+family+'"'
    ctx.fontKerning="normal";ctx.letterSpacing=track*size+"px"
    ctx.textAlign="left";ctx.textBaseline="alphabetic"
  }
  const measure = (text,size,weight,track,family) => {
    font(size,weight,track,family)
    return ctx.measureText(text).width
  }
  const type = (text,x,baseline,size,color=ink,weight=675,align="center",track=-.041,family="Inter") => {
    font(size,weight,track,family);ctx.textAlign=align;ctx.fillStyle=color;ctx.fillText(text,x,baseline)
  }
  const reveal=(text,x,y,size,t,at,{color=ink,weight=675,track=-.041,align="center",span=.48,gap=.021,dist=1.14}={})=>{
    const w=measure(text,size,weight,track)
    const left=x-(align==="center"?w*.5:align==="right"?w:0)
    const end=at+span+gap*text.length
    if(t>=end){type(text,x,y,size,color,weight,align,track);return}
    if(t<at)return
    cut(left-size*.24,y-size*.98,w+size*.54,size*1.27,0,()=>{
      let offset=""
      for(let i=0;i<text.length;i++){
        const letter=text[i]
        const shift=1-e(t,at+gap*i,at+span+gap*i)
        const dx=measure(offset+letter,size,weight,track)-measure(letter,size,weight,track)
        if(letter!==" ")type(letter,left+dx,y+size*dist*shift,size,color,weight,"left",track)
        offset+=letter
      }
    })
  }
  const tap=(t,at)=>1-.145*e(t,at-.092,at+.006,soft)+.145*e(t,at+.006,at+.211,spring)
  const cursor=(x,y,k=1,angle=0)=>{
    group(x,y,k,()=>{
      ctx.save();ctx.shadowColor="#0003";ctx.shadowOffsetY=7;ctx.shadowBlur=10
      const arrow="M-1 3Q-1 -4 5 0L58 40Q62 45 55 46L34 48L20 68Q16 72 14 65Z"
      stroke(arrow,"#fff",9);ctx.restore()
      shape(arrow,ink)
    },angle)
  }
  const check=(x,y,k,t=1,color="#fff",weight=8)=>{
    group(x,y,k,()=>{
      cut(-48,-47,t*96,94,0,()=>stroke("M-33 0L-10 23L35 -23",color,weight))
    })
  }
  const swoop = (x,y,width,p,shade=blue,thickness=13)=>{
    const h=thickness
    cut(x-1,y-4*h,(width+2)*clamp(p),5*h,0,()=>{
      const path=new Path2D()
      path.moveTo(x,y)
      path.bezierCurveTo(x+.29*width,y-h*2.03,x+.61*width,y-h*2.55,x+width,y-h*.88)
      path.quadraticCurveTo(x+width+h*.05,y-h*.72,x+width,y-h*.50)
      path.bezierCurveTo(x+.63*width,y-h*1.38,x+.42*width,y-h*1.38,x,y+h*.68)
      path.closePath()
      shape(path,shade)
    })
  }
  const spark=(x,y,scale,angle=0,shade=gold)=>group(x,y,scale,()=>{
    shape("M-3 -43 Q0 -50 3 -43 C9 -19 19 -9 42 -4 Q51 0 42 4 C19 9 9 19 4 42 Q0 51 -4 42 C-9 19 -19 9 -42 4 Q-51 0 -42 -4 C-19 -9 -9 -19 -3 -43Z",shade)
  },angle)
  const art=document.createElement("canvas");art.width=art.height=1120
  const brush=art.getContext("2d")
  const tara=(x,y,w,mood,time)=>{
    if(w<=0)return
    brush.clearRect(0,0,1120,1120)
    Tara.drawTara(brush,mood,max(0,time))
    ctx.drawImage(art,x-w/2,y-w/2,w,w)
  }
  const turn=(seq,seconds,x,y,w,angle=0)=>{
    const frameset=frames[seq]
    const i=min(frameset.length-1,max(0,Math.round(seconds*60)))
    group(x,y,1,()=>ctx.drawImage(frameset[i],-w/2,-w/2,w,w),angle)
  }
  const crop=(which,x,y,w,h,dx,dy,dw=w,dh=h)=>{
    if(w<=0||h<=0||dw<=0||dh<=0)return
    ctx.drawImage(stills[which],x*2,y*2,w*2,h*2,dx,dy,dw,dh)
  }
  const glyph=(kind,x,y,size,tint=ink,weight=6.45)=>{
    group(x,y,size/100,()=>{
      if(kind==="truck"){
        stroke("M-41 17V-24H12V17H-16M12 -14H29L42 2V17H37M12 17H17M13 0H39",tint,weight)
        for(const x of [-26,27]){
          const p=new Path2D()
          p.arc(x,17,10.6,0,PI*2)
          stroke(p,tint,weight)
        }
      } else if(kind==="page"){
        stroke("M-33 -33H33Q38 -33 38 -28V28Q38 33 33 33H-33Q-38 33 -38 28V-28Q-38 -33 -33 -33ZM-38 -13H38M-22 1H17M-22 16H-6",tint,weight)
        circle(-26,-23,3.7,tint);circle(-14,-23,3.7,tint)
      } else if(kind==="box"){
        stroke("M0 -41L36 -21V20L0 41L-36 20V-21ZM-36 -21L0 0L36 -21M0 41V0M-17 -31L18 -10V6",tint,weight)
      } else if(kind==="code"){
        stroke("M-24 -19L-42 0L-24 19M24 -19L42 0L24 19M10 -35L-10 35",tint,weight)
      } else if(kind==="bug"){
        stroke("M-16 -18L-27 -31M16 -18L27 -31M-23 -5L-36 -13M23 -5L36 -13M-23 9H-39M23 9H39M-23 21L-35 32M23 21L35 32",tint,weight)
        stroke("M-23 -4C-24 -30 24 -30 23 -4V13C23 42 -23 42 -23 13ZM-22 -4H22M0 7V34",tint,weight)
      } else if(kind==="send"){
        stroke("M-38 -5L36 -35L7 39L-6 8ZM-6 8L36 -35",tint,weight)
      } else if(kind==="wrench"){
        shape("M-32 24 Q-43 38 -26 41 Q-21 41 -17 36L11 7Q43 7 39 -25L21 -8L8 -12L5 -25L21 -39Q-12 -44 -15 5Z",tint)
      } else if(kind==="sync"){
        stroke("M-32 -5A32 32 0 0 1 27 -17L31 -13M31 -31V-11H10M32 5A32 32 0 0 1 -27 17L-31 13M-31 31V11H-10",tint,weight)
      }
    })
  }

  const assets = []
  function image(url){
    const im=new Image()
    assets.push(new Promise((ok,fail)=>{
      im.onload=()=>ok()
      im.onerror=()=>fail(new Error("Missing "+url))
      im.src=url
    }))
    return im
  }
  for(const shot of ["orders","lag","lag-empty","lag-send","lag-sent","lag-reply","lag-end","defect","defect-reply","result"]){
    stills[shot]=image("assets/"+document.documentElement.lang+"/"+shot+".png")
  }
  for(const [name,n] of Object.entries({kraft:150,ultra:150,aruna:144,tirta:144})){
    frames[name]=Array.from({length:n},(_,i)=>image("assets/"+name+"/"+String(i+1).padStart(4,"0")+".webp"))
  }
  assets.push(document.fonts.load('670 220px "Inter"'))
  assets.push(document.fonts.load('610 90px "Jakarta"'))
  window.studio={ctx,id,copy,cues,duration,ink,blue,gold,paper,fresh,lava,rad,sin,cos,PI,exp,abs,max,min,
    mix,clamp,u,glide,soft,spring,whip,e,between,step,group,cut,rect,fill,circle,stroke,shape,gradient,wash,
    shadow,drop,font,type,measure,reveal,tap,cursor,check,swoop,spark,tara,turn,crop,glyph}
  window.__hf=window.__hf||{}
  window.__hf.buildReady=window.__hf.buildReady||{}
  window.__hf.buildReady["studio"]=Promise.all(assets)
})()

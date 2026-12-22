/* Render each exposure in exact master coordinates. */
(() => {
  const canvas = document.querySelector("canvas")
  const ctx = canvas.getContext("2d", { alpha:false })
  const id = document.documentElement.lang === "id"
  const copy = (a,b) => id ? a:b
  const cues = window.cues[document.documentElement.lang]
  const ink = "#121219", blue = "#244fee", gold = "#ffbf1d", paper = "#faf9f6"
  const fresh = "#087e54", lava="#df3b2a"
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
    ctx.fontKerning="normal";ctx.letterSpacing=track*size*.54+"px"
    ctx.wordSpacing=(family==="Inter"?.012*size:0)+"px"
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
  const tap=(t,at)=>1-.05*e(t,at-.075,at+.004,soft)+.05*e(t,at+.004,at+.153,spring)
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
  const art=document.createElement("canvas");art.width=art.height=1240
  const brush=art.getContext("2d")
  const tara=(x,y,w,mood,time)=>{
    if(w<=0)return
    brush.clearRect(0,0,1240,1240)
    Tara.drawTara(brush,mood,max(0,time))
    ctx.drawImage(art,x-w/2,y-w/2,w,w)
  }

  const mono=(s,x,y,size,c=ink,weight=500,align="center")=>type(s,x,y,size,c,weight,align,-.039,"Code")
  const panel=(x,y,w,h,r,c,line,width=2)=>{
    rect(x,y,w,h,c,r)
    if(!line)return
    const p=new Path2D()
    p.roundRect(x,y,w,h,r)
    stroke(p,line,width)
  }
  const fade=(opacity,fn)=>{
    if(opacity<=0)return
    ctx.save()
    ctx.globalAlpha*=clamp(opacity)
    fn()
    ctx.restore()
  }
  const arc=(x,y,r,a,b,c,width)=>{
    if(r<=0)return
    const d=new Path2D()
    d.arc(x,y,r,a,b)
    stroke(d,c,width)
  }
  const spot=(x,y,r,color)=>{
    const g=ctx.createRadialGradient(x,y,0,x,y,r)
    g.addColorStop(0,color);g.addColorStop(1,color.slice(0,7)+"00")
    rect(x-r,y-r,2*r,2*r,g)
  }
  const warm=()=>{
    fill(gradient(120,80,1890,920,"#fffefa","#fbfaf7","#f6f5f3"))
    spot(1780,880,1050,"#e5eaff65")
  }
  const dark=()=>{
    fill("#101018")
    spot(1480,430,1010,"#28306b4d")
  }
  const label=(s,x,y,size=44,c=ink,align="center")=>type(s,x,y,size,c,600,align,-.035)
  const icon=(name,x,y,w=100,c=ink,line=7)=>{
    group(x,y,w/100,()=>{
      if(name==="send")stroke("M-30 2L0 -28L30 2M0 -27V34",c,line)
      if(name==="down")stroke("M-25 0L0 22L25 0M0 19V-35M-36 15V33Q-36 38 -31 38H31Q36 38 36 33V15",c,line)
      if(name==="code")stroke("M-25 -22L-46 0L-25 22 M25 -22L46 0L25 22M9 -39L-9 39",c,line)
      if(name==="sheet"){
        stroke("M9 -40H-28Q-34 -40 -34 -34V34Q-34 40 -28 40H28Q34 40 34 34V-15ZM9 -40V-18Q9 -15 13 -15H34M-16 -1H16M-16 16H16M-1 -1V16",c,line)
      }
      if(name==="lock"){
        stroke("M-23 -6V-17A23 23 0 0 1 23 -17V-6M-26 -6H26Q34 -6 34 2V31Q34 39 26 39H-26Q-34 39 -34 31V2Q-34 -6 -26 -6Z",c,line)
        circle(0,16,5.8,c)
      }
      if(name==="tick")stroke("M-30 0L-10 20L31 -21",c,line)
      if(name==="cross")stroke("M-26 -26L26 26M-26 26L26 -26",c,line)
      if(name==="stack"){
        stroke("M-34 -25C-34 -45 34 -45 34 -25S-34 -5 -34 -25V25C-34 45 34 45 34 25V-25M-34 0C-34 20 34 20 34 0",c,line)
      }
      if(name==="doc")stroke("M-14 -31H-29Q-35 -31 -35 -24V33Q-35 39 -29 39H29Q35 39 35 33V-24Q35 -31 29 -31H14 M-14 -22V-34Q-14 -43 -6 -43H6Q14 -43 14 -34V-22Z M-16 -3H16M-16 15H10",c,line)
      if(name==="eye"){
        stroke("M-42 0C-19 -40 19 -40 42 0C19 40 -19 40 -42 0Z",c,line)
        circle(0,0,12,c)
      }
    })
  }
  const brandSymbol=(x,y,w,angle=-12,c=blue)=>{
    group(x,y,w/28,()=>{
      ctx.translate(-16,-16)
      shape("M4 6h24a2 2 0 0 1 2 2v5a3 3 0 0 0 0 6v5a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2v-5a3 3 0 0 0 0-6V8a2 2 0 0 1 2-2Zm0 2v3.5a5 5 0 0 1 0 9V24h7V8Z",c)
    },angle)
  }
  const brand=(x,y,size,c=ink,accent=blue,angle=-12)=>{
    brandSymbol(x+size*.50,y-size*.354,size*.985,angle,accent)
    type("Tara",x+size*1.20,y,size,c,745,"left",-.074)
  }
  const wire=(points,tint,amount=1,width=11)=>{
    const [x,y,x1,y1,x2,y2,a,b]=points
    const point=k=>[
      x*(1-k)**3+3*x1*k*(1-k)**2+3*x2*k*k*(1-k)+a*k**3,
      y*(1-k)**3+3*y1*k*(1-k)**2+3*y2*k*k*(1-k)+b*k**3
    ]
    const d=new Path2D()
    d.moveTo(x,y)
    for(let i=1;i<=42;i++)d.lineTo(...point(clamp(amount)*i/42))
    if(amount>0)stroke(d,tint,width)
    return point
  }
  const tab=(x,y,s,c="#fff",angle=0)=>{
    group(x,y,s,()=>{
      const path = "M-123 -85H123Q138 -85 138 -70V-25A25 25 0 0 0 138 25V70Q138 85 123 85H-123Q-138 85 -138 70V25A25 25 0 0 0 -138 -25V-70Q-138 -85 -123 -85Z"
      ctx.save()
      ctx.shadowColor="#14214823";ctx.shadowBlur=29;ctx.shadowOffsetY=14
      shape(path,c)
      ctx.restore()
      for(let y=-80;y<81;y+=16) rect(-71,y,3.2,9,"#ffffffb8",1.5)
      stroke("M-37 -24H89M-37 0H54M-37 24H16","#ffffffef",8)
    },angle)
  }
  const assets=[document.fonts.load('675 220px "Inter"'),document.fonts.load('500 90px "Code"')]
  window.studio={ctx,id,copy,cues,duration,ink,blue,gold,paper,fresh,lava,rad,sin,cos,PI,exp,abs,max,min,
    mix,clamp,u,glide,soft,spring,whip,e,between,step,group,cut,rect,fill,circle,stroke,shape,gradient,wash,
    shadow,drop,font,type,measure,reveal,tap,cursor,check,swoop,spark,tara,mono,panel,fade,arc,spot,warm,dark,
    label,icon,brandSymbol,brand,wire,tab}
  window.__hf=window.__hf||{}
  window.__hf.buildReady=window.__hf.buildReady||{}
  window.__hf.buildReady.studio=Promise.all(assets)
})()

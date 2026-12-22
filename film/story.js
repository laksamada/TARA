(() => {
  const {ctx,id,copy,cues:b,duration,ink,blue,gold,paper,fresh,lava,rad,sin,cos,PI,exp,abs,max,min,
    mix,clamp,u,glide,soft,spring,whip,e,between,step,group,cut,rect,fill,circle,stroke,shape,gradient,wash,
    shadow,drop,font,type,measure,reveal,tap,cursor,check,swoop,spark,tara,turn,crop,glyph}=window.studio
  const cream="#fcfbf7", night="#11121a"
  const line=copy("Kok masih yang lama, ya?","Why hasn't the status changed?")
  const orderClick=b.tell-.12
  const press=b.send
  const blink=(t,start,end)=>u(t,start,start+.045)*(1-u(t,end-.045,end))
  const fly=(t,start,end)=>e(t,start,end,soft)
  function opening(t) {
    wash("#fffefb","#eeeef8")
    const go=fly(t,b.orders-.39,b.orders+.11)
    const in1=e(t,-.025,.71)
    const in2=e(t,.254,1.01,spring)
    const push=u(t,.32,b.orders)
    shadow(1360,912,460*(1-.4*go),48,.16*(1-go))
    shadow(1582,900,244,36,.095*in2)
    const head=copy("2 paket","2 orders")
    const detail=copy("dikirim.","shipped.")
    group(0,-965*go,1,()=>{
      const x=113+17*push
      group(x,0,1,()=>{
        group(0,0,1,()=>{
          const settle=e(t,-.106,.332,spring)
          group(66,438,.86+.14*settle,()=>{
            type("2",-69,72,218,ink,690,"left")
          })
        })
        reveal(head.slice(2),165,510,204,t,-.365,{align:"left",weight:660,gap:.03})
        reveal(detail,0,720,198,t,b.shipped-.45,{align:"left",color:blue,weight:670,gap:.022})
      })
    })
    const backX=mix(2080,1570,in2)+29*push
    const backY=mix(-310,359,in2)-34*push
    if(in2>0)turn("ultra",t-.25,backX+870*go,backY-650*go,571+76*push,-4)
    turn("kraft",t, mix(1804,1305,in1)-7*push-327*go, mix(488,639,in1)+210*go,
         mix(1882,785,in1)+23*push+3426*go, -3.5+10*push+47*go)
  }

  function orders(t){
    fill(cream)
    const at=b.orders
    const zoom=fly(t,b.still-.76,b.still-.08)
    const out=fly(t,b.question-.287,b.question+.092)
    const drift=u(t,at,b.question)
    const k=2.16+.052*drift+1.13*zoom
    group(960,539+104*(1-zoom)-1377*out,k,()=>{
      group(0,-215,1,()=>{
        crop("orders",70,16,115,52,-343,-25)
        type(copy("Pesanan saya","My orders"),343,11,30,"#211e19",595,"right",-.039,"Jakarta")
      },0,1-zoom)
      for(let i=0;i<2;i++){
        const enter=e(t,at-.16+i*.11,at+.42+i*.11)
        const y=-141+i*141
        group(0,y+175*(1-enter),1,()=>{
          const side=(1-enter)*(i?138:-138)
          const white=1-e(zoom,0,.52)
          const lx=mix(-343,-172,zoom)+side
          const rx=mix(159,-72,zoom)-side
          group(0,0,1,()=>{
            rect(-343,0,686,1,"#d7d5ce")
            if(i===1)rect(-343,141,686,1,"#d7d5ce")
            crop("orders",178,278.5+i*141,220,139,lx+104,1)
            crop("orders",1185,350+i*141,184,62,rx,72)
            crop("orders",1341,301+i*141,29,48,rx+156,23)
          },0,white)
          crop("orders",74,278.5+i*141,104,139,lx,1)
          group(rx,55+13*zoom,1+.613*zoom,()=>{
            crop("orders",1185,314.5+i*141,155,33,0,-17)
          })
          const hit=e(t,b.still-.17+i*.141,b.still+.18+i*.141)
          if(hit>0)swoop(-22,98,176,hit,blue,3.75)
        },0,enter)
      }
    })
  }

  function question(t) {
    fill(cream)
    const a=b.question
    const away=fly(t,b.hello-.31,b.hello+.08)
    const word=copy("sama?","problem?")
    group(960,540,1+.036*u(t,a,b.hello)+away*1.9,()=>{
      reveal(copy("Masalahnya","Same"),0,-21,193,t,a-.16,{span:.394,weight:660,gap:.012})
      reveal(word,0,176,203,t,a+.025,{weight:680,gap:.021,span:.41})
      const w=measure(word,203,680)
      swoop(-.48*w,222,w*.98,e(t,b.same+.032,b.same+.467),blue,15)
    },away*-7,1-away)
  }

  function logo(x,y,k,gesture,sec,color,at,clock,style="wave"){
    group(x,y,k,()=>{
      const here=at===-1?1:e(clock,at-.17,at+.28,spring)
      const text=measure("Tara",323,720,-.067)
      const left=-(text+410)*.5
      if(gesture)tara(left+194,6,384*here,style,sec)
      reveal("Tara",left+410,113,323,clock,at-.125,{color,weight:720,track:-.067,
                  align:"left",span:.415,gap:.038})
    })
  }

  function hello(t){
    const at=b.hello
    const dt=t-at
    const out=fly(t,b.shop-.31,b.shop+.13)
    wash("#fffefa","#f9f8ff")
    if(dt<.208) {
      const i=max(0,Math.floor((dt+.04)*16))
      const kind=["box","truck","page","wrench"][min(3,i)]
      const shade=[ink,blue,ink,"#ffb000"][min(3,i)]
      group(960,540,.87+(dt+.1)*.88,()=>{
        glyph(kind,0,0,296,shade,7.8)
      },kind==="wrench"?-8:0)
      return
    }
    group(960,540-617*out,1.045+.061*dt+out*.44,()=>{
      logo(0,0,1,true,(dt-.18)*1.32,ink,at+.32,t)
    },0,1-out)
  }

  function shop(t){
    const at=b.shop
    const focus=fly(t,at+.042,orderClick-.16)
    const push=e(t,at-.14,at+.431)
    const panel=fly(t,orderClick-.005,orderClick+.55)
    const expand=fly(t,b.write-1.18,b.write-.219)
    const leave=fly(t,b.write-.74,b.write-.19)
    const mag=mix(mix(1.217+push*.049,2.38,focus),1.637,panel)
    const x=mix(720,427,focus)
    const y=mix(mix(383,481,focus),386,panel)
    fill(cream)
    group(960-288*panel,540+(1-push)*417,mag,()=>{
      group(-x,-y,1,()=>{
        crop("lag",0,0,1440,810,0,0)
        group(0,0,1,()=>{
          rect(0,0,1440,248,cream)
          rect(882,245,558,534,cream)
        },0,e(focus,.04,.46)*(1-e(panel,.61,.96)))
        const button=tap(t,orderClick)
        rect(68,460,723,86,cream)
        group(429,503,button,()=>{
          crop("lag",72,460,715,86,-357,-43)
        })
      })
    })
    const path=fly(t,at+.022,orderClick-.08)
    const mouseX=mix(1644,1196,path),mouseY=mix(1047,592,path)-115*sin(path*PI)
    group(mouseX,mouseY,tap(t,orderClick),()=>cursor(0,0,1.38,-5),0,1-panel)
    if(panel>0){
      rect(0,0,1920,1080,"rgba(25,21,19,"+(.34*panel)+")")
      const drawerK=mix(1.2,4.19,expand)
      const drawerX=1632-672*expand
      rect(1920-576*panel,0,576*panel,1080,cream)
      group(drawerX,540-1357*expand,drawerK,()=>{
        rect(-240,-450,480,900,cream)
        crop("lag-empty",960,0,480,900,-240,-450)
        rect(-210,-89,112,96,cream)
        tara(-160,-37,96,"wave",max(0,t-orderClick-.1))
      },0,e(panel,.9,1,soft))
      if(leave>0)group(0,0,1,()=>wash("#f7f7fc","#fffbf3"),0,e(t,b.write-.818,b.write-.478,soft))
    }
  }

  function compose(t) {
    const start=b.write-.59
    const hit=press
    const typing=e(t,b.write-.085,press-.244,n=>n*.78+.22*soft(n))
    const entered=e(t,start,start+.61,spring)
    const flyaway=fly(t,hit+.01,hit+.49)
    const tag=1-e(t,hit+.04,hit+.336)
    const count=Math.floor(typing*(line.length+.62))
    const fragment=line.slice(0,count)
    const caret=typing<1 || Math.floor((t-hit)*3.5)%2===0
    group(960,542,1,()=>{
      group(0,-185+93*(1-entered),.69*(1-.22*flyaway),()=>{
        logo(0,0,1,true,t-start,ink,-1,t,"wave")
      },0,tag*entered)
      const width=1472+56*typing
      const fieldX=-width/2
      const entryX=fieldX+72
      const baseline=147
      group(0,142*(1-entered),.836+.164*entered,()=>{
        const w=width*(1-.877*flyaway),x=fieldX+width-w
        drop(x,14,w,216,92,"#fff",.082,80,20)
        if(w>240)cut(x+40,28,w-240,185,18,()=>{
          const size=id?76:73
          type(fragment,entryX,baseline,size,ink,530,"left",-.035)
          if(caret){
            const w=measure(fragment,size,530,-.035)
            rect(entryX+w+5,baseline-62,5,78,blue,2.5)
          }
        })
        const send=mix(width/2-114,width/2-96,flyaway)
        group(send,121,tap(t,hit),()=>{
          circle(0,0,76,blue)
          glyph("send",-2,2,82,"white",6.1)
        },0,1-e(t,hit,hit+.114))
        const mouse=fly(t,hit-.42,hit-.083)
        group(send+(1-mouse)*255+21,121+(1-mouse)*246+17,tap(t,hit),()=>cursor(0,0,1.2),0,blink(t,hit-.44,hit+.15))
      },0,entered*(1-flyaway))
    })
    if(flyaway>0){
      const launch=u(t,hit+.046,hit+.596)
      const planeX=1608+818*launch*launch
      const planeY=665-926*launch
      group(planeX,planeY,1+1.8*launch,()=>{
        circle(0,0,76,blue);glyph("send",0,0,82,"#fff")
      },-38*launch,e(t,hit+.034,hit+.095))
    }
  }

  function wire(left,progress,phase,shade,weight){
    const q=new Path2D()
    q.moveTo(-500,0);q.bezierCurveTo(-284,0,-354,phase,-118,phase)
    group(0,0,1,()=>{
      if(!left)ctx.scale(-1,1)
      ctx.setLineDash([483*progress,800])
      stroke(q,shade,weight)
      ctx.setLineDash([])
    })
  }

  function compare(t) {
    const at=b.compare, dt=t-at
    const come=e(t,at-.08,at+.43,spring)
    const go=fly(t,b.first-.554,b.first+.04)
    const elapsed=u(t,at+.02,b.first-.46)
    const look=elapsed*2.5
    group(960,540-835*go,1+.044*elapsed+.33*go,()=>{
      const loc=-30
      for(const left of [true,false]){
        const x=left?-618:618
        const inAt=left?min(b.screen-.26,at+.5):min(b.truck-.25,at+1.055)
        const enter=e(t,inAt-.13,inAt+.32,spring)
        if(!enter)continue
        const flow=u(t,inAt+.123,b.first-.165)
        group(0,loc,1,()=>{
          for(const lane of [-1,0,1]){
            const s=lane*(1+12*sin(flow*PI*3+lane*.86))
            wire(left,e(t,inAt+.112,inAt+.548),s+lane*62,["#6383ff","#ffb013","#ad6cfc"][lane+1],6.4)
          }
          const pulse=clamp((t-inAt-.3)/.69)
          const px=mix(-474,-131,pulse)*(left?1:-1)
          const strength=sin(pulse*PI)
          circle(px,0,15*strength,"#ffb013")
          circle(px,0,8*strength,"#fff")
        })
        group(x,loc,enter,()=>{
          drop(-122,-122,244,244,56,left?ink:blue,.119,49,17)
          glyph(left?"page":"truck",0,1,161,"white",6.0)
          const label=left?copy("Layar","Page"):copy("Catatan kurir","Shipping record")
          type(label,0,211,57,ink,630,"center",-.04)
        })
      }
      tara(0,loc+4,388*come,"thinking",look)
    },0,1-go)
  }
  function product(t,first) {
    const at=first?b.first:b.second
    const name=first?"Aruna":"Tirta"
    const dt=t-at
    const shade=first?"#f17142":"#95a467"
    const color=first?"#fff1e4":"#eef1dd"
    const slide=e(t,at-.184,at+.5)
    const slideOut=fly(t,first?b.delay-.22:b.bug-.366,first?b.delay+.396:b.bug+.188)
    const lift=e(t,at-.158,at+.416)
    const grow=between(t,at-.18,at+.547,1.48,1,spring)
    group(0,-1120*(1-slide),1,()=>{
      wash("#fffefa",color)
      group(960,540,1+.06*dt,()=>{
        const size=first?516:558
        reveal(name,0,166,size,t,at-.21,{color:shade,weight:735,span:.495,gap:.027,track:-.074})
      },0,1-slideOut)
      const x=mix(954,first?432:1494,slideOut)
      const y=534-81*sin(4*dt)*.17
      const w=mix(994,first?861:813,slideOut)*grow
      const yl=mix(934,863,slideOut)
      shadow(x,yl,.40*w,43*lift,.18*lift)
      shadow(x,yl,.212*w,19*lift,.10*lift)
      turn(name.toLowerCase(),dt+.064,x,y+420*(1-lift),w)
    })
    return slideOut
  }

  function firstOrder(t) {
    const start=b.delay
    const entering=product(t,true)
    if(entering<=0)return
    const out=fly(t,b.refresh-.422,b.refresh+.12)
    const cursorX=mix(0,592,e(t,start+.836,b.refresh-.34,soft))
    group(914+208*(1-entering)+1124*out,504,1,()=>{
      type(copy("Halaman","Page"),0,-135,52,"#68594e",560,"left",-.033)
      const text=copy("Belum dikirim","Not shipped")
      reveal(text,-4,-8,134,t,start-.085,{align:"left",weight:675,span:.39,gap:.018})
      const p=e(t,start+.238,start+.95)
      rect(4,127,666*p,7,"#dcd7cd",4)
      rect(4,127,90*p,7,blue,4)
      const appear=e(t,start+.21,start+.635,spring)
      group(93,130,appear,()=>{
        circle(0,0,55,blue)
        glyph("page",0,0,68,"#fff")
      })
      const appear2=e(t,start+.459,start+1.03,spring)
      group(612,130,appear2,()=>{
        circle(0,0,55,ink)
        glyph("truck",0,0,71,"#fff")
      })
      if(p>0)cut(170,61,351,161,0,()=>{
        group(178,130,1,()=>{
          const q=sin(u(t,start+.37,b.refresh)*PI)
          rect(-22+cursorX,0,110,7,gradient(cursorX-23,0,cursorX+92,0,"#fffffe00","#fea735"),3.5)
          circle(88+cursorX,3,11*q,gold)
        })
      })
      const sentence=copy("Sudah dikirim","Shipped")
      group(0,47*(1-appear2),1,()=>type(sentence,667,255,54,ink,585,"right",-.036),0,appear2)
    },0,e(entering,.32,.92)*(1-out))
  }

  function refresh(t) {
    const at=b.refresh
    const turnAt=b.sync
    const open=fly(t,at-.32,at+.15)
    const arrive=fly(t,turnAt-.17,turnAt+.65)
    const leave=fly(t,b.done-.35,b.done+.03)
    const checked=e(t,turnAt+.42,turnAt+.99,spring)
    if(open>0) {
      const posX=mix(2392,960,open)
      group(posX,540,1,()=>{
        rect(-1120,-684,2260,1440,cream,100)
        group(-1478*leave-48,18,1+.015*sin((t-at)*2),()=>{
          group(-442,-166,.872+.128*arrive,()=>{
            circle(0,0,131,mixColor(blue,fresh,arrive))
            group(0,0,1-checked,()=>glyph("sync",0,0,171,"#fff",7),-36+566*e(t,at+.186,turnAt+.695,soft))
            check(0,0,1.87*checked,clamp(checked),"#fff",11.4)
          })
          type(copy("Status pengiriman","Delivery status"),-248,-183,61,"#555355",540,"left",-.037)
          const label=copy("Lampu Aruna","Aruna lamp")
          type(label,-248,-77,98,ink,670,"left")
          group(42,126,1,()=>{
            const ratio=1+.027*(1-cos(PI*arrive))
            group(0,0,ratio,()=>{
              if(id){
                const z=3.953
                cut(-757,-123,1516,225,0,()=>{
                  crop("lag",71,306,288,65,-144*z,-32*z-258*arrive,288*z,65*z)
                  crop("lag-end",71,306,350,65,-175*z,-32*z+258*(1-arrive),350*z,65*z)
                })
              } else {
                cut(-757,-141,1516,237,0,()=>{
                  type("Not shipped",0,45-256*arrive,179,ink)
                  type("In transit",0,45+256*(1-arrive),179,ink)
                })
              }
              swoop(id?-651:-351,137,id?1350:703,e(t,turnAt+.45,turnAt+1.024),fresh,14)
            })
          })
        },0,1-leave)
      })
    }
  }
  function mixColor(a,c,q){
    const out=[]
    for(let j=1;j<6;j+=2){
      out.push(Math.round(mix(parseInt(a.slice(j,j+2),16),parseInt(c.slice(j,j+2),16),clamp(q))))
    }
    return "rgb("+out.join(",")+")"
  }

  function proof(t) {
    const at=b.done
    const finish=b.close
    const arrive=fly(t,at-.196,at+.306)
    const leave=fly(t,finish-.35,finish+.018)
    const flip=fly(t,b.second-.48,b.second-.01)
    group(960+1692*(1-arrive)-1741*leave,540,1,()=>{
      const px=3.3
      group(0,0,px,()=>{
        crop("lag-end",64,298,367,219,-183,-112)
        const draw=e(t,at+.34,at+.86)
        swoop(-138,103,180,draw,fresh,2.4)
        const ok=e(t,at+.285,at+.68,spring)
        circle(143,56,21*ok,fresh)
        check(143,56,.32*ok,e(t,at+.42,at+.673))
      })
    },0,arrive*(1-leave))
    if(leave>0) {
      group(960,540,1+.063*(1-flip),()=>{
        const word=copy("Selesai","Resolved")
        const width=measure(word,190,690,-.057)
        const base=-(width+539)/2
        tara(base+225,0,447,"success",(t-finish+.129)*1.16)
        reveal(word,base+517,57,190,t,finish-.1,{color:ink,weight:690,track:-.057,align:"left",gap:.03,span:.399})
        const done=e(t,finish+.096,finish+.37,spring)
        circle(base+width+572,31,27*done,fresh)
      },-5*flip,e(t,finish-.137,finish+.086)*(1-flip))
    }
  }

  function secondOrder(t) {
    const enter=product(t,false)
    if(enter<=0)return
    const fault=b.fault
    const isBug=blink(t,fault-.096,fault+.107)
    const move=fly(t,b.handoff-.386,b.handoff+.077)
    const amp=sin((t-fault)*157)
    const flick=sin(t*714)
    const label=copy("Belum dikirim","Not shipped")
    const width=measure(label,131,675)
    group(145-670*(1-enter),524,1,()=>{
      const good=e(t,b.bug-.05,b.bug+.38,spring)
      group(0,-124,good,()=>{
        circle(46,0,48,fresh)
        check(46,0,.64,good)
        type(copy("Sudah dikirim","Shipped"),126,23,71,"#325a43",618,"left",-.035)
      })
      const appear=1-e(t,b.bug+.311,b.bug+.682)
      group(0,0,1,()=>{
        type(copy("Di layar","On screen"),0,31,56,"#555847",560,"left",-.032)
        if(isBug>0){
          for(let i=0;i<12;i++){
            const offset=isBug*(i%2===0?9:-9)*sin(i*1.87+flick)
            cut(-72,63+i*12,1122,12.5,0,()=>{
              type(label,offset-6+amp*7,173,131,i%2===0?blue:lava,675,"left")
              type(label,offset,173,131,ink,675,"left")
            })
          }
        }else{
          type(label,0,173,131,ink,675,"left")
        }
        swoop(0,239,width,e(t,fault-.05,fault+.286),lava,13)
      },0,1-appear)
      const defect=e(t,fault-.111,fault+.314,spring)
      const bugX=mix(width+159,980-145,move)
      const bugY=mix(121,16,move)
      group(bugX,bugY,defect*(1+13*move),()=>{
        circle(0,0,99,night)
        if(move<.48)glyph("bug",0,0,125*(1-clamp(move*2.12)),gold,6.1)
      },defect*17+76*move+9*sin(14*(t-fault))*defect)
    },0,enter)
  }

  function issue(t) {
    const at=b.handoff
    const dropAt=min(b.mark-.836,b.team-.149)
    const fillIn=e(t,at-.16,at+.452)
    const send=fly(t,dropAt-.372,dropAt+.358)
    const finish=fly(t,b.mark-.41,b.mark)
    fill(night)
    const k=1+.032*u(t,at,b.mark)
    const scale=between(t,at-.26,at+.401,.63,1,spring)
    const rise=sin(send*PI)
    const centerX=mix(931,1350,send)
    const centerY=mix(524,493,send)-123*rise
    const recede=1-e(t,dropAt-.18,dropAt+.342,soft)
    const folder=e(t,dropAt-.273,dropAt+.246,spring)
    const cx=mix(1370,960,e(t,dropAt+.051,dropAt+.5,soft))
    if(folder>0) {
      group(cx,493,folder*.95*(1-.218*finish),()=>{
        drop(-166,-166,332,332,71,blue,.35,103,24)
        glyph("code",0,0,221,"#fff",7.4)
        const label=copy("Tim pengembang","Developers")
        reveal(label,0,313,91,t,dropAt+.03,{color:"#fff",weight:635,gap:.013,span:.402})
      },0,1-finish)
    }
    if(recede>0)group(centerX,centerY,scale*k*recede,()=>{
      // A perforated issue slip becomes a physical hand-off.
      const x=-646,y=-271
      drop(x,y,1292,542,40,cream,.294,92,34)
      rect(x,y,318,542,blue,40)
      rect(x+192,y,134,542,blue)
      for(const sign of [-1,1])circle(-320,271*sign,30,night)
      for(let j=-225;j<230;j+=28)rect(-323,j,6,14,"#b7bcd5",3)
      glyph("bug",-482,-27,201,"#fff",6.1)
      type(copy("Pesanan","Order"),-482,140,46,"white",615,"center",-.026)
      const title="Tirta"
      type(title,-249,-113,119,ink,720,"left",-.059)
      const strips=[
        [copy("Diharapkan","Expected"),copy("Dalam perjalanan","In transit"),fresh],
        [copy("Terlihat","Actual"),copy("Belum dikirim","Not shipped"),lava],
      ]
      rect(-244,-62,806,2,"#d3d2d2")
      for(let j=0;j<2;j++){
        const r=strips[j]
        const y=16+j*123
        const shown=e(t,at+.128+j*.254,at+.561+j*.254)
        group(0,45*(1-shown),1,()=>{
          type(r[0],-243,y+23,43,"#5d5e64",530,"left",-.031)
          type(r[1],562,y+23,55,r[2],650,"right",-.032)
        },0,shown)
      }
    },-9*(1-fillIn)-1.9+21*send,fillIn)
  }

  function signoff(t) {
    const at=b.mark
    const dt=t-at
    fill(night)
    const fit=e(t,at-.046,at+.605)
    group(960,532,1.198+.315*(1-fit)+.025*u(t,at,duration),()=>{
      logo(0,0,1,true,(dt+.045)*.84,"white",at+.02,t,"signoff")
      const i=e(t,at+.97,at+1.183,spring)
      const o=e(t,at+1.28,at+1.562,soft)
      spark(488,-156,.68*i*(1-o),27*o)
      spark(538,-100,.36*i*(1-o),37*o)
    })
  }

  function paint(time) {
    const t=min(duration,max(time,0))
    ctx.save()
    ctx.setTransform(1,0,0,1,0,0)
    ctx.imageSmoothingEnabled = true
    ctx.imageSmoothingQuality = "high"
    if(t<b.orders-.061)opening(t)
    else if(t<b.question-.119)orders(t)
    else if(t<b.hello-.03)question(t)
    else if(t<b.shop-.066)hello(t)
    else if(t<b.compare-.09){
      if(t<b.write-.19)shop(t)
      else wash("#f7f7fc","#fffbf3")
      if(t>=b.write-.59)compose(t)
    }else if(t<b.first-.077) {
      wash("#f7f7fc","#fffbf3")
      compare(t)
    }else if(t<b.done+.374){
      if(t<b.refresh+.151){
        wash("#fffefa","#fff1e4")
        firstOrder(t)
      } else fill(cream)
      if(t>=b.refresh-.32)refresh(t)
      if(t>=b.done-.134)proof(t)
    }else if(t<b.second-.087) {
      fill(cream)
      proof(t)
    }else if(t<b.handoff+.014) {
      fill(cream)
      secondOrder(t)
    }else if(t<b.mark-.051)issue(t)
    else signoff(t)
    ctx.restore()
  }
  const shutter=document.createElement("canvas")
  shutter.width=1920;shutter.height=1080
  const accum=shutter.getContext("2d",{alpha:false})
  const fast=[
    [0,.55],[b.orders-.376,b.orders-.065],[b.still-.65,b.still-.19],
    [b.question-.262,b.question-.124],[b.hello-.265,b.hello-.04],
    [b.shop-.267,b.shop-.067],[b.shop+.1,orderClick-.29],
    [orderClick+.03,orderClick+.46],[b.write-1.099,b.write-.44],
    [press+.06,press+.425],[b.first-.5,b.first-.08],
    [b.delay-.11,b.delay+.31],[b.refresh-.295,b.refresh+.127],
    [b.sync-.047,b.sync+.611],[b.done-.277,b.done+.23],
    [b.close-.28,b.close-.046],[b.bug-.31,b.bug+.113],
    [b.handoff-.335,b.handoff-.065],[b.team-.493,b.team+.235],
  ]
  let last=-1
  function frame(t) {
    if(abs(t-last)<.000001)return
    last=t
    const movement=fast.find(([a,end])=>t>a&&t<end)
    if(!movement){paint(t);return}
    const halfWidth=.00235*sin(PI*u(t,...movement))
    for(let i=0;i<5;i++){
      paint(t+halfWidth*(i-2)/2)
      accum.globalAlpha=1/(i+1)
      accum.drawImage(ctx.canvas,0,0)
    }
    ctx.drawImage(shutter,0,0)
  }
  window.renderFrame=frame
  window.__timelines=window.__timelines||{}
  window.__hf.buildReady.main=window.__hf.buildReady.studio.then(()=>{
    const playhead={seconds:0}
    const tl=gsap.timeline({paused:true})
    tl.to(playhead,{seconds:duration,duration,ease:"none",onUpdate:()=>frame(playhead.seconds)},0)
    for(const key of ["open","orders","question","hello","shop","write","compare","first","refresh","done","second","bug","handoff","mark"])
      tl.addLabel(key,b[key])
    frame(0)
    window.addEventListener("hf-seek",event=>frame(event.detail.time))
    window.__timelines.main=tl
    window.filmReady=true
  })
})()

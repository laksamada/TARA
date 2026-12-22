/* The spoken cues choose the cut. Every position can also be sampled in reverse. */
(() => {
  const {ctx,id,copy,cues:b,duration,ink,blue,gold,paper,fresh,lava,rad,sin,cos,PI,exp,abs,max,min,
    mix,clamp,u,glide,soft,spring,whip,e,between,step,group,cut,rect,fill,circle,stroke,shape,gradient,wash,
    shadow,drop,font,type,measure,reveal,tap,cursor,check,swoop,spark,tara,mono,panel,fade,arc,spot,warm,dark,
    label,icon,brandSymbol,brand,wire,tab}=window.studio
  const proof=window.proof
  const mint="#50e8b4", white="#ffffff"
  const zoom=(x,y,k,fn)=>group(x,y,k,()=>{ctx.translate(-x,-y);fn()})
  const pull=(t,start,length=.5)=>e(t,start,start+length,whip)
  const palette=["#254ce6","#ef6e37"]
  const softInk="#6a6d7b"

  // Two independently drawn profiles remain visually identifiable after the tickets collapse.
  function face(who,x,y,s){
    group(x,y,s,()=>{
      const short=who===1
      const hair=short?"#282038":"#281733"
      const skin=short?"#c78155":"#f0ae79"
      cut(-70,-70,140,140,70,()=>{
        circle(0,0,70,short?"#ffcd8d":"#acbdff")
        if(!short)shape("M-52 39C-28 23 -66 -55 -3 -55Q39 -59 41 -4Q42 27 56 36L50 54L-48 59Z",hair)
        shape("M-57 82C-52 44 -26 35 -7 34C23 30 53 46 56 83Z",short?"#dd4a28":"#263eac")
        rect(-14,13,28,36,skin,13)
        circle(-31,3,8.5,skin);circle(32,3,8.5,skin)
        rect(-31,-39,62,71,skin,[24,22,29,26])
        if(short){
          for(const [x,y,r] of [[-28,-24,13],[-33,-12,8],[-26,-36,13],[-13,-41,14],[0,-47,13],
            [12,-41,13],[26,-38,11],[31,-27,10],[33,-14,8],[7,-30,9],[-9,-31,9]])circle(x,y,r,hair)
          for(const x of [-14.5,14.5])arc(x,0,10.5,0,2*PI,hair,3)
          stroke("M-4 -1H4",hair,3)
        }else{
          shape("M-36 -5Q-9 -11 6 -32Q16 -9 35 -13L27 -38Q14 -53 -1 -51Q-40 -54 -36 -5Z",hair)
          circle(-33,12,3.4,"#ffe569");circle(33,12,3.4,"#ffe569")
        }
        for(const x of [-14.5,14.5]){
          circle(x,0,3.1,hair)
          stroke("M"+(x-4)+" -13q4 -2 8 0",hair,2.4)
        }
        stroke("M-6 16Q1 22 8 15",hair,3)
        if(!short)stroke("M-19 42Q0 67 19 42","#fff8e6",5)
      })
    })
  }

  function hello(t){
    const push=e(t,-.18,.65,glide), leave=pull(t,b.pair-.43,.58)
    const cat=1.0+.51*(1-push)
    const x=mix(1478,1455,push)+250*leave
    group(0,-845*leave,1,()=>{
      group(-125*(1-push),0,1,()=>{
        brand(142,325,135,ink,blue,-12-(1-push)*21)
        const line=copy("Kok nggak bisa","Why won’t it")
        const bottom=copy("diunduh?","download?")
        reveal(line,135,543,122,t,b.question-.39,{align:"left",weight:642,track:-.045,span:.435,gap:.017})
        reveal(bottom,135,679,122,t,b.question+.004,{align:"left",weight:670,track:-.045,span:.433,gap:.021})
        swoop(141,730,measure(bottom,122,642,-.045)*.87,e(t,b.question+.48,b.question+.87),blue,14)
      })
    })
    shadow(x,947,355*cat,45,.18*(1-leave))
    tara(x+230*(1-push),526+980*leave,898*cat,"wave",t*.92)
  }

  function messages(t){
    const trace=pull(t,b.trace-.33,.61), ending=pull(t,b.one-.54,.54)
    const centerX=1355, centerY=536
    const revealMascot=e(t,b.trace-.17,b.trace+.55,glide)
    const lineStart=b.trace-.005
    const colors=[blue,"#ff8a37"]
    const peek=e(t,b.trace+.14,b.trace+.52)
    const bridge=e(t,b.trace+.23,b.trace+.795,soft)
    for(let i=0;i<2;i++){
      const f=e(t,i?b.second-.175:b.pair-.285,i?b.second+.282:b.pair+.25,glide)
      if(!f)continue
      const side=i?1:-1, y=540+side*158
      const message=i?copy("Unduhannya error terus.","My download keeps failing."):
        copy("Laporannya nggak bisa diunduh.","I can’t download the report.")
      const owner=i?copy("Bayu   /   Operasional","Bayu   /   Operations"):"Naya   /   Marketing"
      const folderX=mix(437,1115,ending)
      const dy=mix(y,540+side*202,trace)
      const folderY=mix(dy,540,ending)
      if(trace>.1){
        const entry=e(t,lineStart+.09*i,lineStart+.52+.061*i)
        const sideY=540+side*47
        fade((1-ending)*entry,()=>{
          const path=wire([480,dy,800,dy,740,sideY,1055,sideY],colors[i],entry,12)
          const p=path(e(t,lineStart+.13*i,lineStart+.55+.08*i))
          circle(p[0],p[1],15,colors[i])
        })
        const tuck=e(t,b.trace-.19,b.trace+.24,glide)
        group(folderX,folderY,1-.69*ending,()=>{
          tab(0,0,.51+.53*tuck,colors[i],side*7.5*tuck+side*ending*37)
        },0,tuck*(1-ending))
        fade(tuck*(1-ending),()=>mono(proof.reports[i],folderX,folderY+154,28,softInk,500))
      }
      group(mix(960,432,trace),dy+80*(1-f),mix(1,.31,trace),()=>{
        drop(-650,-131,1300,262,55,"#fff",.096,60,21)
        face(i,-517,0,1.04)
        label(owner,-387,-32,34,softInk,"left")
        type(message,-390,51,54,ink,605,"left",-.043)
        circle(538,0,61,palette[i])
        icon("send",538,0,74,white,8)
      },0,f*(1-e(t,b.trace-.23,b.trace+.12,soft)))
    }
    group(centerX+230*(1-revealMascot)+160*ending,centerY,1-.46*ending,()=>{
      shadow(0,283,236,31,.13)
      tara(0,-20,594,"thinking",max(0,(t-b.trace+.01)*1.27))
      brand(-144,389,89)
    },0,revealMascot*(1-ending))
    if(bridge&&peek&&t>b.one-.43){
      const m=e(t,b.one-.42,b.one-.056,soft)
      circle(mix(1114,960,m),540,11+17*m,blue)
    }
  }

  const commaPath="M-40 0C-40 -51 38 -54 39 0Q43 69 -28 91L-38 65Q4 51 3 30C-20 33 -40 23 -40 0Z"
  function comma(x,y,h,angle=0,volume=0,color=blue){
    group(x,y,h/130,()=>{
      if(volume>0){
        for(let i=16;i>0;i--){
          group(-.21*i*volume,1.08*i*volume,1,()=>shape(commaPath,gradient(-23,-40,43,65,"#446afd","#0d2598","#192d9e")))
        }
      }
      shape(commaPath,volume>0?gradient(-35,-42,24,87,"#688eff","#224af4","#1743dc"):color)
    },angle)
  }
  function inspect(t){
    const at=b.one-.054
    const codeIn=e(t,at,at+.41,glide)
    const flight=pull(t,b.comma-.57,.59)
    const stay=e(t,b.comma-.20,b.comma+.48,glide)
    const city=pull(t,b.city-.43,.53)
    const x=mix(mix(960,591,codeIn),960,flight)-56*city
    const y=520-102*flight+205*city
    const codeAlpha=codeIn*(1-e(t,b.comma-.48,b.comma-.22,soft))
    fade(codeAlpha,()=>{
      zoom(x,y,1+1.12*flight,()=>{
        mono("writers.py:"+proof.exportLine,960,362,39,softInk,450)
        mono('"',x-29,545,134,ink,600,"right")
        mono('".join(row)',x+30,545,134,ink,600,"left")
      })
    })
    const h=mix(68,521+16*stay,flight)*(1-city)+62*city
    shadow(x-20,853+16*stay,220,32,.129*flight*(1-city))
    comma(x,y,h,-15*sin(flight*PI)-12*sin(stay*PI),flight*(1-city))
    if(city){
      const cityB=e(t,b.bandung-.33,b.bandung+.115,glide)
      group(-170*(1-city),0,1,()=>{
        type("Jakarta",x-29,628,174,ink,640,"right",-.049)
      },0,city)
      group(152*(1-cityB),0,1,()=>{
        type("Bandung",x+69,628,174,ink,640,"left",-.049)
      },0,cityB)
    }
  }


  function row(t){
    const pullback=pull(t,b.cells-.405,.75)
    const separate=pull(t,b.split-.195,.748)
    const repair=pull(t,b.test-.114,.778)
    const snap=e(t,b.test+.44,b.test+.92,spring)
    const alarm=separate*(1-repair)
    const end=pull(t,b.pass-.57,.45)
    const [first,second,third,fourth]=[490,1050,1440,1760]
    const L=136,R=1634
    const offset=74*pullback*(1-alarm)
    const y=mix(628,610,pullback)
    const size=mix(174,70,pullback)
    const kern=-.049
    const A=measure("Jakarta",size,640,kern)
    const B=measure("Bandung",size,640,kern)
    const center=mix(904,first+(A-B)*.5-8,pullback)
    const a=mix(center-29*size/174,first+A*.5,alarm)
    const z=mix(center+69*size/174,second-B*.5,alarm)
    const labelAlpha=e(t,b.cells-.15,b.cells+.4,glide)
    group(offset,0,1,()=>{
      zoom(920,551,1+.41*end,()=>{
        fade(labelAlpha,()=>{
          rect(L,449,R-L,3,"#d3d3d5",1)
          rect(L,689,R-L,3,"#d3d3d5",1)
          fade(.84,()=>{
            for(const x of [840,1248,R]) rect(x,325,3,367,"#d3d3d5",1)
          })
          fade(1-snap*.06,()=>{
            for(const [i,k] of [copy("Kampanye","Campaign"),copy("Kunjungan","Visits"),copy("Pendaftaran","Signups")].entries()){
              label(k,[first,second,third][i],402,42,softInk)
            }
          })
          fade(alarm,()=>{
            rect(R+1,450,233,239,"#ffe6df",0)
            circle(fourth,381,32,lava)
            label("!",fourth,398,46,white)
          })
          fade(snap,()=>rect(L,450,R-L,239,"#e8f6eb",0))
          const amountSize=size-4*pullback
          type("109",mix(second,third,alarm),y,amountSize,ink,615)
          type("42",mix(third,fourth,alarm),y,amountSize,alarm>.7?lava:ink,615)
          const tag=mix(0,-10,alarm)
          group(885,195+tag,1,()=>{
            icon("sheet",-118,0,75,repair>.85?fresh:ink,6)
            mono(repair>.68?"csv-2.2":"csv-2.1",36,18,48,repair>.85?fresh:ink,520)
          })
        })
        type("Jakarta",a,y,size,ink,640,"right",kern)
        type("Bandung",z,y,size,ink,640,"left",kern)
        fade(1-alarm,()=>comma(center,y-5*size/174,62*size/174,0,0,blue))
        const quote=e(t,b.test-.29,b.test+.25,glide)
        if(quote){
          const hop=sin(PI*repair)
          const slide=64*(1-quote)
          group(a-A-27-slide,y-10-49*hop,.9+.1*quote,()=>{
            type('"',0,22,109,blue,740)
          },-37*(1-quote),quote)
          group(z+B+27+slide,y-10-49*hop,.9+.1*quote,()=>{
            type('"',0,22,109,blue,740)
          },37*(1-quote),quote)
        }
        if(labelAlpha){
          const show=e(t,b.split+.305,b.split+.695)*(1-e(t,b.test-.32,b.test+.08))
          fade(show,()=>{
            type(copy("4 kolom","4 columns"),881,857,74,lava,650,"center",-.05)
            swoop(731,890,279,e(t,b.split+.54,b.split+.9),lava,9)
          })
          fade(snap,()=>{
            circle(725,832,36,fresh)
            check(725,832,.56,snap,white,11)
            type(copy("3 kolom","3 columns"),784,857,72,fresh,630,"left",-.05)
          })
        }
      })
    },0,1-end)
  }

  function shield(x,y,k,p=1){
    group(x,y,k,()=>{
      const shapeD="M0 -139Q65 -100 118 -94V-10Q118 100 0 152Q-118 100 -118 -10V-94Q-65 -100 0 -139Z"
      shadow(0,174,137,17,.14)
      group(0,8,1,()=>shape(shapeD,"#143aaa"))
      shape(shapeD,gradient(-97,-98,82,130,"#5481ff","#1545e2"))
      check(0,0,1.45,p,white,13)
    })
  }

  function checks(t){
    const at=b.pass-.39
    const reveal=e(t,at,at+.435,glide)
    const rot=e(t,b.allow-.42,b.allow+.199,whip)
    const send=pull(t,b.release-.41,.7)
    const gone=pull(t,b.next-.58,.43)
    const marks=[.083,.246,.373,.518,.657,.79]
    const progress=marks.filter(k=>t>at+k).length
    const lens=mix(1.05,.95,e(t,at,b.allow-.3,soft))
    if(rot<1){
      group(607,528+122*(1-reveal)-725*rot,lens,()=>{
        label(copy("Uji regresi","Regression tests"),0,-238,57)
        type(String(progress),-74,66,306,progress===6?fresh:ink,665,"right",-.083)
        type("/",-10,39,240,"#c5c6c9",470)
        type("6",72,66,306,ink,665,"left",-.083)
        for(const [i,k] of marks.entries()){
          const start=at+k
          const x=(i-2.5)*117
          const level=e(t,start-.016,start+.25,spring)
          circle(x,231,41,"#e7e8ec")
          if(level>0){
            group(x,231,.87+.13*level,()=>{
              circle(0,0,41,fresh)
              check(0,0,.68,level,white,11)
            },0,level)
          }
        }
      },0,(1-rot)*reveal)
      fade(reveal*(1-rot),()=>{
        shadow(1423,853,270,43,.119)
        tara(1423+370*(1-reveal)+360*rot,516,686,"success",max(0,t-b.pass+.19))
      })
    }
    if(rot>0){
      const wave=sin(send*PI)
      const grant=e(t,b.allow-.31,b.allow+.39)
      const x=960
      const y=467+710*(1-rot)+5*send
      const layer=1-gone
      group(x,y+111*gone,1+.36*gone,()=>{
        for(let i=0;i<2;i++){
          const side=i?1:-1
          const extent=e(t,b.release-.22+.04*i,b.release+.23+.04*i,soft)
          if(extent<=0)continue
          const ripple=e(t,b.release-.06+.045*i,b.release+.47+.05*i,glide)
          const path=wire([side*105,0,side*270,0,side*342,-5,side*500,-5],palette[i],extent,11)
          const point=path(extent)
          circle(...point,14,palette[i])
          group(side*(570+50*(1-ripple)),0,1,()=>{
            face(i,0,0,1.64)
            label(i?"Bayu":"Naya",0,205,53)
            circle(83,71,43,white);circle(83,71,36,fresh)
            check(83,71,.58,ripple,white,11)
          },0,ripple)
        }
        shield(0,-31*(1-send),1.34-.39*send+.09*wave,grant)
        label("csv-2.2",0,252-42*send,66,ink)
        fade(1-send,()=>{
          label(copy("Disetujui","Approved"),0,341,51,fresh)
        })
      },0,rot*layer)
    }
  }

  function sheet(x,y,k,turn,period,shade){
    group(x,y,k,()=>{
      const path="M-230 -238Q-230 -285 -183 -285H90L230 -145V238Q230 285 183 285H-183Q-230 285 -230 238Z"
      ctx.save()
      ctx.shadowColor="#15174126";ctx.shadowBlur=80;ctx.shadowOffsetY=32
      shape(path,shade?gradient(-170,-265,195,271,"#4267fa","#234ae8","#1d37be"):gradient(-189,-284,182,272,"#fff","#fff","#edefef"))
      ctx.restore()
      shape("M90 -285L230 -145H125Q90 -145 90 -180Z",shade?"#99bcff":"#d5daf0")
      mono("CSV",-165,-146,53,shade?"#fff":"#1a2b7a",600,"left")
      type(period,-167,96,192,shade?"#fff":ink,630,"left",-.055)
      for(let i=0;i<3;i++)rect(-163,150+i*27,i===2?190:325,11,shade?"#a8baff":"#c2c7d3",8)
    },turn)
  }

  function freshFile(t){
    const enter=e(t,b.next-.36,b.next+.138)
    const next=pull(t,b.done-.38,.56)
    const display=e(t,b.done-.089,b.done+.25)
    const toForm=pull(t,b.other-.594,.54)
    const trY=540
    group(-2020*toForm,0,1,()=>{
      group(150,0,1,()=>{
        const k=1-next
        if(k>0){
          group((1-enter)*(-148),-286*next,1,()=>{
            type(copy("Laporan","Next week’s"),0,528,132,ink,660,"left",-.061)
            type(copy("berikutnya?","report?"),0,670,132,ink,660,"left",-.061)
          },0,enter*clamp(1-2*next))
        }
        group(0,121*(1-display),1,()=>{
          type("7/7",-15,576,280,ink,660,"left",-.046)
          label(copy("baris cocok","rows matched"),4,706,84,fresh,"left")
        },0,display)
      })
      const x=1395+(1-enter)*730
      shadow(x,trY+363,303,37,.124*enter)
      const peeling=sin(next*PI)
      if(next<=.5)sheet(x+83-138*next,trY+11-24*peeling,1.01+.103*next,11-16*next,"02",true)
      sheet(x-62-470*peeling+110*next,trY-40-196*peeling,.98-.065*next,-9-36*peeling+22*next,"01",false)
      if(next>.5)sheet(x+83-138*next,trY+11-24*peeling,1.01+.103*next,11-16*next,"02",true)
      const checkAt=e(t,b.done+.089,b.done+.44,spring)
      group(1582,762+58*(1-checkAt),1,()=>{
        circle(0,0,111,white);circle(0,0,102,fresh)
        icon("down",0,0,119,white,7.5)
      },0,checkAt)
    })
  }


  function submit(t){
    const land=pull(t,b.other-.594,.54)
    const appear=e(t,b.other-.03,b.click-.023,soft)
    const pressed=tap(t,b.click)
    const wave=pull(t,b.error-.43,.551)
    const first=e(t,b.error-.195,b.error+.29,spring)
    const leave=pull(t,b.saved-.651,.49)
    if(land>0&&wave<1){
      group(2020*(1-land),0,1,()=>{
        group(960,517,1+.038*appear,()=>{
          icon("doc",0,-268,161,blue,6.6)
          type(copy("Formulir internal","Internal request"),0,-82,96,ink,665,"center",-.056)
          drop(-566,47,1132,201,58,white,.09,50,15)
          label(copy("Panduan merek","Brand guidelines"),-501,168,57,ink,"left")
          stroke("M42 138l17 17 17 -17",softInk,5)
          group(348,147,pressed,()=>{
            rect(-175,-71,350,142,blue,33)
            label(copy("Kirim","Submit"),0,20,57,white)
          })
          const moveX=76+307*appear
          const moveY=425-241*appear
          fade(e(t,b.other-.135,b.other+.28),()=>cursor(moveX,moveY,1.24*pressed,-10+13*appear))
        })
      })
    }
    if(wave>0){
      fillError(1363,699,1734*wave)
      if(first){
        group(960,549-541*leave,.93+.07*first-.477*leave,()=>{
          label("HTTP",0,-212,62,"#c2c4d3")
          type("500",-76,174,433,white,645,"center",-.043)
          circle(431,64,105,"#ff5a46")
          type("!",431,121,161,white,690)
        },0,first*(1-leave))
      }
    }
  }

  function fillError(x,y,r){
    ctx.save()
    ctx.beginPath()
    ctx.arc(x,y,r,0,PI*2)
    ctx.clip()
    dark()
    spot(756,514,999,"#3a325525")
    ctx.restore()
  }

  function dbSymbol(x,y,w){
    group(x,y,w/100,()=>icon("stack",0,0,100,"#aebcff",6))
  }

  function receipt(t){
    const a=e(t,b.saved-.373,b.saved+.056)
    const inFile=e(t,b.saved-.38,b.saved+.115)
    const found=e(t,b.stored-.18,b.stored+.24,glide)
    const out=pull(t,b.code-.555,.435)
    const cols=proof.query.match(/(SELECT) (state) (FROM) (submissions)/)
    const shift=137-500*out
    const x=1460+510*(1-inFile)+425*out
    group(shift,593+136*(1-a),1,()=>{
      dbSymbol(45,-323,91)
      label(copy("Basis data","Database"),123,-303,56,"#b7c0ff","left")
      mono(cols[1],0,-110,91,"#9eb8ff",520,"left")
      mono(cols[2],375,-110,91,white,500,"left")
      mono(cols[3],0,9,91,"#9eb8ff",520,"left")
      mono(cols[4],270,9,91,white,500,"left")
      group(0,192+(1-found)*47,1,()=>{
        circle(48,-12,48,mint)
        check(48,-12,.8,found,ink,12)
        mono("SAVED",132,17,82,mint,600,"left")
      },0,found)
    },0,a*(1-out))
    fade(inFile*(1-out),()=>{
      shadow(x,844,290,45,.37,"0,0,0")
      const time=clamp((t-b.saved+.337)/(b.code-b.saved+.125))*2.44
      tara(x,531,655,"thinking",time)
    })
  }
  function code(t){
    const start=b.code-.23
    const slide=e(t,start,start+.448,glide)
    const red=e(t,b.wrong-.646,b.wrong-.147,glide)
    const proper=e(t,b.wrong-.44,b.wrong+.105,glide)
    const lock=pull(t,b.read-.365,.49)
    const exit=pull(t,b.developer-.63,.36)
    const file=proof.file+":"+proof.line
    const [prefix,tail]=proof.source.split('ticket_id')
    const size=82
    const w=word=>measure(word,size,500,-.039,"Code")
    const full=w(proof.source)
    const dx=-full/2
    const hit=dx+w(prefix)
    const bad=w("ticket_id")
    group(960,537+106*(1-slide)-168*lock-800*exit,1-.14*lock,()=>{
      icon("code",dx+35,-188,72,"#abb9ff",6)
      mono(file,dx+102,-172,43,"#cdd3ef",450,"left")
      fade(red,()=>rect(hit-14,-74,bad+28,111,"#6a263b",15))
      mono(prefix,dx,6,size,white,500,"left")
      mono("ticket_id",hit,6,size,red>.4?"#ffadbc":"#fff",500,"left")
      mono(tail,hit+bad,6,size,white,500,"left")
      swoop(hit,75,bad,e(t,b.wrong-.36,b.wrong+.035),"#ff637d",12)
      group(0,178+67*(1-proper),1,()=>{
        dbSymbol(dx+33,-8,74)
        mono("request_id",dx+99,10,64,mint,515,"left")
      },0,proper)
    },0,slide*(1-exit))
    if(lock>0){
      const text=copy("Hanya baca","Read only")
      group(960,797+460*(1-lock)-803*exit,1,()=>{
        const v=measure(text,118,635,-.053)
        icon("lock",-v/2,-36,148,gold,6.5)
        type(text,108,5,118,white,635,"center",-.053)
      },0,lock*(1-exit))
    }
  }

  function task(x,y,k,angle,t){
    const mark=e(t,b.reproduce-.57,b.reproduce+.035,spring)
    const card="M-426 -283H426Q482 -283 482 -227V-43A43 43 0 0 0 482 43V227Q482 283 426 283H-426Q-482 283 -482 227V43A43 43 0 0 0 -482 -43V-227Q-482 -283 -426 -283Z"
    group(x,y,k,()=>{
      ctx.save();ctx.shadowColor="#1e2c6428";ctx.shadowBlur=66;ctx.shadowOffsetY=30
      shape(card,white);ctx.restore()
      ctx.save();ctx.clip(new Path2D(card));rect(-482,-283,115,566,blue)
      group(-418,0,1,()=>mono(proof.issue,0,10,35,white,490),-90)
      ctx.restore()
      for(let i=0;i<21;i++)circle(-367,i*28-280,4.5,"#e4e6f0")
      const title=copy("Konfirmasi gagal","Confirmation failed")
      type(title,-290,-128,65,ink,675,"left",-.045)
      mono(proof.file+":"+proof.line,-286,-31,43,blue,510,"left")
      mono("KeyError: ticket_id",-286,44,43,ink,475,"left")
      group(-284,170,1,()=>{
        icon("tick",24,-13,57,fresh,8)
        label(copy("Bug dapat diulang","Bug reproduced"),80,0,41,fresh,"left")
      },0,mark)
    },angle)
  }

  function handoff(t){
    const start=b.developer-.36
    const land=e(t,start,start+.58,glide)
    const target=e(t,b.send-.125,b.send+.521)
    const sweep=pull(t,b.send-.27,.72)
    const open=e(t,b.open-.31,b.open+.22,spring)
    const exit=pull(t,b.mark-.665,.45)
    const originX=mix(961,643,sweep)
    const move=mix(0,-877,exit)
    group(move,0,1,()=>{
      if(sweep){
        const start=b.send+.064
        const p=e(t,start,start+.432,glide)
        const path=wire([966,524,1128,524,1210,524,1406,524],blue,p,12)
        const dot=path(p)
        circle(...dot,15,blue)
      }
      group(1557+322*(1-target),524,1,()=>{
        panel(-154,-154,308,308,75,ink)
        icon("code",0,0,178,white,7)
        label(copy("Pengembang","Developers"),0,233,51,ink)
      },0,target)
      task(originX,527+900*(1-land)-54*open,1.12-.13*sweep,6*(1-land)-4*sin(sweep*PI),t)
      if(open>0){
        const text=copy("Tiket masih terbuka","Ticket stays open")
        const width=measure(text,60,600,-.035)
        group(649,885+66*(1-open),1,()=>{
          arc(-width/2-27,-20,21,-.5*PI,1.5*PI,"#d57d00",8)
          label(text,26,0,60)
        },0,open)
      }
    },0,1-exit)
    if(exit)circle(960,540,1180*exit,ink)
  }

  function signoff(t){
    fill(ink)
    const at=b.mark-.29
    const art=e(t,at-.07,at+.46)
    const entrance=e(t,at+.088,at+.483)
    const desc=e(t,b.mark+.28,b.mark+.648)
    const x=517+59*(1-art)
    spot(519,469,759,"#2c326954")
    fade(art,()=>{
      shadow(x,862,270,37,.32,"0,0,0")
      tara(x,530+146*(1-art),674,"signoff",max(0,t-at))
    })
    group(878,587,1,()=>{
      group(0,0,1,()=>{
        brandSymbol(126,-93,241,-12+20*(1-entrance),"#738fff")
      },0,entrance)
      reveal("Tara",297,0,265,t,at+.11,{weight:735,color:white,align:"left",span:.49,gap:.036,track:-.064})
      group(3,122+35*(1-desc),1,()=>{
        label("IT Ticket Resolution Engine",0,0,54,"#ececf7","left")
      },0,desc)
    })
  }



  function paint(t) {
    warm()
    if(t<b.one-.053){
      if(t<b.pair+.16)hello(t)
      if(t>b.pair-.29)messages(t)
    }else if(t<b.cells-.4)inspect(t)
    else if(t<b.saved-.17){
      if(t<b.pass-.11)row(t)
      if(t>=b.pass-.39&&t<b.next-.12)checks(t)
      if(t>=b.next-.36&&t<b.other-.12)freshFile(t)
      if(t>=b.other-.7)submit(t)
    }else if(t<b.developer-.27)dark()
    if(t>=b.saved-.37&&t<b.code-.119)receipt(t)
    if(t>=b.code-.23&&t<b.developer-.27)code(t)
    if(t>=b.developer-.51&&t<b.mark-.215){
      const paperSlide=pull(t,b.developer-.51,.24)
      if(t<b.developer-.27)rect(0,1080*(1-paperSlide),1920,1080*paperSlide,paper)
      handoff(t)
    }
    if(t>=b.mark-.22)signoff(t)
    if(t>b.one&&t<b.error-.36)fade(e(t,b.one,b.one+.245)*(1-e(t,b.error-.74,b.error-.36)),()=>brand(78,106,54))
    if(t>=b.error+.15&&t<b.developer-.46)fade(e(t,b.error+.15,b.error+.4)*(1-e(t,b.developer-.78,b.developer-.46)),()=>brand(78,106,54,white,"#8198ff"))
    if(t>b.developer-.26&&t<b.mark-.35)fade(e(t,b.developer-.26,b.developer+.085)*(1-e(t,b.mark-.735,b.mark-.42)),()=>brand(78,106,54))
  }

  const shutter=document.createElement("canvas")
  shutter.width=1920;shutter.height=1080
  const accum=shutter.getContext("2d",{alpha:false})
  let last=-1
  function frame(t) {
    if(abs(t-last)<.000001)return
    last=t
    const beat=[b.pair,b.trace,b.one,b.comma,b.city,b.cells,b.split,b.test,b.pass,b.allow,
      b.release,b.next,b.done,b.other,b.click,b.error,b.saved,b.stored,b.code,b.read,b.developer,b.open,b.mark]
    const swipe=t>b.other-.54&&t<b.other-.13
    const fast=swipe||beat.some(k=>t>k-.39&&t<k+.28)
    if(!fast){paint(t);return}
    const half=swipe?10:1
    for(let i=-half;i<=half;i++){
      paint(t+i*(swipe ? .00024 : .0032))
      accum.globalAlpha=1/(i+half+1)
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
    for(const key of Object.keys(b))if(key!=="duration")tl.addLabel(key,b[key])
    frame(0)
    window.addEventListener("hf-seek",event=>frame(event.detail.time))
    window.__timelines.main=tl
    window.filmReady=true
  })
})()

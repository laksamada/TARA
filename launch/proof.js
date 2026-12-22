// The recorder adds a visible pointer and a labelled view of real local CLI and CSV output.
(() => {
  document.documentElement.style.zoom="1.5"
  // Match the 720 CSS-pixel viewport at this capture magnification, including the sticky navigation.
  document.querySelector(".sidebar").style.height="calc(100dvh / 1.5)"
  document.querySelector(".layout").style.minHeight="calc(100dvh / 1.5)"
  const el=(tag,css,parent=document.body,text="")=>{
    const node=document.createElement(tag)
    node.style.cssText=css
    node.textContent=text
    node.setAttribute("aria-hidden","true")
    parent.appendChild(node)
    return node
  }
  const base="position:fixed;pointer-events:none;left:0;top:0;z-index:9999;zoom:.6666666667;"
  const pos=(x,y)=>"translate("+x+"px,"+y+"px)"
  let previous=[1280,733]
  const cursor=el("div",base+"filter:drop-shadow(1px 3px 3px #13265355);width:34px;height:45px")
  cursor.style.transform=pos(...previous)
  cursor.innerHTML='<svg width="36" height="46" viewBox="0 0 36 46"><path d="M2 2 L32 23 L18.7 25 L25 39 L17.5 42.5 L11 28 L2 37 Z" fill="#10151e" stroke="#fff" stroke-width="2.9" stroke-linejoin="round"/></svg>'
  window.cursorTo=async (x,y)=>{
    const [u,v]=previous
    const length=Math.hypot(u-x,v-y)
    const arc=Math.min(68,length*.14)
    const trace=cursor.animate([{transform:pos(u,v)},{transform:pos((u+x)*.5,(v+y)*.5-arc*.65)},
      {transform:pos(x,y)}],{duration:Math.min(535,200+length*.245),easing:"cubic-bezier(.4,0,.13,1)"})
    await trace.finished
    previous=[x,y]
    cursor.style.transform=pos(x,y)
  }
  window.flash=()=>{
    const node=el("div",base+"width:58px;height:58px;border-radius:100%;background:#2851ff28;border:3px solid #2554f1;z-index:9998")
    const xy=pos(previous[0]-29,previous[1]-29)
    node.animate([{transform:xy+" scale(.23)",opacity:.82},{transform:xy+" scale(1.65)",opacity:0}],
      {duration:430,easing:"ease-out"}).finished.then(()=>node.remove())
  }
  let view
  window.viewTrace=(section,title,lines,footer)=>{
    view=el("div",base+"z-index:10000;width:1920px;height:1080px;background:#111427;color:#fff;display:flex;align-items:center")
    const group=el("section","width:1530px;margin:auto",view)
    el("div","color:#9eb5fc;font:500 30px 'Fira Sans';letter-spacing:.025em",group,section)
    el("div","font:600 63px 'Fira Sans';letter-spacing:-1.7px;margin-top:25px;margin-bottom:55px",group,title)
    for(const line of lines){
      const color=line.startsWith("+")?"#80ebc2":line.startsWith("-")?"#ff9298":"#f9fafb"
      el("div","font:400 35px/1.54 'Fira Code Variable';white-space:pre;min-height:53.9px;color:"+color,group,line)
    }
    el("div","color:#adbffe;border-top:2px solid #343c58;margin-top:54px;padding-top:37px;font:500 31px 'Fira Sans'",group,footer)
    group.animate([{opacity:0,transform:"translateY(24px)"},{opacity:1,transform:"none"}],
      {duration:275,easing:"cubic-bezier(.2,.6,.3,1)"})
  }
  window.closeTrace=async ()=>{
    await view.animate([{opacity:1},{opacity:0}],{duration:153,easing:"ease-out"}).finished
    view.remove()
  }
})()

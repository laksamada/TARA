(()=>{
// Hand-drawn character animation in the owner's 1254-unit illustration space.
const duration = { idle: 0, wave: 2.15, thinking: 2.5, success: 1.9, signoff: 2.65 };
const rad = Math.PI / 180;
const clamp = x => Math.min(1, Math.max(0, x));
const mix = (x,y,t) => x+(y-x)*t;
const ease = x => x*x*(3-2*x);
const smooth = (x,a,b) => ease(clamp((x-a)/(b-a)));
function key(t, ...v) {
  for (let i=2; i<v.length; i+=2) {
    if (t<=v[i]) return mix(v[i-1],v[i+1],smooth(t,v[i-2],v[i]));
  }
  return v.at(-1);
}
function control(mood, time) {
  const t=Math.min(duration[mood],Math.max(0,time));
  const wave = mood==="wave" || mood==="signoff";
  const win = mood==="success";
  const read = mood==="thinking";
  const bye = mood==="signoff";
  const intro = mood==="idle" ? 0 : t;
  const slow = Math.sin(intro*Math.PI*2/(duration[mood]||1));
  const ask=read ? key(t,0,0,.3,1,.62,.91,1.52,.96,2.42,0) : 0;
  const look=read ? key(t,0,0,.22,-1,.74,-.94,.97,.89,1.47,.9,1.7,.14,2.13,0) : 0;
  const jump=win ? Math.max(0,1-((t-.55)/.31)**2):0;
  const cheer=win ? key(t,0,0,.15,-.11,.48,1,.78,.98,.97,.64,1.15,.76,1.81,0):0;
  const raise=wave ? key(t,0,0,.13,-.07,.43,1,.56,.98,1.51,1,1.67,1.04,2.12,0):0;
  const foot=wave ? key(t,0,0,.18,0,.55,1,.76,.86,1.41,.92,1.94,0):0;
  const dip=win ? key(t,0,0,.174,31,.28,0,.8,0,.925,33,1.1,-6,1.27,0) :
    wave ? key(t,0,0,.143,13,.37,-12,.66,0,1.57,0,1.99,7,2.15,0) : 0;
  const arm=wave ? key(t,0,0,.24,.10,.45,-.38,.697,1,.941,-.87,1.198,.55,1.446,-.2,1.644,.02,2.10,0):0;
  const follow=wave ? key(t,0,0,.26,.21,.49,-.38,.752,1,1.00,-.87,1.265,.55,1.49,-.22,1.706,.04,2.14,0):0;
  const ears=wave ? key(t,0,0,.18,-1,.46,.77,.72,-.34,.98,.16,1.52,0,1.88,-.83,2.15,0):
    win ? key(t,0,0,.24,-1,.43,.84,.658,-.4,.906,.51,1.086,-.83,1.37,0) : look*.67;
  const nod=win ? key(t,0,0,.18,5,.55,-7,.88,4,1.33,-3,1.85,0) : 0;
  const blink=(at,length=1)=>smooth(t,at-.068*length,at)*(1-smooth(t,at+.016,at+.112*length));
  const eyes=wave ? blink(.16)+blink(1.806) : read ? blink(.821)+blink(2.031) : win ? blink(.17)+blink(.94) : 0;
  const smileEyes=win ? smooth(t,.28,.375)*(1-smooth(t,.69,.81)):0;
  const wink=bye ? smooth(t,.86,.97)*(1-smooth(t,1.15,1.264)):0;
  return {
    t, ask, look, arm, follow, nod, ears, slow, cheer, raise, foot, dip, jump,
    blink:eyes, smileEyes, wink,
    smile:.73+raise*.25+cheer*.26-ask*.62,
    bodyX:-13*raise+6*look-14*jump,
    swing:wave ? 1.9*arm+1.48*slow : 1.4*slow,
    arc:wave ? key(t,0,0,.15,-17,.485,25,.74,2,1.25,13,1.63,11,2.15,0):
      win ? key(t,0,0,.19,-24,.52,39,.91,-13,1.1,18,1.75,0) : 0,
    spark:wave ? [.37,1.16,1.73] : win ? [.28,.88,1.31] : [],
  };
}

function drawTara(c, mood="idle", seconds=0, scale=1) {
  const q=control(mood,seconds);
  const {ask,look,arm,follow,nod,ears,slow,cheer,raise,foot,dip,jump}=q;
  const path=(d,color)=>{ c.fillStyle=color; c.fill(new Path2D(d)); };
  const line=(d,color,w)=>{ c.strokeStyle=color; c.lineWidth=w; c.stroke(new Path2D(d)); };
  function oval(x,y,a,b,color,angle=0) {
    c.beginPath(); c.ellipse(x,y,a,b,angle*rad,0,Math.PI*2); c.fillStyle=color; c.fill();
  }
  function pivot(x,y,r=0,sx=1,sy=1) {
    c.save(); c.translate(x,y); c.rotate(r*rad); c.scale(sx,sy); c.translate(-x,-y);
  }
  function gradient(x,y,u,v,...colors) {
    const g=c.createLinearGradient(x,y,u,v);
    colors.forEach((color,i)=>g.addColorStop(i/(colors.length-1),color));
    return g;
  }
  function glow(x,y,r,a,b) {
    const g=c.createRadialGradient(x,y,0,x,y,r);
    g.addColorStop(0,a); g.addColorStop(1,b);
    return g;
  }
  const clear="#fefcff", blush="#ff9982", night="#241455";
  const blue=(x,y,r)=>glow(x,y,r,"#739cff","#5069ee");
  const jacket=gradient(465,775,792,972,"#281869","#38228b","#231461");
  const rim=gradient(265,185,518,764,"#934eed","#6c36d3");
  const inner=gradient(222,240,352,679,"#ff5991","#ff465e");
  const face=glow(539,356,491,"#7599ff","#5676ee");
  c.save();
  const size=Math.min(c.canvas.width,c.canvas.height)*scale/1280;
  c.translate(c.canvas.width/2,c.canvas.height/2);
  c.scale(size,size);
  c.translate(-622,-634);
  c.lineCap=c.lineJoin="round";

  function star(x,y,s,r) {
    if (s<.04) return;
    c.save(); c.translate(x,y); c.rotate(r*rad); c.scale(s,s);
    path("M-5 -37 Q0 -50 5 -37 Q13 -13 37 -5 Q50 0 37 5 Q13 13 5 37 Q0 50 -5 37 Q-13 13 -37 5 Q-50 0 -37 -5 Q-13 -13 -5 -37Z","#ffc212");
    c.restore();
  }
  function sparkles(x,y) {
    q.spark.forEach(start=>{
      [[-76,-108,.93,0],[-144,-54,.57,.078],[-91,-22,.41,.142]].forEach(([a,b,k,d])=>{
        const t=clamp((q.t-start-d)/.54);
        const s=key(t,0,0,.31,1,.67,.82,1,0)*k;
        star(x+a*(.59+.41*t),Math.max(62,y+b*(.65+.35*t)-34*t),s,42*t-12);
      });
    });
  }

  function footShape(x,y,angle,up) {
    c.save(); c.translate(x,y); c.rotate(angle*rad);
    path("M-85 -95 C-105 -42 -108 35 -95 78 C-85 112 80 118 92 76 C104 24 102 -42 85 -90 Q39 -150 -85 -95Z",blue(16,-39,180));
    const base=87-22*up;
    oval(-51,base-12,24,30,"#b0baff",-9);
    oval(-1,base-13,25,33,"#b6bfff");
    oval(49,base-10,23,29,"#b4bbff",10);
    oval(0,base+12,94,17+20*up,gradient(-77,base,72,base+27,"#6948c3","#47329e"));
    c.restore();
  }
  // Curved tapered sleeves. Their centre line bends before the wrist changes direction.
  function sleeve(sx,sy,ex,ey,wx,wy,width=68) {
    function normal(ax,ay,bx,by,r) {
      const length=Math.hypot(bx-ax,by-ay)||1;
      return [(ay-by)*r/length,(bx-ax)*r/length];
    }
    const [nx,ny]=normal(sx,sy,ex,ey,width*.94);
    const [px,py]=normal(ex,ey,wx,wy,width*.82);
    const [mx,my]=normal(sx,sy,wx,wy,width*1.13);
    const color=gradient(sx-nx,sy-ny,wx+px,wy+py,"#22c5cc","#35e6de","#24cbc9");
    c.beginPath();
    c.moveTo(sx-nx,sy-ny);
    c.quadraticCurveTo(ex-mx,ey-my,wx-px,wy-py);
    c.lineTo(wx+px,wy+py);
    c.quadraticCurveTo(ex+mx,ey+my,sx+nx,sy+ny);
    c.bezierCurveTo(sx+nx-ny*1.23,sy+ny+nx*1.23,sx-nx-ny*1.23,sy-ny+nx*1.23,sx-nx,sy-ny);
    c.fillStyle=color; c.fill();
  }
  function mitten(x,y,theta,open=1,flip=1,cuff=theta) {
    c.save(); c.translate(x,y); c.rotate(theta*rad); c.scale(open,open*flip);
    // One connected outline. The three rounded lobes share a broad heel.
    path("M-32 -52 C0 -65 32 -77 63 -71 C90 -65 98 -35 77 -19 C116 -22 123 20 94 34 C116 44 108 72 84 75 C47 81 15 68 -36 49 Z",
      blue(83,-61,164));
    c.rotate((cuff-theta)*rad*flip*.67);
    path("M-54 -66 Q-82 0 -56 66 L10 66 Q-11 3 10 -66 Z",gradient(-50,-57,6,70,"#211255","#402782"));
    path("M-31 -66 Q-57 -4 -33 66 L-14 66 Q-36 2 -12 -66 Z",clear);
    c.restore();
  }

  c.save();
  c.translate(q.bodyX,-53*jump);
  pivot(598,1173,0,1+dip*.00056,1-dip*.00076);
  path("M482 921 Q596 860 759 910 L798 1014 Q714 1060 616 1089 Q582 1141 525 1138 L443 1108 Q433 1040 482 921Z",
    gradient(542,953,572,1114,"#627fff","#4356d6"));
  path("M438 1057 L503 971 Q583 1110 704 1009 L735 1051 L621 1088 L579 1127 L544 1070 L523 1131Z","#4456c9");
  footShape(503-10*jump,1092-16*jump,6+6*jump,.04+.16*jump);
  const kick=clamp(.13+.80*foot+.89*jump+.32*cheer);
  c.save(); c.translate(713,983);
  c.rotate(-kick*54*rad);
  path("M-101 -15 C-109 19 -83 119 -45 132 Q50 163 72 107 C104 75 101 16 86 -51Z",blue(-5,7,168));
  c.restore();
  footShape(719+114*kick,1092-68*kick,-6-38*kick,kick);

  pivot(621,960,-3*raise-4*cheer+look*1.7);
  const leftX=348-25*raise-57*cheer+4*slow;
  const leftY=893-34*raise-81*cheer+10*ask;
  sleeve(520,806,400-56*cheer,825-48*cheer,leftX,leftY,69);
  mitten(leftX,leftY,149+12*raise+24*cheer, .95,-1);
  oval(530,807,69,83,jacket,-3);
  path("M561 737 Q630 690 735 705 L777 893 L695 968 L556 965Z","#fff3dc");
  path("M483 724 C509 739 589 692 608 765 C630 821 621 949 604 992 Q600 1009 589 1009 C544 1013 462 1006 435 986 Q428 979 449 921 Q508 854 518 772 Q488 757 483 724Z",jacket);
  path("M681 713 Q743 672 791 696 Q777 747 821 799 C845 844 849 883 852 918 Q798 921 713 986 Q696 997 687 977 Q649 856 649 789 Q648 730 681 713Z",jacket);
  path("M444 949 Q505 973 595 973 L591 989 Q505 989 438 964Z M696 959 C753 942 784 909 849 896 L852 910 Q795 921 703 976Z",clear);
  line("M486 921 L540 896 M724 896 L789 866","#5d3ac2",25);
  oval(587,838,12.5,12.5,clear); oval(585,913,12.5,12.5,clear);
  line("M706 810 L727 828 L759 783",clear,21);
  line("M514 728 Q534 752 583 768 M675 751 Q719 734 743 693",clear,12);
  c.restore();

  c.save();
  c.translate(22*look+10*raise,13*ask-dip*.18+2*slow);
  pivot(605,681,3.8-4.9*raise+5.8*look+nod+q.swing*.34);
  pivot(406,475,3*ears-4*ask,1+.035*ears,1-.021*ears);
  path("M425 270 C361 201 225 218 128 302 C1 409 29 606 120 657 Q156 681 178 728 C221 809 389 813 459 691Z",rim);
  path("M377 376 C279 296 134 306 103 471 C80 585 128 653 185 662 C215 666 208 718 271 736 C352 759 410 666 414 571Z",inner);
  c.restore();
  pivot(813,392,-4.5*ears+3*ask,1-.036*ears,1+.022*ears);
  path("M734 282 C825 104 997 74 1113 161 C1208 230 1223 364 1160 475 C1116 549 1138 599 1067 645 C978 707 842 684 753 575Z",
       gradient(789,141,1067,670,"#994ee7","#6e30da"));
  path("M812 322 C886 163 1058 174 1108 293 C1141 374 1085 407 1080 443 Q1077 456 1082 493 C1098 646 917 660 823 551Z",
       gradient(890,203,1097,519,"#ff578e","#ff4462"));
  c.restore();
  oval(614,689,132,77,"#475bd3");
  path("M323 511 C315 376 392 261 502 222 Q572 192 645 207 C776 187 882 326 898 434 Q917 526 844 595 C797 648 792 706 692 730 Q524 773 394 666 Q330 611 323 511Z",
       face);
  pivot(646,213,6*ears+2*slow);
  path("M645 236 Q668 195 706 209 Q715 197 740 181 C777 155 729 99 667 176 C669 116 612 58 580 92 Q558 115 592 138 Q615 154 621 169 C582 147 531 155 526 188 Q523 201 537 210 C584 195 625 207 645 236Z",
       gradient(549,111,738,223,"#4e2aaf","#251072","#4d2da9"));
  c.restore();

  const dx=19*look-8*ask,dy=19*ask-4*cheer;
  function eye(x,y,side,blink) {
    const shut=clamp(blink+q.smileEyes);
    const h=49*(1-shut);
    c.save(); c.translate(x+dx,y+dy); c.rotate(rad*(side<0?6:-8));
    if (shut<.91) {
      oval(0,0,34-3*shut,h,gradient(-13,-48,14,45,"#21195a","#120c45"));
      if(shut<.75) oval(side===1?-5:2,-h*.51,8.5,8.5*(1-shut),clear);
    }
    if(shut>.51) {
      c.save();c.globalAlpha=clamp((shut-.51)*2.1);
      line("M-31 5 Q-3 -21 31 3",night,11);
      c.restore();
    }
    c.restore();
  }
  const cheekY=5*ask+3*slow;
  oval(385+dx,518+cheekY,43,30,blush,-8);
  oval(817+dx,489+cheekY,46,31,blush,-20);
  
  eye(749,421,1,q.blink+q.wink);
  if(ask>.02) {
    c.save(); c.globalAlpha=ask;
    line("M421 "+(378+dy)+" Q444 "+(375+dy)+" 477 "+(351+dy),night,10);
    line("M716 "+(330+dy)+" Q741 "+(339+dy)+" 774 "+(321+dy),night,10);
    c.restore();
  }
  c.save();
  c.translate(dx*.55,dy*.39);
  if(q.smile>.16) {
    const h=560+77*q.smile;
    const smile="M579 528 Q627 526 685 490 Q705 476 709 511 C715 "+(h-50)+" 689 "+h+" 640 "+h+" C605 "+h+" 577 "+(h-54*q.smile)+" 567 551 Q560 529 579 528Z";
    c.clip(new Path2D(smile));
    path(smile,gradient(620,486,681,621,"#730746","#a10b53"));
    oval(674,h+11,95,85*q.smile,"#ff5b78",-19);
  } else {
    line("M588 542 Q636 578 686 522",night,13);
  }
  c.restore();

  // The wrench turns at the actual curl of the trunk. Its thumb-like tip overlaps the grip.
  const rise = q.arc+7*slow-92*ask+22*cheer;
  const gripX=188+42*ask+11*cheer+8*slow;
  const gripY=383-rise;
  const drift=18*ask-12*cheer+9*slow;
  const lower=gripY+76;
  const anchor=gripX-83;
  path("M"+anchor+" "+lower+" C"+(gripX-24)+" "+(lower+112)+" 258 "+(666+drift)+" 375 "+(674+drift)+" Q505 "+(664+drift)+" 547 541 L468 530 Q302 557 "+(gripX-6)+" "+(gripY+38)+"Z",gradient(231,398,402,686,"#5876e8","#4359cf"));
  c.save(); c.translate(gripX,gripY);
  oval(-7,28,48,42,"#4057cc",11);
  c.rotate((25+9*ask-5*cheer+q.swing+5*arm)*rad);
  path("M-24 32 L-24 -111 C-84 -132 -87 -194 -39 -224 Q-22 -235 -22 -214 L-22 -177 Q1 -160 23 -177 L23 -214 Q24 -232 37 -224 C85 -194 84 -133 24 -111 L24 32 C24 62 -24 62 -24 32Z",
       gradient(-46,-198,25,22,"#ffd300","#ffac00"));
  c.restore();
  const snout="M493 448 C465 532 396 "+(544+drift)+" 321 "+(508+drift)+" C"+(gripX+67)+" "+(gripY+98)+" "+(gripX+37)+" "+(gripY+54)+" "+(gripX+23)+" "+(gripY+16)+" C"+(gripX+10)+" "+(gripY+76)+" "+(gripX-64)+" "+(gripY+56)+" "+(gripX-44)+" "+(gripY+13)+" C"+(gripX-30)+" "+(gripY-13)+" "+(gripX+8)+" "+(gripY+16)+" "+(gripX+37)+" "+(gripY+17)+" C"+(gripX+92)+" "+(gripY+12)+" "+(gripX+81)+" "+(gripY-65)+" "+(gripX+50)+" "+(gripY-49)+" C"+(gripX+23)+" "+(gripY-59)+" "+(gripX+21)+" "+(gripY-90)+" "+(gripX-24)+" "+(gripY-76)+" C"+(gripX-85)+" "+(gripY-58)+" "+(gripX-102)+" "+(gripY+7)+" "+anchor+" "+lower+" C"+(gripX-28)+" "+(lower+174)+" 468 "+(694+drift)+" 547 541 Q571 485 493 448Z";
  path(snout,face);
  const shade=c.createLinearGradient(298,625,472,441);
  shade.addColorStop(0,"#607ff9"); shade.addColorStop(.48,"#6e92ff"); shade.addColorStop(.87,"rgba(110,146,255,0)");
  path(snout,shade);
  eye(450,454,-1,q.blink);
  sparkles(gripX+57,gripY-145);
  c.restore(); c.restore();

  // Elbow leads, with a 55 ms delay to the wrist. The palm remains open to the camera.
  const wx=963+5*raise+54*arm+44*cheer-115*ask;
  const wy=864-273*raise+18*arm-272*cheer-175*ask+3*slow;
  const ex=884+21*raise+35*arm+27*cheer+65*ask;
  const ey=796-89*raise+18*arm-97*cheer+85*ask;
  const theta=34-79*raise+25*follow-74*cheer-143*ask;
  sleeve(808,742,ex,ey,wx,wy,71);
  mitten(wx,wy,theta,1-.055*ask,1,Math.atan2(wy-ey,wx-ex)/rad);
  c.restore(); c.restore(); c.restore();
}

window.Tara={drawTara,duration}
})()

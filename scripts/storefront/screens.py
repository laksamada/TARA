from flow import *
widths=[320,360,375,390,430,580,639,640,641,690,768,820,850,870,900,998,999,1000,1024,1180,1181,1280,1440,1600,1920]
with browser() as (b,p,path):
    get=p.get_by_test_id
    pages=[]
    errors=[]
    def check(name):
        pages.append(name)
        p.evaluate("document.fonts.ready")
        for w in widths:
            h=800 if w<1280 else 920
            p.set_viewport_size({'width':w,'height':h})
            issue=p.evaluate("""()=>{
                const list=[]
                const W=window.innerWidth
                const el=document.documentElement
                if (el.scrollWidth>W) list.push(['document',el.scrollWidth,W])
                for (const el of document.querySelectorAll('a,button,span,p,h1,h2,h3,dd,dt,label,summary,select,li,input,textarea,fieldset,main,.header-inner,.product-copy,.message,.drawer-content,.history')) {
                    const r=el.getBoundingClientRect()
                    if(!r.width||el.classList.contains('skip'))continue
                    if (r.left< -1 || r.right> W+1 || el.scrollWidth>el.clientWidth+1 && el.clientWidth&&el.tagName!='SELECT'&&!el.classList.contains('sr-only'))list.push([el.tagName,el.className,el.innerText.slice(0,30),r.left,r.right,el.scrollWidth,el.clientWidth])
                }
                const controls=[...document.querySelectorAll('.header-inner>a,.header-inner>button,.header-inner>nav>a,.header-inner>nav>button')].map(e=>e.getBoundingClientRect()).filter(r=>r.width)
                for(let i=1;i<controls.length;i++){
                    if(controls[i-1].right>controls[i].left+1)list.push(['header-collision',i])
                }
                return list
            }""")
            if issue:errors.append([name,w,issue])
            if w in [320,390,900,1440]:
                shot(p,"screen-"+name+"-"+str(w),full=name in ('main','product','catalog','orders','order','cart','checkout'))
    check('main')
    go(p,'koleksi')
    check('catalog')
    go(p,'produk/aruna')
    check('product')
    get('add-to-cart').click()
    p.get_by_role('link',name='Lihat keranjang').last.click()
    get('checkout').wait_for()
    check('cart')
    get('checkout').click()
    get('auth-toggle').click()
    check('auth')
    field(p,'name','Ari Kumar')
    field(p,'email','ari@qa.sela.invalid')
    field(p,'password',uuid.uuid4().hex)
    get('auth-submit').click()
    get('checkout-submit').wait_for()
    field(p,'phone','081200000000')
    field(p,'address','Alamat contoh, Bandung')
    check('checkout')
    get('checkout-submit').click()
    get('order-status').wait_for()
    check('order')
    get('order-help').click()
    send(p,'Ini kenapa ya?')
    check('chat')
    p.keyboard.press('Escape')
    go(p,'pesanan')
    p.locator('main li a').first.wait_for()
    check('orders')
    go(p,'akun')
    get('logout').wait_for()
    check('account')
    print('screens',len(pages)*len(widths),'issues',len(errors))
    print(errors[:15])
    (work/'viewport.json').write_text(json.dumps(dict(errors=errors,pages=pages,widths=widths)))
    assert not errors, errors[:5]



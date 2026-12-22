from flow import *
def images(p,state,frames,delay):
    el=p.locator(f'dialog [data-mascot="{state}"]').last
    el.wait_for()
    assert el.evaluate('e=>e.width>0&&e.height>0&&e.tagName==="CANVAS"')
    p.wait_for_timeout(delay)
    box=el.bounding_box()
    shots=[]
    for _ in range(frames):
        shots.append(p.screenshot(clip=box))
        p.wait_for_timeout(28)
    n=len(set(shots))
    print('gesture',state,'sizes',box['width'],box['height'],'unique',n,'out of',frames)
    assert n==1 if state=='idle' else n>1
    assert el.evaluate("el=>el.getContext('2d')!==null")
with browser() as (b,p,path):
    get=p.get_by_test_id
    p.emulate_media(reduced_motion='no-preference')
    p.wait_for_timeout(260)
    print(b.version)
    shot(p,'ready-desktop')
    shot(p,'ready-mobile',390,844)
    shot(p,'ready-tablet',820,1024)
    p.set_viewport_size({'width':1440,'height':900})
    order=checkout(p,'regular',True)
    advance(path,order,qa=True)
    p.reload()
    expect(get('order-status')).to_have_text('Dalam perjalanan')
    get("order-help").click()
    images(p,'wave',11,280)
    shot(p,'ready-wave')
    get('help-input').fill("Tombol di bawah ketutup.")
    get('help-submit').click()
    images(p,'thinking',4,10)
    expect(get('help-status')).to_have_text("Perlu pemeriksaan tim")
    assert not p.locator('[data-mascot="success"]').count()
    expect(get('order-status')).to_have_text('Dalam perjalanan')
    shot(p,'ready-review')
    get('help-new').click()
    p.emulate_media(reduced_motion='reduce')
    images(p,'idle',7,250)
    assert p.locator('[data-mascot]:not([data-mascot=idle])').count()==0
    print('Verified wave and thinking gestures, no false success, and static reduced motion.')



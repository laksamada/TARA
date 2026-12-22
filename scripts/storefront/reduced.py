from storetest import *
with browser() as (b,p,path):
    p.emulate_media(reduced_motion='reduce')
    p.reload()
    p.get_by_test_id("help").click()
    el = p.locator('dialog [data-mascot="idle"]')
    el.wait_for()
    assert el.evaluate('e=>e.width>0&&e.height>0&&e.tagName==="CANVAS"')
    box=el.bounding_box()
    shots=[]
    for _ in range(12):
        shots.append(p.screenshot(clip=box))
        p.wait_for_timeout(60)
    assert p.locator("[data-mascot]:not([data-mascot=idle])").count()==0
    print("Reduced motion intro",len(set(shots)),"unique /",len(shots),"frames")
    assert len(set(shots))==1


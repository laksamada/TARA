from flow import *
with browser() as (_,p,path):
    print('hero markup',p.locator('.hero-photo').evaluate('img=>img.outerHTML'))
    assert p.locator('.hero-photo').evaluate('img=>[img.loading,img.fetchPriority]') == ['eager', 'high']
    print('scripts',p.locator('head script[src]').evaluate_all("els=>els.map(e=>[e.async,e.src])"))
    p.goto(base+'#koleksi')
    p.get_by_test_id('product-aruna').wait_for()
    products = p.locator('.product img')
    assert products.count()==12
    for el in products.all():
        el.scroll_into_view_if_needed()
        el.evaluate("img=>img.decode()")
        assert el.evaluate("img=>img.complete&&img.naturalWidth&&img.naturalWidth===img.naturalHeight")
    print("all 12 product photos decoded as squares")
    assert p.evaluate("performance.getEntriesByType('resource').every(e=>new URL(e.name).origin===location.origin)")
    print("All page assets came from the local application.")



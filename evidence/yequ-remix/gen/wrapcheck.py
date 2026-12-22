import sys, http.server, threading, functools
from playwright.sync_api import sync_playwright
root=sys.argv[1]; slug=sys.argv[2]
H=functools.partial(http.server.SimpleHTTPRequestHandler, directory=root)
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*a): pass
H=functools.partial(Q, directory=root)
s=http.server.ThreadingHTTPServer(('127.0.0.1',0),H); threading.Thread(target=s.serve_forever,daemon=True).start()
port=s.server_address[1]
with sync_playwright() as p:
    b=p.chromium.launch()
    for (w,h) in [(390,844),(360,780),(844,390)]:
        pg=b.new_page(viewport={'width':w,'height':h}, is_mobile=True, has_touch=True)
        pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(f'http://127.0.0.1:{port}') else r.abort())
        pg.goto(f"http://127.0.0.1:{port}/rapstar/{slug}.html"); pg.wait_for_selector('.line')
        res=pg.evaluate('''()=>{const L=[...document.querySelectorAll('.line')];const out=[];
          for(const el of L){const old=el.className;el.className='line cur';const r=el.getBoundingClientRect();
            const ch=el.querySelector('span,*');const lh=parseFloat(getComputedStyle(el).fontSize);
            const tops=new Set([...el.querySelectorAll('*')].filter(e=>!e.children.length).map(e=>Math.round(e.getBoundingClientRect().top)));
            out.push([el.textContent.replace(/\\s/g,''),tops.size]);el.className=old;}
          const h1=document.querySelector('h1').getBoundingClientRect();return {lines:out,h1:h1.height}}''')
        bad=[t for t,n in res['lines'] if n>1]
        print(w,h,'lines',len(res['lines']),'wrapped when current:',bad,'h1 height',res['h1'])
    b.close()
s.shutdown()

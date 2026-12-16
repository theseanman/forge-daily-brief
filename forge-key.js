/* Passcode for the two private feeds (Dec 15 2026). Load this before any other script.
   It adds the passcode saved on this device to every request to forge-sync and
   forge-input, and to nothing else. With no passcode saved it changes nothing.
   If a feed refuses, it shows one bar that opens a passcode box on the same page. */
(function(){
  var K='forge-key', FEEDS=['https://forge-sync.yoseanreid.workers.dev','https://forge-input.yoseanreid.workers.dev'];
  var raw=window.fetch.bind(window), shown=false;
  function get(){ try{ return (localStorage.getItem(K)||'').trim(); }catch(e){ return ''; } }
  function mine(u){ return typeof u==='string' && FEEDS.some(function(f){ return u===f || u.indexOf(f+'/')===0; }); }
  function bar(){
    if(shown || /passcode\.html$/.test(location.pathname)) return; shown=true;
    function add(){
      if(!shown) return;
      var a=document.createElement('button'); a.id='forge-key-bar'; a.type='button'; a.onclick=open;
      a.textContent=get()?'The passcode saved here isn’t right. Tap to fix it.':'Enter your passcode to sync. Nothing on this device is lost.';
      a.setAttribute('style','position:fixed;left:12px;right:12px;width:auto;margin:0;border:0;bottom:calc(12px + env(safe-area-inset-bottom));z-index:2147483000;padding:14px 16px;border-radius:12px;background:#1450c8;color:#fff;font:700 15px/1.35 -apple-system,BlinkMacSystemFont,Segoe UI,Roboto,Helvetica,Arial,sans-serif;letter-spacing:normal;text-transform:none;text-align:center;box-shadow:0 6px 22px rgba(0,0,0,.45);cursor:pointer;');
      document.body.appendChild(a);
    }
    if(document.body) add(); else document.addEventListener('DOMContentLoaded',add);
  }
  function unbar(){ shown=false; var b=document.getElementById('forge-key-bar'); if(b) b.remove(); }

  /* The passcode box opens on top of the page, so nothing typed underneath is lost (Dec 16 2026).
     It sits in a shadow root so page styles and page key handlers can't touch it. */
  var host=null, held=[];
  var CSS=':host{all:initial}*{box-sizing:border-box;margin:0;padding:0;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif}'
    +'.back{position:fixed;inset:0;z-index:2147483001;background:rgba(2,12,32,.72);display:flex;justify-content:center;align-items:flex-start;padding:calc(56px + env(safe-area-inset-top)) 16px 16px;overflow:auto}'
    +'form{width:100%;max-width:440px;background:#0d3572;color:#eef6ff;border:1px solid rgba(122,175,255,.4);border-radius:16px;padding:20px 18px 18px;box-shadow:0 18px 50px rgba(0,0,0,.5)}'
    +'h2{font-size:20px;line-height:1.25}p{font-size:15px;line-height:1.5;margin-top:6px;color:#d5e7fb}'
    +'label{display:block;font-weight:700;font-size:15px;margin:16px 0 7px}.in{display:flex;gap:8px}'
    +'input{flex:1;min-width:0;font-size:17px;color:#eef6ff;background:#082655;border:1px solid rgba(122,175,255,.4);border-radius:11px;padding:13px 14px}'
    +'button{font-size:15.5px;font-weight:700;color:#eef6ff;background:#082655;border:1px solid rgba(122,175,255,.4);border-radius:11px;padding:13px 16px;cursor:pointer}'
    +'.go{width:100%;margin-top:10px;background:#4a9de8;color:#04214a;border-color:transparent}.no{width:100%;margin-top:8px}'
    +'#msg{min-height:22px;font-weight:700}#msg.bad{color:#ffc2c2}:focus-visible{outline:2px solid #9ccdff;outline-offset:2px}';
  function open(){
    if(host) return;
    var from=document.activeElement;
    host=document.createElement('div'); host.id='forge-key-box';
    ['keydown','keyup','keypress','input','change','click','touchstart','touchmove','touchend','pointerdown','pointerup'].forEach(function(t){ host.addEventListener(t,function(e){ e.stopPropagation(); }); });
    var r=host.attachShadow({mode:'open'});
    r.innerHTML='<style>'+CSS+'</style><div class="back"><form role="dialog" aria-modal="true" aria-labelledby="h" autocomplete="off"><h2 id="h">Enter your passcode</h2><p>Everything you’ve typed stays on the page underneath.</p><label for="k">Passcode</label><div class="in"><input id="k" type="password" autocapitalize="none" autocorrect="off" spellcheck="false"><button type="button" id="eye" aria-pressed="false">Show</button></div><p id="msg" role="status"></p><button class="go" type="submit">Save passcode</button><button class="no" type="button">Not now</button></form></div>';
    function q(s){ return r.querySelector(s); }
    var box=q('#k'), busy=false;
    function say(t,bad){ q('#msg').textContent=t; q('#msg').className=bad?'bad':''; }
    function shut(){ host.remove(); host=null; try{ if(from&&from.id!=='forge-key-bar'&&from.isConnected) from.focus({preventScroll:true}); }catch(e){} }
    function no(){ if(busy) return; shut(); var h=held; held=[]; h.forEach(function(x){ x.no(); }); }
    q('#eye').onclick=function(){ var s=box.type==='password'; box.type=s?'text':'password'; this.textContent=s?'Hide':'Show'; this.setAttribute('aria-pressed',s); };
    q('.no').onclick=no;
    host.addEventListener('keydown',function(e){ if(e.key==='Escape') no(); });
    q('form').onsubmit=function(e){
      e.preventDefault(); if(busy) return; var v=box.value.trim();
      if(!v) return say('Type the passcode first.',1);
      if(!/^[\x20-\x7e]+$/.test(v)) return say('Use plain letters, numbers, spaces and hyphens only.',1);
      busy=true; say('Checking');
      Promise.all(FEEDS.map(function(f){ return window.ForgeKey.check(f,v); })).then(function(d){
        busy=false;
        if(d.some(function(x){ return x.locked&&!x.passcode; })) return say('That passcode isn’t right. Tap Show and check the capitals and spaces.',1);
        if(d.some(function(x){ return x.down||x.old; })) return say('Couldn’t check it. Check your connection and try again.',1);
        if(!window.ForgeKey.set(v)) return say('It’s right, but this browser won’t save it. If this is a Private tab, open the page in a normal one.',1);
        shut(); unbar();
        /* Finish a save that was waiting. Otherwise let the page catch up without reloading;
           pages with nothing to type have no forgeUnlocked and just reload. */
        var h=held; held=[]; h.forEach(function(x){ x.yes(); });
        if(typeof window.forgeUnlocked==='function') window.forgeUnlocked(); else if(!h.length) location.reload();
      });
    };
    document.body.appendChild(host); box.focus();
  }
  function send(u,o){
    var k=get(), p=o;
    if(k){ p={}; for(var i in (o||{})) p[i]=o[i]; var h=new Headers((o&&o.headers)||{}); h.set('X-Forge-Token',k); p.headers=h; }
    return raw(u,p);
  }
  window.fetch=function(u,o){
    if(!mine(u)) return raw(u,o);
    return send(u,o).then(function(r){
      if(r.status!==401) return r;
      bar();
      /* POST is only ever a Save tap whose fields are merged in, so it is safe to hold and send again.
         PUT replaces a whole record, so it is never held: the page pulls first, then saves. */
      if(!o || String(o.method).toUpperCase()!=='POST' || !document.body) return r;
      return new Promise(function(done,fail){ held.push({ yes:function(){ send(u,o).then(done,fail); }, no:function(){ done(r); } }); open(); });
    });
  };
  window.ForgeKey={feeds:FEEDS,get:get,
    set:function(v){ try{ if(v) localStorage.setItem(K,v.trim()); else localStorage.removeItem(K); return get()===String(v||'').trim(); }catch(e){ return false; } },
    /* ask one feed: is it locked, and is this passcode right? */
    check:function(feed,key){
      var h=key?{'X-Forge-Token':key}:{};
      return raw(feed+'/lock',{headers:h,cache:'no-store'}).then(function(r){ return r.json(); }).then(function(d){ return d&&d.ok&&typeof d.locked==='boolean'?d:{old:true}; }).catch(function(){ return raw(feed+'/lock',{cache:'no-store'}).then(function(){ return {old:true}; }).catch(function(){ return {down:true}; }); });
    }};
})();

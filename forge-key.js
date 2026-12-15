/* Passcode for the two private feeds (Dec 15 2026). Load this before any other script.
   It adds the passcode saved on this device to every request to forge-sync and
   forge-input, and to nothing else. With no passcode saved it changes nothing.
   If a feed refuses, it shows one bar that links to passcode.html. */
(function(){
  var K='forge-key', FEEDS=['https://forge-sync.yoseanreid.workers.dev','https://forge-input.yoseanreid.workers.dev'];
  var raw=window.fetch.bind(window), shown=false;
  function get(){ try{ return (localStorage.getItem(K)||'').trim(); }catch(e){ return ''; } }
  function mine(u){ return typeof u==='string' && FEEDS.some(function(f){ return u===f || u.indexOf(f+'/')===0; }); }
  function bar(){
    if(shown || /passcode\.html$/.test(location.pathname)) return; shown=true;
    function add(){
      var a=document.createElement('a'); a.id='forge-key-bar'; a.href='./passcode.html?back='+encodeURIComponent(location.pathname.split('/').pop()||'');
      a.textContent=get()?'The passcode saved here isn’t right. Tap to fix it.':'Enter your passcode to sync. Nothing on this device is lost.';
      a.setAttribute('style','position:fixed;left:12px;right:12px;bottom:calc(12px + env(safe-area-inset-bottom));z-index:2147483000;padding:14px 16px;border-radius:12px;background:#1450c8;color:#fff;font:700 15px/1.35 -apple-system,BlinkMacSystemFont,Segoe UI,Roboto,Helvetica,Arial,sans-serif;text-align:center;text-decoration:none;box-shadow:0 6px 22px rgba(0,0,0,.45);');
      document.body.appendChild(a);
    }
    if(document.body) add(); else document.addEventListener('DOMContentLoaded',add);
  }
  window.fetch=function(u,o){
    if(!mine(u)) return raw(u,o);
    var k=get(), p=o;
    if(k){ p={}; for(var i in (o||{})) p[i]=o[i]; var h=new Headers((o&&o.headers)||{}); h.set('X-Forge-Token',k); p.headers=h; }
    return raw(u,p).then(function(r){ if(r.status===401) bar(); return r; });
  };
  window.ForgeKey={feeds:FEEDS,get:get,
    set:function(v){ try{ if(v) localStorage.setItem(K,v.trim()); else localStorage.removeItem(K); return get()===String(v||'').trim(); }catch(e){ return false; } },
    /* ask one feed: is it locked, and is this passcode right? */
    check:function(feed,key){
      var h=key?{'X-Forge-Token':key}:{};
      return raw(feed+'/lock',{headers:h,cache:'no-store'}).then(function(r){ return r.json(); }).then(function(d){ return d&&d.ok&&typeof d.locked==='boolean'?d:{old:true}; }).catch(function(){ return raw(feed+'/lock',{cache:'no-store'}).then(function(){ return {old:true}; }).catch(function(){ return {down:true}; }); });
    }};
})();

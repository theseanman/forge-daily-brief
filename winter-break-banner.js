/* Winter Break Protocol banner: shows Dec 19 2026 to Jan 3 2027, then does nothing. Safe to remove after the break. */
(function(){
  try{
    var SHORT={"2026-12-19": "Hosting test + 60-second test clip", "2026-12-20": "Correct Lesson 2 · Sunday review", "2026-12-21": "Correct Lesson 3", "2026-12-22": "Correct Lesson 4 · film welcome, record Lesson 1", "2026-12-23": "Correct Lesson 5", "2026-12-24": "Correct Lesson 6", "2026-12-25": "Day off", "2026-12-26": "Day off", "2026-12-27": "Correct Lesson 7 · record Lesson 2 · tally review", "2026-12-28": "Correct Lesson 8 · cue phase starts", "2026-12-29": "Correct Lesson 9 · record Lesson 3", "2026-12-30": "Correct Lesson 10 (reserve)", "2026-12-31": "Correct Lesson 11", "2027-01-01": "Correct Lesson 12", "2027-01-02": "Send the pilot invitations", "2027-01-03": "Tester walk-through · Room 148 plan"};
    var d=new Date(), k=(window.__WB_TODAY)||(d.getFullYear()+'-'+('0'+(d.getMonth()+1)).slice(-2)+'-'+('0'+d.getDate()).slice(-2));
    if(k<'2026-12-19'||k>'2027-01-03'||!SHORT[k]) return;
    if(document.getElementById('wb-banner')) return;
    var p=k.split('-'), n=Math.round((new Date(+p[0],+p[1]-1,+p[2])-new Date(2026,11,19))/864e5)+1;
    var a=document.createElement('a');
    a.id='wb-banner'; a.href='./winter-break.html';
    a.setAttribute('style','display:block;margin:0 0 12px;padding:11px 14px;border-radius:12px;background:linear-gradient(135deg,#1450c8,#5b3fd0);color:#fff;text-decoration:none;font:600 14px/1.4 -apple-system,BlinkMacSystemFont,Segoe UI,Roboto,Helvetica,Arial,sans-serif;border:1px solid rgba(255,255,255,.28);');
    a.innerHTML='<span style="display:block;font-size:10.5px;letter-spacing:.18em;text-transform:uppercase;opacity:.85;font-weight:800;">Winter Break &middot; Day '+n+' of 16</span>'
      +'<span style="display:block;margin-top:2px;">'+SHORT[k]+'</span>'
      +'<span style="display:block;margin-top:4px;font-size:12px;opacity:.85;font-weight:500;">Pause &middot; Slow &middot; Not relevant &middot; If-then &middot; Three answers &middot; Second question &middot; Approach &middot; Room read &middot; Next use &middot; Loop &rarr;</span>';
    var host=document.querySelector('.wrap')||document.querySelector('.container')||document.body;
    host.insertBefore(a, host.firstChild);
  }catch(e){}
})();

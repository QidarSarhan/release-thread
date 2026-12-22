'use strict';
(() => {
  const ar = document.documentElement.lang === 'ar';
  const L = (en,arabic) => ar ? arabic : en;
  const byId = id => document.getElementById(id);
  const all = selector => [...document.querySelectorAll(selector)];
  const menu = byId('menu');
  if (menu) {
    const links = byId('links');
    const small = matchMedia('(max-width: 760px)');
    function displayMenu(open) {
      menu.hidden = !small.matches;
      menu.setAttribute('aria-expanded',String(open));
      links.hidden = small.matches && !open;
    }
    displayMenu(false);
    small.addEventListener('change', () => displayMenu(false));
    menu.onclick = () => {
      displayMenu(links.hidden);
      if (!links.hidden) links.querySelector('a').focus();
    };
    links.onclick = () => displayMenu(false);
    document.addEventListener('keydown', e => {
      if (e.key === 'Escape' && small.matches && !links.hidden) {
        displayMenu(false);
        menu.focus();
      }
    });
  }
  const results = byId('release-results');
  const targets = all('.target');
  const controls = byId('release-controls');

  // The diagram uses one coordinate system, rotated vertically on phones.
  const fibers = all('.strand path').map(path => {
    const d = path.getAttribute('d');
    return {path, d, end:d.replace(/^M0 ([\d.]+) C94 ([\d.]+)/, (_,y1,y2) => 'M0 '+(+y1+150)+' C94 '+(+y2+150))};
  });
  let frame;
  function reroute(value) {
    cancelAnimationFrame(frame);
    const from = fibers.map(({path})=>parseFloat(path.getAttribute('d').split(' ')[1]));
    const start = performance.now();
    const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
    function draw(now) {
      const t = reduce ? 1 : Math.min(1,(now-start)/460);
      const ease = t*t*(3-2*t);
      fibers.forEach(({path,d,end},i) => {
        const next = value === '1' ? end : d;
        const y = from[i]+(parseFloat(next.split(' ')[1])-from[i])*ease;
        path.setAttribute('d', t === 1 ? next : 'M0 '+y+' C94 '+y+next.slice(next.indexOf(' ',next.indexOf('C94 ')+4)));
      });
      if (t < 1) frame = requestAnimationFrame(draw);
    }
    draw(start);
  }
  function stage(value) {
    if (results.dataset.stage !== undefined) reroute(value);
    results.dataset.stage = value;
    all('button[data-stage]').forEach(el => el.setAttribute('aria-pressed', String(el.dataset.stage === value)));
    all('[data-snapshot]').forEach(el => el.hidden = el.dataset.snapshot !== value);
    all('.rev-id').forEach(el => el.textContent = value === '1' ? 'B' : 'A');
  }
  controls.hidden = false;
  controls.querySelectorAll('button').forEach(el => el.onclick = () => stage(el.dataset.stage));
  stage('0');
  function select(index) {
    targets.forEach((el,i) => {
      el.setAttribute('aria-expanded', String(index === i));
      byId(el.getAttribute('aria-controls')).hidden = index !== i;
    });
    results.dataset.selected = index;
  }
  targets.forEach((el,i) => el.onclick = () => select(el.getAttribute('aria-expanded') === 'true' ? -1 : i));
  select(-1);
  all('.copy').forEach(el => {
    el.hidden = false;
    el.onclick = async () => {
      const feedback = el.parentElement.nextElementSibling;
      const cmd = el.previousElementSibling;
      try {
        await navigator.clipboard.writeText(cmd.textContent);
        feedback.textContent = L('Command copied.','نُسخ الأمر.');
      } catch {
        const range = document.createRange();
        range.selectNodeContents(cmd);
        const selection = window.getSelection();
        selection.removeAllRanges();
        selection.addRange(range);
        feedback.textContent = L('Command selected. Use your device’s copy command.','حُدّد الأمر. استخدم خيار النسخ في جهازك.');
      }
    };
  });
  const product = 'releasethread';
  const section=byId('checklist');
  const checks=Array.from(section.querySelectorAll('input[type=checkbox]'));
  const fields=Array.from(section.querySelectorAll('input[type=text]'));
  const preview=byId('card-preview');
  const cardStatus=byId('card-status');
  const key=product+'-review-card-v1';
  function update() {
    preview.value=[L('Practice sample','مثال للتدرّب'), ...checks.map(box=>(box.checked?'[x] ':'[ ] ')+box.nextElementSibling.textContent),
      ...fields.filter(field=>field.value.trim()).map(field=>field.parentElement.firstChild.textContent+' · '+field.value.trim())].join('\n');
  }
  try {
    const saved=JSON.parse(localStorage.getItem(key));
    if (saved && Array.isArray(saved.checks) && Array.isArray(saved.fields)) {
      checks.forEach((box,i)=>{box.checked=saved.checks[i]===true;});
      fields.forEach((field,i)=>{field.value=String(saved.fields[i]??'').slice(0,100);});
    }
  } catch {}
  section.addEventListener('input',update);
  byId('save-card').onclick=()=>{
    try {
      localStorage.setItem(key,JSON.stringify({checks:checks.map(box=>box.checked),fields:fields.map(field=>field.value)}));
      cardStatus.textContent=L('Saved on this device.','حُفظت على هذا الجهاز.');
    } catch { cardStatus.textContent=L('Saving is unavailable. You can download the text card.','يتعذّر الحفظ. يمكنك تنزيل البطاقة النصية.'); }
  };
  byId('delete-card').onclick=()=>{
    try {
      localStorage.removeItem(key);
      checks.forEach(box=>{box.checked=false;});
      fields.forEach(field=>{field.value='';});
      update();
      cardStatus.textContent=L('Saved card deleted.','حُذفت البطاقة المحفوظة.');
    } catch { cardStatus.textContent=L('This browser blocked access to saved cards.','حظر المتصفح الوصول إلى البطاقات المحفوظة.'); }
  };
  byId('export-card').onclick=()=>{
    const url=URL.createObjectURL(new Blob([preview.value],{type:'text/plain;charset=utf-8'}));
    const link=document.createElement('a');
    link.href=url;
    link.download=product+'-practice.txt';
    link.click();
    setTimeout(()=>URL.revokeObjectURL(url),1000);
  };
  update();
  byId('card-tools').hidden=false;

})();

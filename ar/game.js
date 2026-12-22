(function runGame({copy,data,ar}) {
  const $=id=>document.getElementById(id);
  const round=$('round');
  const cases=Array.from(round.querySelectorAll('.game-case'));
  const controls=$('start-controls');
  const sample=document.querySelector('.sample');
  const clock=$('clock');
  const pause=$('pause');
  const next=$('next');
  const status=$('game-status');
  const feedback=$('game-feedback');
  let current, score, timed, deadline, timer, remaining, paused;
  function clearTimer() { clearInterval(timer); }
  function showCase() {
    cases.forEach((panel,i)=>{
      panel.hidden=i!==current;
      panel.querySelectorAll('input').forEach(input=>{input.disabled=i!==current;});
    });
    round.hidden=false;
    next.hidden=true;
    cases[current].querySelector('h2').focus();
  }
  function finish(expired) {
    clearTimer();
    clock.hidden=round.hidden=next.hidden=pause.hidden=true;
    const success=!expired && score>=8;
    status.textContent=(expired?copy.timeout+' ':'')+(success?copy.win:copy.loss)+' '+copy.score+' · '+score+'/'+9;
    $('start').textContent=copy.retry;
    controls.hidden=false;
    $('start').focus();
  }
  function tick() {
    remaining=Math.max(0,deadline-performance.now());
    clock.textContent=copy.time+' · '+Math.ceil(remaining/1000)+(ar?' ث':' s');
    if (!remaining) { if (round.hidden) finish(true); else grade(true); }
  }
  function start(useTimer) {
    clearTimer();
    timed=useTimer;
    current=score=0;
    paused=false;
    round.inert=next.inert=false;
    remaining=80*1000;
    controls.hidden=sample.hidden=true;
    clock.hidden=pause.hidden=!timed;
    pause.textContent=copy.pause;
    status.textContent='';
    feedback.replaceChildren();
    round.reset();
    showCase();
    if (timed) {
      deadline=performance.now()+remaining;
      tick();
      timer=setInterval(tick,125);
    }
  }
  function addRow(list, text, style) {
    const li=document.createElement('li');
    li.textContent=text;
    if (style) li.className=style;
    list.append(li);
  }
  function grade(expired) {
    const item=data[current];
    const list=document.createElement('ul');
    const heading=document.createElement('h3');
    heading.textContent=copy.case+' '+(current+1)+' · '+item.id;
    heading.dir='auto';
    feedback.prepend(heading,list);
    const form=new FormData(round);

      const selected=form.getAll('links').map(Number);
      item.choices.forEach(([id,label],i)=>{
        const affected=item.answers.includes(i);
        const picked=selected.includes(i);
        if (!expired && affected===picked) score++;
        addRow(list,'\u2066'+id+'\u2069 · '+label+' · '+(affected?copy.affected:copy.unrelated)+' · '+(picked?copy.picked:copy.left),affected?'affected':'unrelated');
      });
      addRow(list,copy.gap+' · '+item.gap,'gap');

    round.hidden=true;
    if (expired || current===data.length-1) finish(expired);
    else {
      if (timed) { pause.hidden=false; }
      status.textContent=copy.score+' · '+score;
      next.hidden=false;
      next.focus();
    }
  }
  function togglePause() {
    if (!timed || pause.hidden) return;
    if (!paused) {
      remaining=Math.max(0,deadline-performance.now());
      if (!remaining) { tick(); return; }
      clearTimer();
      paused=true;
      pause.textContent=copy.resume;
      round.inert=true;
      next.inert=true;
    } else {
      paused=false;
      round.inert=false;
      next.inert=false;
      pause.textContent=copy.pause;
      deadline=performance.now()+remaining;
      tick();
      timer=setInterval(tick,125);
    }
  }
  $('start').onclick=()=>start(true);
  $('practice').onclick=()=>start(false);
  pause.onclick=togglePause;
  round.onsubmit=event=>{
    event.preventDefault();
    if (timed && performance.now()>=deadline) tick();
    else grade(false);
  };
  next.onclick=()=>{current++;showCase();};
  controls.hidden=false;
})({
  "copy": {
    "title": "الغرزة المفتوحة",
    "start": "ابدأ الجولة",
    "practice": "تدرّب بلا مؤقّت",
    "instruction": "حدّد الروابط التي تحتاج إلى مراجعة.",
    "submit": "تحقّق من اختياراتك",
    "time": "الوقت المتبقي",
    "retry": "العب مرة أخرى",
    "win": "تتبّعت روابط المراجعة بنجاح.",
    "loss": "راجع الروابط التي أغفلتها أو أضفتها بالخطأ.",
    "timeout": "انتهى الوقت.",
    "score": "النتيجة",
    "case": "الحالة",
    "next": "الحالة التالية",
    "affected": "متأثر",
    "unrelated": "غير مرتبط",
    "gap": "فجوة في التغطية",
    "picked": "اخترت",
    "left": "لم تختر هذا الرابط",
    "pause": "أوقف الجولة مؤقتًا",
    "resume": "استأنف الجولة"
  },
  "data": [
    {
      "id": "R-EXPORT",
      "change": "من إتاحة التصدير لأعضاء مساحة العمل إلى قصره على المشرفين",
      "answers": [
        0,
        1
      ],
      "rule": "راجع الروابط المعتمدة التي تشير إلى قاعدة التصدير السابقة. تظل روابط المسوّدات ضمن فجوات التغطية.",
      "choices": [
        [
          "T-EXPORT",
          "يتحقّق الاختبار من السماح للمشرف بالتصدير ومنع العضو العادي."
        ],
        [
          "M-EXPORT",
          "يستند نص الإعلان إلى قاعدة التصدير."
        ],
        [
          "T-DATE",
          "يتحقّق الاختبار من تنسيق التاريخ، وهو مستقلّ عن صلاحية التصدير."
        ]
      ],
      "gap": "لا يزال رابط الدليل في المسوّدة بحاجة إلى مراجعة."
    },
    {
      "id": "R-INVITE",
      "change": "تنخفض مدة صلاحية الدعوة من 7 أيام إلى يومين",
      "answers": [
        0,
        2
      ],
      "rule": "راجع الاختبار وضابط الأمان المرتبطين بمدة صلاحية الدعوة.",
      "choices": [
        [
          "C-INVITE",
          "يحدّد ضابط الأمان متى تنتهي صلاحية الدعوة."
        ],
        [
          "M-THEME",
          "يصف الإعلان ألوان الواجهة ولا يتناول مدة الدعوة."
        ],
        [
          "T-INVITE",
          "الاختبار يتحقق من انتهاء صلاحية الدعوة."
        ]
      ],
      "gap": "يظلّ مقال المساعدة في المسودة فجوة في التغطية."
    },
    {
      "id": "R-AUDIT",
      "change": "تزداد مدة الاحتفاظ بسجل التدقيق من 30 يومًا إلى 90 يومًا",
      "answers": [
        1,
        2
      ],
      "rule": "راجع الروابط المعتمدة التي تصل الاختبار ونص الإعلان بمدة الاحتفاظ بالسجل.",
      "choices": [
        [
          "C-LOGIN",
          "يقتصر ضابط الأمن على محاولات تسجيل الدخول."
        ],
        [
          "T-AUDIT",
          "الاختبار يتحقق من مدة الاحتفاظ."
        ],
        [
          "M-AUDIT",
          "نص الإطلاق يشير إلى مدة الاحتفاظ."
        ]
      ],
      "gap": "لا تزال مسوّدة الدليل ضمن فجوات التغطية."
    }
  ],
  "ar": true
});

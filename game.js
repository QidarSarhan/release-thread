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
    "title": "The Open Seam",
    "start": "Start round",
    "practice": "Untimed practice",
    "instruction": "Select the links that need review.",
    "submit": "Submit review links",
    "time": "Time left",
    "retry": "Play again",
    "win": "You traced the review links.",
    "loss": "Check the missed or extra links.",
    "timeout": "Time is up.",
    "score": "Score",
    "case": "Case",
    "next": "Next case",
    "affected": "Affected",
    "unrelated": "Unrelated",
    "gap": "Coverage gap",
    "picked": "You selected",
    "left": "You left this out",
    "pause": "Pause round",
    "resume": "Resume round"
  },
  "data": [
    {
      "id": "R-EXPORT",
      "change": "Workspace members → export restricted to admins",
      "answers": [
        0,
        1
      ],
      "rule": "Recheck approved links to the changed export rule. Draft links stay visible as gaps.",
      "choices": [
        [
          "T-EXPORT",
          "QA checks that admins can export and regular members cannot."
        ],
        [
          "M-EXPORT",
          "Launch claim depends on the export rule."
        ],
        [
          "T-DATE",
          "QA checks unrelated date formatting."
        ]
      ],
      "gap": "The draft link from the claim to the test remains a gap."
    },
    {
      "id": "R-INVITE",
      "change": "Invites remain valid 7 days → 2 days",
      "answers": [
        0,
        2
      ],
      "rule": "Recheck the test and security control with approved links to invite expiry.",
      "choices": [
        [
          "C-INVITE",
          "Security controls invite expiry."
        ],
        [
          "M-THEME",
          "Launch copy covers an unrelated color theme."
        ],
        [
          "T-INVITE",
          "QA verifies invite expiry."
        ]
      ],
      "gap": "The draft help article is still a coverage gap."
    },
    {
      "id": "R-AUDIT",
      "change": "Audit history 30 days → 90 days",
      "answers": [
        1,
        2
      ],
      "rule": "Recheck approved retention links owned by QA and Launch.",
      "choices": [
        [
          "C-LOGIN",
          "The security control is limited to login retries."
        ],
        [
          "T-AUDIT",
          "QA verifies the retention window."
        ],
        [
          "M-AUDIT",
          "Launch copy cites the retention window."
        ]
      ],
      "gap": "The draft evidence note stays open."
    }
  ],
  "ar": false
});

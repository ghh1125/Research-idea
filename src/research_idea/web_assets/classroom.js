'use strict';
// Original pixel artwork. The classroom is a view of the project, not a second workflow.
const coatColors = ['#248375','#dd8751','#6486be','#9169a7','#bd6262','#528b9c','#b77842'];
const hairColors = ['#443238','#81492f','#26394d','#4a3442','#b36539','#453936','#363245'];
const skinColors = ['#ffdcaf','#f5b786','#e3a072','#ffcf9d','#ffdfbc','#b97657','#ffc898'];

function classmate(number, speaking=false) {
  const i=number%7, shirt=coatColors[i], hair=hairColors[i], skin=skinColors[i];
  const styles=[
    'M5 12V7h2V5h4V3h6V1h3v2h3v2h3v3h2v8h-3v-4h-5v-2h-4v3h-6v2H8v3H5Z',
    'M4 19V9h2V6h2V4h4V2h9v2h4v3h2v3h1v12h-4V12h-5v-2h-2v3H9v8H6v-2Z',
    'M5 11V7h3V5h3V3h9V2h3v3h3v2h2v8h-3v-4h-5v2h-3v-3h-5v3H8v3H5Z',
    'M4 21V8h2V6h3V4h3V3h9v2h4v3h2v16h-4V13h-4V9h-1v4h-3v-2h-2v2H9v9H7v2H4Z',
    'M5 17V8h2V6h3V4h13v2h3v3h2v9h-4v-5h-6v-2h-3v2H9v4Z',
    'M4 16V7h3V5h3V3h4V2h6v2h5v2h2v2h2v8h-4v-4h-3v-2h-3v2h-3v-2h-4v2H8v4Z',
    'M5 19V9h2V6h4V4h4V2h6v2h4v3h2v12h-3v-7h-3v-2h-3v3h-6v-2H9v8Z'
  ];
  return `<svg aria-hidden="true" class="npc ${speaking?'speaking':''}" viewBox="0 0 32 34" shape-rendering="crispEdges">
    <path fill="#463f43" d="M5 32v-5h2v-3h5v-3h8v3h5v3h2v5z"/>
    <path fill="${shirt}" d="M6 32v-5h3v-2h14v2h3v5z"/>
    <path fill="#fffbec" d="M12 24h8v2h-2v2h-4v-2h-2zM15 29h2v3h-2z"/>
    <g class="head">
      ${i===1?'<path fill="#81492f" d="M22 13h6v2h2v8h-2v3h-4z"/><path fill="#e5aa4a" d="M24 12h4v3h-4z"/>':''}
      <path fill="#683e39" d="M7 11h18v3h2v5h-2v2h-2v2h-4v2h-6v-2H9v-2H7v-2H5v-5h2z"/>
      <path fill="${skin}" d="M8 8h16v7h2v3h-2v3h-3v1H11v-1H8v-3H6v-3h2z"/>
      <path fill="${hair}" d="${styles[i]}"/>
      <path fill="#fff7e2" opacity=".2" d="M9 7h3V5h5v2h-4v2H9z"/>
      ${i===3?'<path fill="#fa9981" d="M5 9V6h2V4h2v2h2v3H9v2H7V9z"/><path fill="#fff4bf" d="M7 6h2v3H7z"/>':''}
      ${i===4?'<path fill="#4e978f" d="M6 10V7h3V5h3V3h9v2h3v2h2v3z"/><path fill="#2f695e" d="M9 9h20v2H9z"/><path fill="#fff1c9" d="M16 5h4v3h-4z"/>':''}
      <g class="eyes"><path fill="#312a34" d="M11 14h2v3h-2zM20 14h2v3h-2z"/></g>
      ${[0,5].includes(i)?'<path stroke="#332f3a" fill="none" d="M9.5 13.5h5v4h-5zM18.5 13.5h5v4h-5zM15 15.5h3"/>':''}
      <path fill="#d36459" opacity=".48" d="M9 18h3v1H9zM21 18h3v1h-3z"/>
      <path fill="#8d4945" d="M15 19h3v1h-3z"/>
    </g>
    <path fill="${skin}" d="M7 30h4v3H7zM21 30h4v3h-4z"/>
    <path fill="#fff9dd" d="M10 28h5v1h2v-1h6v4h-5v1h-3v-1h-5z"/>
    <path fill="#d1b689" d="M16 29h1v4h-1zM10 32h5v1h-5zM18 32h5v1h-5z"/>
    <path fill="#33464c" d="M11 27h1v2h1v2h-1v-1h-1z"/>
  </svg>`;
}

function classroomWall(title, subtitle) {
  const windowPane=x=>`<g transform="translate(${x} 12)">
    <path fill="#b89b77" d="M0 0h105v77H0z"/><path fill="#fff6db" d="M2 2h101v73H2z"/>
    <path fill="#a8dbe0" d="M5 5h95v65H5z"/>
    <path fill="#ffffef" d="M7 19h9v-6h16v3h8v4h7v5H7zM68 14h9V9h10v2h6v4h7v3H68z"/>
    <path fill="#8ebdb5" d="M5 64V46h10v-5h7v-6h9v6h10v7h8v4h9v-5h9v-8h11v-5h8v6h8v5h6v24H5z"/>
    <path fill="#709f78" d="M5 47h10v5h7v3h7v7h6v-4h5v-4h7v6h9v5h9v-5h9v-8h12v5h5V46h9v24H5z"/>
    <path fill="#a4c986" d="M5 59h7v-3h6v5h4v4h9v5H5zM61 66h7v-4h6v-3h4v9h8v2H61zM91 52h9v18h-8v-6h-4v-7h3z"/>
    <path fill="#fff6db" d="M51 4h4v68h-4zM4 29h97v4H4z"/>
    <path fill="#a37958" d="M-4 75h113v5H-4z"/><path fill="#f5cc92" d="M-4 75h113v2H-4z"/>
  </g>`;
  return `<div class="school-wall"><svg aria-hidden="true" viewBox="0 0 660 124" preserveAspectRatio="none" shape-rendering="crispEdges">
    <path fill="#ffedc8" d="M0 0h660v124H0z"/><path fill="#f4d9aa" d="M0 0h660v6H0zM0 86h660v38H0z"/>
    <path fill="#9db693" d="M0 89h660v30H0z"/><path fill="#79997f" d="M0 88h660v4H0zM0 114h660v8H0z"/>
    <path stroke="#b7c69c" stroke-width="2" stroke-dasharray="2 15" d="M0 104h660" opacity=".65"/>
    ${windowPane(19)}${windowPane(529)}
    <path fill="#f7c777" d="M3 6h26v50h-6v38H6v-8H3zM624 6h33v87h-20V51h-6z"/>
    <path fill="#e4a45f" d="M7 6h5v81H7zM20 6h4v45h-4zM17 56h4v32h-4zM642 6h4v80h-4zM634 6h3v43h-3z"/>
    <path fill="#457768" d="M4 54h23v5H4zM632 51h25v5h-25z"/>
    <path fill="#bc8657" d="M146 18h39v52h-39z"/><path fill="#ffffed" d="M148 20h35v48h-35z"/>
    <path fill="#dc9172" d="M152 27h25v4h-25z"/><path fill="#88aa93" d="M152 36h16v3h-16zM152 43h24v3h-24zM152 50h19v3h-19z"/>
    <path fill="#aa6848" d="M46 77h25v5H46zM49 80h19v9H49z"/>
    <path fill="#498362" d="M55 78V55h-6v-7h12v21h6V57h12v8h-6v7h-9v6zM51 77V65H39v6h5v6z"/>
    <path fill="#9abc62" d="M53 58h5v11h-5zM68 59h8v4h-8zM39 64h9v4h-9z"/>
    <path fill="#977153" d="M479 25h8v-7h14v-5h14v5h7v7h5v15h-5v6h-7v4h-18v-4h-8v-7h-4V25z" opacity=".35"/>
    <circle cx="505" cy="32" r="20" fill="#956849"/><circle cx="505" cy="32" r="17" fill="#fffdec"/>
    <path stroke="#356152" stroke-width="3" fill="none" d="M505 21v12l9 5"/>
    <path fill="#895944" d="M479 78h103v42H479z"/><path fill="#f4bc7a" d="M473 74h114v5H473zM481 82h5v37h-5zM576 82h5v37h-5z"/>
    <path fill="#406d68" d="M490 86h8v28h-8zM543 96h9v18h-9z"/><path fill="#ecb34b" d="M499 90h7v24h-7zM527 88h7v26h-7zM555 88h5v26h-5z"/>
    <path fill="#cb7057" d="M508 84h7v30h-7zM536 90h6v24h-6zM561 85h11v29h-11z"/>
    <path fill="#fff2be" d="M517 90h7v24h-7zM491 94h15v3h-15zM528 99h15v3h-15zM561 90h11v4h-11z"/>
    <path fill="#41755e" d="M139 113h6V69h8v25h5V75h8v15h-4v14h-7v9h-16zM139 100h-8V84h-6v-8h9v6h5z"/>
    <path fill="#c17952" d="M132 102h30v6h-3v13h-24v-13h-3z"/><path fill="#f7bf78" d="M132 104h30v4h-30z"/>
  </svg><div class="chalkboard"><b>${esc(title)}</b><span>${esc(subtitle)}</span></div></div>`;
}

const isGroupMode = cfg => !!cfg?.multi_agent && cfg.team_mode==='groups';
const memberNames={main:'主研究者',brainstorm:'独立构思',prior:'已有工作',evidence:'可行性',
  value:'研究价值',alternative:'其他解释',score:'独立评分',lead:'主研究者',critic:'其他解释',reader:'已有工作与查证'};
const stageFor={prior:'review_prior_work',evidence:'review_tractability',value:'review_significance',alternative:'review_alternatives'};
const workOf={
  main:'理清原始问题，比较候选的理由，说明哪一题最值得做。',
  lead:'围绕分到的题目提出主张，结合独立构思和四份意见修订，再代表小组参加圆桌。',
  brainstorm:'独立读材料，提出容易被忽略的解释。构思前看不到主研究者的草稿。',
  prior:'对照最接近的方法、适用条件和实际证据，说明还有什么问题值得研究。',
  evidence:'追问决定性线索从哪里来，能否可靠取得，会不会造成误判。',
  value:'如果知道答案，谁会因此改变什么决定？这件事值得优先研究吗？',
  alternative:'找出另一个能解释同一现象的原因，说明何时两个解释会得出不同结论。',
  score:'独立判断问题价值、实质新意、动机与可研究性，给出最重要的质疑。分数只供参考。'
};
const seats=['main','brainstorm','prior','evidence','value','alternative','score'];
const localRoles=['lead','brainstorm','reader','evidence','value','critic','score'];
const shortRole=['主研','构思','文献','可行','价值','解释','评分'];
const roleFace=Object.fromEntries(seats.map((r,i)=>[r,i]));
const faceFor=(n,r)=>(n+localRoles.indexOf(r))%7;
const zones=()=>Math.max(...(state.groupRoles || []).map(r=>Number(r.id[1])),0)||5;
const schoolGroups=p=>isGroupMode(p.config)||!!p.classroom?.phase;
const onTable=active=>!!active?.group && ['group_exchange','group_defense'].includes(active.stage);
const findTeam=(teams,n)=>teams.find(t=>t.number===Number(n));

function roomActivity(p) {
  const speaker=p.classroom?.active;
  if(p.stopping) return '正在保存进度';
  if(p.busy && speaker) {
    const role=speaker.group?'第 '+speaker.group+' 组 · '+memberNames[speaker.role.split('-')[1]]:memberNames[speaker.role];
    return role+' · '+speaker.label.replace(/^(小课题组|联合答辩|第一阶段|主研究者圆桌) · /,'');
  }
  if(p.busy) return p.mode==='chat'?'正在回应你的意见':'正在准备研究材料';
  if(p.status==='completed') return p.demo?'离线演示 · 点击成员回看讨论':'已完成 · 点击成员回看讨论';
  if(p.can_continue) return p.stage===2?'方向讨论 · 等你选定方向':'问题讨论 · 等你确认取舍';
  return p.stage>0?'已暂停 · 进度已保存':'点击成员查看分工、模型和发言';
}

function seatButton(key,title,face,label,chosen,working=false,extra='') {
  return `<button type="button" class="school-desk ${extra} ${working?'working':''}" data-seat="${esc(key)}"
    aria-pressed="${key===chosen}" aria-label="查看${esc(title)}" title="${esc(title)}">
    <span class="desk-friends">${classmate(face,working)}</span><span class="desk-wood"><span>${esc(label)}</span></span>
  </button>`;
}
function councilSeats(active,selected,groups) {
  const seat=(key,i)=>seatButton(key,(groups?'总课题组 · ':'')+memberNames[key],roleFace[key],memberNames[key],
    selected,active?.role===key,'judge judge-'+key);
  return `<section class="council-seats" aria-label="${groups?'总课题组':'单课题组'} · 7 席">
    <div class="bench bench-leads">${['main','brainstorm','score'].map(seat).join('')}</div>
    <div class="bench bench-panel">${['prior','evidence','value','alternative'].map(seat).join('')}</div></section>`;
}
function teamZone(t,active,selected) {
  const n=t.number, prefix='g'+n, title='第 '+n+' 组', seated=selected===prefix || selected.startsWith(prefix+'-');
  const members=localRoles.map((r,i)=>seatButton(prefix+'-'+r,title+' · '+memberNames[r],faceFor(n,r),shortRole[i],
    selected,active?.role===prefix+'-'+r && !onTable(active),'pupil')).join('');
  return `<section class="study-group tone-${n} ${seated?'chosen':''}" aria-label="${title} · ${esc(t.question)}">
    <button type="button" class="team-plate" data-seat="${prefix}" aria-pressed="${selected===prefix}"
      aria-label="查看${title}" title="${esc(t.question)}">
       <b>${title}</b><small>${esc(t.status || '待讨论')}</small><span>${esc(t.question)}</span></button>
    <div class="study-friends">${members}</div></section>`;
}
function waitingZone(n) {
  return `<button type="button" data-seat="g${n}" class="empty-desk tone-${n}" aria-label="查看第 ${n} 组预设">
    <b>第 ${n} 组</b><span>待分题</span></button>`;
}
function tableScene(teams,active,selected) {
  const size=teams.length;
  const positions={
    1:['n'],2:['w','e'],3:['w','n','e'],4:['nw','ne','sw','se'],5:['n','w','e','sw','se']
  };
  const leads=teams.map((t,i)=>seatButton('round-'+t.number,'圆桌 · 第 '+t.number+' 组主研究者',faceFor(t.number,'lead'),
     t.number+' 组',selected,onTable(active) && active.group===t.number,
     'delegate tone-'+t.number+' pos-'+positions[size][i])).join('');
  const links=teams.flatMap(t=>t.exchanges||[]);
  const caption=!size?'分题后入席':size===1?'本组答辩':links.length?
    links.filter(t=>t.reply).length+' / '+links.length+' 已回应':'各组主研入席';
  return `<section class="conference-table" aria-label="主研究者圆桌">
     <div class="table-rug"></div>
     <button type="button" class="wood-round" data-seat="roundtable" aria-pressed="${selected==='roundtable'}"
      aria-label="查看主研究者圆桌"><b>主研圆桌</b><span>${caption}</span></button>${leads}</section>`;
}
function schoolScene(p,selected='',cover=false) {
  const room=p.classroom||{}, active=p.busy && room.active, teams=room.teams||[], groups=schoolGroups(p);
  const title=groups?'多课题组 · 大教室':'单课题组 · 研讨室';
  const phase={drafts:'各组独立研究',reading:'按需查证原文',revision:'各组修订与评分',
    exchange:'主研究者圆桌提问',defense:'逐组答辩',panel:'总课题组复核',complete:'总课题组综合选题'};
  const caption=groups?(teams.length?teams.length+' 组 · '+(phase[room.phase]||'已分题，等待讨论'):'总组先开题 · 最多 '+zones()+' 组'):'两人构思 · 四方评审 · 独立评分';
  const desks=groups?(teams.length?teams.map(t=>teamZone(t,active,selected)).join(''):
    Array.from({length:zones()},(_,i)=>waitingZone(i+1)).join('')):'';
  return `<div class="school ${groups?'large-class':'single-class'} ${cover?'school-cover':''}">
    ${classroomWall(title,caption)}
    <div class="room-floor">
      <div class="at-front">
        <div class="board-section">${groups?'<b class="board-sign">总课题组</b>':''}
          ${councilSeats(active,selected,groups)}</div>
        ${groups?tableScene(teams,active,selected):''}
      </div>
      ${groups?`<div class="team-areas ${teams.length?'occupied areas-'+teams.length:'unassigned'}">${desks}</div>`:''}
    </div></div>`;
}
function chooseTeamMode(p) {
  const c=p.config;
  const budget=(calls,seconds)=>`${calls?calls+' 次调用':'调用不限'} · ${seconds?+(seconds/60).toFixed(2)+' 分钟':'时间不限'}`;
  $('mode-options').innerHTML=[
    ['single','单课题组','两位研究者独立构思，合并方向后由四位评审复核。适合快速比较。',budget(c.max_calls,c.max_seconds),[0,1]],
    ['groups','多课题组','总组开题，最多分 5 组。每组各有 7 位成员，主研究者圆桌答辩后由总组选题。',budget(c.group_max_calls,c.group_max_seconds),[2,4,3]]
  ].map(([mode,label,desc,cost,faces])=>`<button type="button" class="team-choice" data-pick-mode="${mode}" aria-pressed="${!!c.multi_agent && mode===c.team_mode}">
    <span class="portraits">${faces.map(i=>classmate(i)).join('')}</span>
    <span><b>${label} <small>${mode==='single'?'默认':'深入'}</small></b><span>${desc}</span><em>${cost}</em></span>
    <i aria-hidden="true">✓</i></button>`).join('');
  $('mode-dialog').showModal();
}

function teamTabs() {
  const form=$('settings-form').elements;
  const show=form.team_mode.value==='groups', container=$('agent-teams');
  container.hidden=!show;
  if (!show) state.teamTab=0;
  const tab=state.teamTab, teams=state.project.classroom?.teams || [];
  const active=teams.find(t=>t.number===tab);
  const count=zones();
  replaceIfChanged(container, Array.from({length:count+1},(_,i)=>
    `<button type="button" data-team-tab="${i}" aria-pressed="${tab===i}">${i?'第 '+i+' 组':'总课题组'}</button>`).join(''));
  $('agent-topic').hidden=!show;
  $('agent-topic').textContent=tab?active?.question || '每组 7 席。组内默认跟随本组主研究者，仅在分配到课题时调用。':
    '总组开题并决定分题，最多 5 组。总组和各小组的 7 个角色都能单独选模型。';
  return tab ? state.groupRoles.filter(r=>r.id.startsWith('g'+tab+'-')).map(r=>({...r,label:memberNames[r.id.split('-')[1]]})):state.roles;
}

function seatToolbar(label, p, role, tab=0, model='') {
  const change=!p.busy && !p.demo?`<button type="button" class="text-button" data-seat-model="${tab}" data-open-role="${esc(role)}">调整模型</button>`:'';
  return `<div class="seat-head"><b>${esc(label)}</b>${change}</div>`+
    (model?'<div class="seat-models"><span>'+esc(model)+'</span></div>':'');
}
const noteBubble=(label,body)=>body?`<section class="record-bubble"><b>${esc(label)}</b><div class="prose">${markdown(body)}</div></section>`:'';
function nameOfModel(p,role) {
  const cfg=p.config, slots=cfg.agent_models||{};
  const chosen=slots[role] || (/^g\d-/.test(role) && slots[role.split('-')[0]+'-lead']) || cfg;
  return [provider(chosen.backend)?.label || chosen.backend,chosen.model || '默认模型',chosen.reasoning_effort].filter(Boolean).join(' · ');
}
function roundNotes(p,n) {
  const teams=p.classroom?.teams || [], team=findTeam(teams,n);
  if (!teams.length) return `<div class="seat-head"><b>主研究者圆桌</b></div>
    <p>总课题组先从你的目标出发，比较候选、决定分几组。每个小组完成自己的论证后，主研究者会在这里逐组提问并答辩。</p>
    <p>最后，独立构思者检查遗漏，四位评审复核，总主研究者解释优先选题的理由。</p>`;
  const rows=teams.flatMap(t=>t.exchanges || []).filter(pair=>!n||[pair.from,pair.to].includes(+n));
  const label=team?'第 '+n+' 组 · 主研究者圆桌':'主研究者圆桌';
  let text=team?seatToolbar(label,p,'g'+n+'-lead',+n,team.models?.lead || nameOfModel(p,'g'+n+'-lead')):
      '<div class="seat-head"><b>'+label+'</b></div>';
  if (team) text+='<h3>'+esc(team.question)+'</h3>';
  if(!team) {
    text+='<p class="round-guide">各组主研究者互相提问、答辩。总课题组在会后评议，保留各组原话。</p>';
    for (const pick of p.classroom.chair_record||[]) {
      text+=noteBubble('会后首选'+(pick.group?' · 第 '+pick.group+' 组':''),pick.question+'\n\n'+pick.reason);
    }
    if(p.classroom.panel)
      text+='<details class="round-summary"><summary>总课题组 · 查看跨组复盘</summary><div class="prose">'+markdown(p.classroom.panel)+'</div></details>';
  }
  if(!rows.length) {
    if (teams.length===1) return text+'<p>本轮只保留了一个问题，由本组主研究者直接答辩。</p>'+
      (teams[0].steps||[]).filter(s=>s.title==='联合答辩').map(s=>noteBubble(s.title,s.text)).join('');
    return text+'<p>各组修订完自己的研究主张后，每位主研究者都会向其他组提问。收齐问题后开始答辩。</p>';
  }
  text+=`<p class="muted small">${rows.length} 项提问 · ${rows.filter(r=>r.reply).length} 项已回应</p>`;
  for(const row of rows) {
    const from=findTeam(teams,row.from),to=findTeam(teams,row.to);
    text+=`<article class="table-thread"><div class="asker tone-${row.from}">${classmate(faceFor(row.from,'lead'))}<b>第 ${row.from} 组 → 第 ${row.to} 组</b></div>
      <small>${esc(from?.question || '')}</small><p>${inline(row.contrast || '')}</p><p><b>${inline(row.question)}</b></p>
      <div class="asker tone-${row.to}">${classmate(faceFor(row.to,'lead'))}<b>第 ${row.to} 组 · ${row.reply?'回应':'等待回应'}</b></div>
      <small>${esc(to?.question || '')}</small>${row.reply?`<p>${inline(row.reply)}</p>
      <p class="class-claim"><b>对主张的影响</b><br>${inline(row.effect || '')}</p>`:''}
      ${(row.sources||[]).map(s=>'<small>'+inline(s)+'</small>').join('')}</article>`;
  }
  if(team?.claim) text+=noteBubble('本组答辩时的主张',team.claim);
  return text;
}
function groupNotes(p,n,r) {
  const team=findTeam(p.classroom?.teams || [],n), prefix='g'+n+'-', key=prefix+(r||'lead');
  const label='第 '+n+' 组'+(r?' · '+memberNames[r]:'');
  let body=seatToolbar(label,p,key,+n,r?(team?.models?.[r] || nameOfModel(p,key)):'');
  if(!team) return body+'<p>这里是预留席位。总课题组开题后，主研究者按有意义的不同问题分组，最多 '+zones()+' 组。未分配课题的席位不会调用模型。</p>'+
    '<p>可以先给本组选择主研究者。其余六个角色默认跟随本组，也可以单独设置。</p>';
  body+='<h3>'+esc(team.question)+'</h3>';
  if(team.archived) body+='<p class="round-guide">讨论中已修改这个问题。这里保留当时的发言，当前问题请看讨论页。</p>';
  if(!r) {
    if(team.claim) body+='<p class="class-claim">'+inline(team.claim)+'</p>';
    if(team.authors?.length) body+='<p class="muted small">来自'+esc(team.authors.join('、'))+'</p>';
    if(team.reason) body+=noteBubble('为什么单独研究这个问题',team.reason);
    body+='<div class="seat-models roster">'+localRoles.map(role=>`<button data-seat="${prefix+role}" type="button"><b>${memberNames[role]}</b> ${esc(team.models?.[role]||nameOfModel(p,prefix+role))}</button>`).join('')+'</div>';
  }
  const entries=(team.steps||[]).filter(m=>!r||m.role===r||r==='lead'&&m.role==='roundtable');
  if(entries.length) body+=entries.map(m=>noteBubble(m.title,m.text)).join('');
  else body+='<p class="muted">'+(r?esc(workOf[r]||workOf[seats[localRoles.indexOf(r)]]) :
       p.can_continue?'这是当前分题。你可以先在对话里调整方向，点“继续”后各组分别研究。':'这里会显示本组的讨论、查证和答辩。')+'</p>';
  if(team.exchanges?.length) body+='<button type="button" class="text-button" data-seat="round-'+n+'">查看本组圆桌问答 ›</button>';
  return body;
}
function speakerNote(p,seat) {
  const local=/^g(\d+)(?:-(\w+))?$/.exec(seat);
  if(local) return groupNotes(p,local[1],local[2]);
  if(seat==='roundtable' || seat.startsWith('round-')) return roundNotes(p,seat.split('-')[1]);
  const room=p.classroom||{}, review=p.review_notes?.find(r=>r.stage===stageFor[seat]);
  const model=review?.model || (seat==='score' && (p.brief?.score?.model || p.brief?.scorer)) ||
    (seat==='brainstorm' && room.panel_model) || (seat==='main' && p.brief?.model) ||
    room.brainstorm_models?.[seat] || nameOfModel(p,seat);
  let body='';
  if(seat==='main') {
    for (const item of p.discussion?.questions || []) if(item.priority)
      body+=noteBubble('优先研究 · '+item.question,item.priority);
    if(room.brainstorm) body+=noteBubble('分题与取舍',room.brainstorm);
  }
  if(seat==='brainstorm' && room.panel) body+=noteBubble('圆桌之后 · 跨组复盘',room.panel);
  if(review) body+=noteBubble('复核意见',review.text);
  if(seat==='score' && p.brief?.score)
    body+=noteBubble('最终研究主张 · '+p.brief.score.overall+' / 10',p.brief.score.rationale || '独立评分');
  if(room.opening?.[seat]) body+=noteBubble('开题 · '+(room.brainstorm_models?.[seat]||memberNames[seat]),room.opening[seat]);
  if(room.drafts?.[seat]) body+=noteBubble('独立提出的想法',room.drafts[seat]);
  if(seat==='brainstorm' && room.brainstorm) body+=noteBubble('保留与暂时放下的方向',room.brainstorm);
  return seatToolbar((schoolGroups(p)?'总课题组 · ':'')+memberNames[seat],p,seat,0,model)+
        (body || '<p>'+esc(workOf[seat])+'</p>');
}

function activeSeat(active) {
  return onTable(active)?'round-'+active.group:active?.role;
}
function renderClassroom(p) {
  if(!p) return;
  const room=p.classroom||{}, groups=schoolGroups(p);
  const button=$('classroom-open');
  button.hidden=!p.config.multi_agent && !room.phase && !room.brainstorm;
  const home=state.tab==='discussion' && isNew(p), cover=$('welcome-room');
  cover.hidden=!home || button.hidden;
  if(!cover.hidden) replaceIfChanged(cover,schoolScene(p,'',true));
  $('welcome').querySelector('h1').textContent=groups?'今天想一起研究什么？':'今天想研究什么？';
  $('welcome').querySelector('p').textContent=groups?'总组开题，各组独立研究。主研究者圆桌答辩后，一起选出最值得做的问题。':'从一个方向或疑问出发，一起读文献，找到值得研究的问题。';
  const strip=$('classroom-strip');
  strip.hidden=home || button.hidden || state.tab!=='discussion';
  if(!strip.hidden) {
    const active=room.active;
    const who=active?.group?faceFor(active.group,active.role.split('-')[1]):(roleFace[active?.role] ?? 0);
    replaceIfChanged(strip,`<button class="enter-room" data-enter-room>
      ${classmate(who,!!active && p.busy)}<span>${esc(roomActivity(p))}</span><b>${groups&&room.teams?.length?room.teams.length+' 组 · ':''}进入教室 ›</b></button>`);
  }
  const modal=$('classroom-dialog');
  if(!modal.open) return;
  const teams=room.teams||[];
  if(!state.roomSeat || !groups && /^(g\d|round)/.test(state.roomSeat) ||
      groups && teams.length && /^(g\d|round-)/.test(state.roomSeat) &&
      !findTeam(teams,state.roomSeat.match(/\d+/)?.[0])) state.roomSeat='main';
  const scene=schoolScene(p,state.roomSeat)+`<div class="room-control" role="status">${esc(roomActivity(p))}</div>`;
  const last=document.activeElement?.dataset.seat;
  replaceIfChanged($('room-scene'),scene);
  if(last&&document.activeElement?.dataset.seat!==last)
    $('room-scene').querySelector('[data-seat="'+last+'"]')?.focus({preventScroll:true});
  replaceIfChanged($('room-transcript'),speakerNote(p,state.roomSeat));
}
function selectSeat(seat,scroll=true) {
  state.roomSeat=seat;
  renderClassroom(state.project);
  const notes=$('room-transcript');
  notes.scrollTop=0;
  if(scroll && notes.clientWidth>=$('room-scene').clientWidth-2)
    notes.scrollIntoView({block:'start'});
}
function openClassroom(seat) {
  const p=state.project, room=p.classroom||{};
  if(!$('classroom-dialog').open) $('classroom-dialog').showModal();
  $('classroom-dialog').querySelector('.modal-body').scrollTop=0;
  selectSeat(seat || activeSeat(room.active) || 'main',!!seat);
}
function bindClassroom() {
  $('classroom-open').addEventListener('click',()=>openClassroom());
  $('classroom-strip').addEventListener('click',()=>openClassroom());
  $('welcome-room').addEventListener('click',e=>openClassroom(e.target.closest('[data-seat]')?.dataset.seat));
  $('mode-budget').addEventListener('click',()=>{$('mode-dialog').close();openSettings('budget');});
  $('mode-options').addEventListener('click',e=>{
    const value=e.target.closest('[data-pick-mode]')?.dataset.pickMode;
    if (!value) return;
    $('mode-dialog').close();
    configure({multi_agent:true,team_mode:value}).catch(handleError);
  });
  $('team-mode').addEventListener('change',()=>{
    $('settings-form').elements.multi_agent.checked=true;
    state.teamTab=0;
  });
  $('agent-teams').addEventListener('click',e=>{
    const team=e.target.closest('[data-team-tab]');
    if (!team) return;
    state.teamTab=Number(team.dataset.teamTab);
    renderAgents();
    $('agent-teams').querySelector('[data-team-tab="'+state.teamTab+'"]')?.focus({preventScroll:true});
  });
  $('room-scene').addEventListener('click',e=>{
    const seat=e.target.closest('[data-seat]')?.dataset.seat;
    if (!seat) return;
    selectSeat(seat);
  });
  $('room-transcript').addEventListener('click',e=>{
    const jump=e.target.closest('[data-seat]');
    if(jump) {selectSeat(jump.dataset.seat);return;}
    const team=e.target.closest('[data-seat-model]');
    if (!team || state.project.busy) return;
    $('classroom-dialog').close();
    openSettings('agents',Number(team.dataset.seatModel));
    const row=$('agent-grid').querySelector('[data-role="'+team.dataset.openRole+'"]');
    row?.scrollIntoView({block:'nearest'});
    row?.querySelector('select')?.focus({preventScroll:true});
  });
}

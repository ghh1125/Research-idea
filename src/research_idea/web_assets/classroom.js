'use strict';
// Eight original portraits share one sheet. The scene only shows real project state.
function classmate(number, speaking=false) {
  const i=Number.isInteger(number) ? number%8 : 0;
  return `<span class="npc ${speaking?'speaking ':''}portrait-${i}" aria-hidden="true"></span>`;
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
const onTable=active=>!!active?.group && ['group_exchange','group_defense','group_contribution'].includes(active.stage);
const speakersFor=p=>!p.busy?[]:(p.classroom?.speakers || (p.classroom?.active?[p.classroom.active]:[]));
const findTeam=(teams,n)=>teams.find(t=>t.number===Number(n));

function roomActivity(p) {
  const speaker=p.classroom?.active;
  if(p.stopping) return '正在保存进度';
  const speakers=speakersFor(p);
  if(speakers.length>1) {
    const groups=[...new Set(speakers.map(s=>s.group))].sort((a,b)=>a-b);
    if(groups.every(Boolean)) return '第 '+groups.join('、')+' 组正在同时工作';
    return speakers.length+' 项并行 · '+(speakers.every(s=>s.stage===speaker?.stage)?speaker.label:'总课题组独立评议');
  }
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
function councilSeats(active,selected,groups,solo=false) {
  const seat=(key,i)=>seatButton(key,(groups?'总课题组 · ':'')+memberNames[key],roleFace[key],memberNames[key],
    selected,active.some(s=>s.role===key),'judge judge-'+key);
  if(solo) return '<section class="council-seats" aria-label="仅主研究者">'+seat('main')+'</section>';
  return `<section class="council-seats" aria-label="${groups?'总课题组':'单课题组'} · 7 席">
    <div class="bench bench-leads">${['main','brainstorm','score'].map(seat).join('')}</div>
    <div class="bench bench-panel">${['prior','evidence','value','alternative'].map(seat).join('')}</div></section>`;
}
function teamZone(t,active,selected) {
  const n=t.number, prefix='g'+n, title='第 '+n+' 组', seated=selected===prefix || selected.startsWith(prefix+'-');
  const members=localRoles.map((r,i)=>seatButton(prefix+'-'+r,title+' · '+memberNames[r],faceFor(n,r),shortRole[i],
    selected,active.some(s=>s.role===prefix+'-'+r && !onTable(s)),'pupil')).join('');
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
     t.number+' 组',selected,active.some(s=>onTable(s) && s.group===t.number),
     'delegate tone-'+t.number+' pos-'+positions[size][i])).join('');
  const links=teams.flatMap(t=>t.exchanges||[]);
  const caption=!size?'分题后开始':size===1?'本组答辩':links.length?
    links.filter(t=>t.reply).length+' / '+links.length+' 已回应':'等待答辩';
  return `<section class="conference-table" aria-label="主研究者圆桌">
     <div class="table-rug"></div>
     <button type="button" class="wood-round" data-seat="roundtable" aria-pressed="${selected==='roundtable'}"
      aria-label="查看主研究者圆桌"><b>主研圆桌</b><span>${caption}</span></button>${leads}</section>`;
}
function schoolScene(p,selected='',cover=false) {
  const room=p.classroom||{}, active=speakersFor(p), teams=room.teams||[], groups=schoolGroups(p);
  const solo=!groups && p.config?.multi_agent===false;
  const title=groups?'联合研讨室':'课题组研讨室';
  const phase={drafts:'各组独立研究',reading:'按需查证原文',revision:'各组修订与评分',
    exchange:'主研究者圆桌提问',defense:'逐组答辩',joint:'共同构思',selection:'比较新题与原题',panel:'总课题组复核',complete:'总课题组综合选题'};
  const caption=groups?(teams.length?teams.length+' 组 · '+(phase[room.phase]||'已分题，等待讨论'):'总组开题后分题 · 最多 '+zones()+' 组'):'两人构思 · 四方评审 · 独立评分';
  const desks=groups?(teams.length?teams.map(t=>teamZone(t,active,selected)).join(''):
    Array.from({length:zones()},(_,i)=>waitingZone(i+1)).join('')):'';
  return `<div class="school ${groups?'large-class':'single-class'} ${cover?'school-cover':''}">
    <div class="room-ribbon"><b>${esc(title)}</b><span>${esc(caption)}</span></div>
    <div class="room-floor">
      <div class="at-front">
        <div class="board-section">${groups?'<b class="board-sign">总课题组</b>':''}
          ${councilSeats(active,selected,groups,solo)}</div>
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
    ['groups','多课题组','总组最多分 5 组，各有 7 位成员。各组主研相互质询，有新发现时共同构思，总组比较后选题。',budget(c.group_max_calls,c.group_max_seconds),[2,4,3]]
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
    <p>如果一次问答引出新解释，两位相关主研会独立提出修改和反例。总组比较新题与原题，说明哪一个更值得优先研究。</p>`;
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
    if(p.classroom.joint) text+=noteBubble('共同构思与取舍',p.classroom.joint);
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
  if(team.archived) body+='<p class="round-guide">讨论中已修改这个问题。这里保留当时的发言，当前问题请看研讨记录。</p>';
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
const recipientName=key=>({auto:'主研分派',main:'主研究者',all:'所有组'}[key] || '第 '+key.slice(1)+' 组');
// A draft is bound to its project, stage and audience. Polls must never
// silently turn a private group note into a council note or ordinary chat.
function recipientState(p,draft,address) {
  const box=p.classroom?.mailbox, keys=box?.targets || [], channel=box?.channel || '';
  const choices=p.busy?keys:['',...keys.filter(k=>k!=='main')];
  const valid=address?.project===p.id && choices.includes(address.target) &&
    (!address.target || address.channel===channel);
  const target=valid?address.target:draft?'':choices[0] || '';
  const needsChoice=!!(draft && !valid && (address?.target || p.busy));
  return {choices,target,channel,needsChoice};
}
function renderRecipients(p) {
  const el=$('recipient'), draft=$('composer').value.trim();
  const {choices,target,channel,needsChoice}=recipientState(p,draft,state.mailAddress);
  state.recipient=target;
  state.needRecipient=needsChoice;
  if(!needsChoice) state.mailAddress={project:p.id,target,channel};
  $('send-target').hidden=!choices.length || (!needsChoice && choices.length===1 && !p.busy);
  const label=needsChoice?'<option disabled value="choose">重选收件人</option>':'';
  replaceIfChanged(el,label+choices.map(k=>'<option value="'+esc(k)+'">'+
    (k?esc(recipientName(k)):'直接讨论')+'</option>').join(''));
  el.value=needsChoice?'choose':target;
  return target;
}
function addressDraft(target) {
  const p=state.project;
  state.mailAddress={project:p.id,channel:p.classroom?.mailbox?.channel||'',target};
  saveDraft(); updateControls(); $('composer').focus();
}

function speakerFace(key) {
  const match=/^g([1-5])-(.+)/.exec(key);
  return match?faceFor(+match[1],match[2]):key==='user'?7:roleFace[key]??0;
}
function speakerTitle(key) {
  const match=/^g([1-5])-(.+)/.exec(key);
  return match?'第 '+match[1]+' 组 · '+memberNames[match[2]]:key==='user'?'你':memberNames[key]||'主研究者';
}
function fieldEntries(p) {
  const room=p.classroom || {};
  const messages=(p.messages || []).map(m=>({id:m.id,time:m.time,role:m.role==='user'?'user':'main',
    text:m.display_text || m.content,chat:true,label:m.role==='user'?'发言':'回复'}));
  const status=(p.events || []).filter(e=>['error','budget','stopped','retry','search','skill','paper','recovered','gap','start'].includes(e.tag))
    .map(e=>({...e,label:headingFor(e.tag),role:'main',alert:isAlert(e)}));
  const entries=[...messages,...(room.log || []),...status].sort((a,b)=>String(a.time).localeCompare(String(b.time)));
  for(const s of speakersFor(p).slice().reverse()) entries.push({role:s.role,label:'正在进行',text:s.label,live:true});
  return entries;
}
function entryView(item,i) {
  const role=item.role||'main', seat=speakerTitle(role), receipt=item.delivered;
  const status=receipt?(receipt.length?'已带入 · '+receipt.map(speakerTitle).join('、') :
    item.pending?'已排队':'本轮未送达'):'';
  const text=String(item.text || '').trim();
  const target=role==='user'?'mine':item.alert?'warning':'';
  return `<button type="button" class="log-row ${target} ${item.live?'live':''}" data-entry="${i}" aria-label="${esc(seat+' '+item.label)}">
    ${classmate(speakerFace(role),!!item.live)}
    <span><strong>${esc(seat)}<time>${formatTime(item.time)}</time></strong>
    ${item.chat?'':'<small>'+esc(item.label)+'</small>'}
    ${text?'<span class="log-copy">'+esc(text)+'</span>':''}
    ${status?'<em>'+esc(status)+'</em>':''}
    ${item.receipts?.length?'<em>带入 '+item.receipts.length+' 条现场意见</em>':''}</span></button>`;
}
function showEntry(i) {
  const e=state.entries?.[i];
  if (!e) return;
  const title=speakerTitle(e.role)+' · '+e.label;
  if(e.chat || e.role==='user' || e.tag || e.note_id) {
    const copy=e.role==='user'?'<div class="prose verbatim">'+esc(e.text)+'</div>':'<div class="prose">'+markdown(e.text||'')+'</div>';
    const receipt=e.delivered?(e.delivered.length?'实际带入任务的成员 · '+e.delivered.map(speakerTitle).join('、'):e.pending?'意见已排队，等待下一次相关发言。':'本轮未送达，可重新发送。'):'';
    const source=e.note_id?state.entries.find(x=>x.role==='user'&&x.id===e.note_id):null;
    return openResult(title,(source?'<blockquote>'+esc(source.text)+'</blockquote>':'')+copy+(receipt?'<p>'+esc(receipt)+'</p>':''));
  }
  if(e.stage==='frame_question' && state.project.brief)return openResult('研究主张',ideaCard(state.project));
  if(e.stage==='map')return showDiscussion();
  if(['panel_brainstorm','panel_synthesis'].includes(e.stage))return openClassroom('roundtable');
  if(e.stage==='score_idea' && !e.group && state.project.brief?.score)return showScore();
  if(e.stage==='compare_ideas' && state.project.brief?.group_comparison)return showComparison();
  if(e.stage?.startsWith('group_') || e.group || e.live || e.role!=='main')return openClassroom(e.role);
  if(['read_section','read_problem_source','screen_papers','extract','skim_papers','paper_card'].includes(e.stage))
    return openLibrary('papers');
  return openLibrary('discussion');
}

function welcomeNotes() {
  return `<div class="empty-feed"><div class="guide-intro">${classmate(1)}
    <b>从哪儿开始？</b></div><p>写下你的研究方向，或从下面选一个起点。点研究员可以查看分工和发言。</p>
    <div id="suggestions">
      <button data-example="explore">${icon('compass')}探索研究方向${icon('right')}</button>
      <button data-example="refine">${icon('lamp')}打磨初步想法${icon('right')}</button>
      <button data-example="question">${icon('book')}对照已有工作${icon('right')}</button>
    </div></div>`;
}
function latestFeed() {
  const feed=$('room-feed');
  feed.scrollTop=feed.scrollHeight;
  $('recent-feed').hidden=true;
}

function renderFeed(p) {
  const feed=$('room-feed'), fresh=state.logProject!==p.id;
  const entries=fieldEntries(p);
  const last=entries.at(-1);
  const near=feed.scrollHeight-feed.scrollTop-feed.clientHeight<60, height=feed.scrollTop;
  const signature=JSON.stringify([p.id,entries,p.status,p.stage,p.can_continue,p.brief?.title,p.discussion?.questions]);
  if (signature!==state.feedKey) {
    state.logProject=p.id;
    state.entries=entries;
    state.feedKey=signature;
    const milestone=p.status==='completed' && p.brief?
      '<button data-show-idea class="log-result"><small>研究主张 · 点击阅读</small>'+esc(p.brief.title)+'</button>':
      p.can_continue && p.discussion?.questions?.length ?
      '<button data-show-stage class="log-result"><small>'+(p.stage===2?'方向讨论':'问题讨论')+' · 点击阅读</small>'+
      esc(p.discussion.questions.find(q=>q.priority)?.question || '已有 '+p.discussion.questions.length+' 个方向，一起看看。')+'</button>':'';
    const visible=entries.map(entryView).join('');
    replaceIfChanged(feed,visible+milestone || welcomeNotes());
    if(fresh||near) latestFeed();
    else {feed.scrollTop=height; $('recent-feed').hidden=false;}
  }
  const active=p.busy?p.classroom?.active:null;
  const role=active?.role || (p.busy || p.can_continue || p.status==='completed' || last?.role==='user' ? 'main' : last?.role || 'main');
  state.currentSeat=activeSeat(active) || role;
  replaceIfChanged($('dialogue-art'),classmate(speakerFace(role),!!active));
  $('speaker-open').textContent=speakerTitle(role);
  const usage=p.demo?'离线演示 · 合成材料':(p.calls || 0)+' 次调用 · '+Math.floor((p.elapsed||0)/60)+' 分钟';
  $('session-usage').textContent=usage;
  let text='想研究什么？告诉我你观察到的现象，或者一个还没想清楚的问题。';
  if (p.busy) text=roomActivity(p);
  else if (last?.alert || last?.chat) text=last.text;
  else if (p.status==='completed' && p.brief) text=p.brief.idea_card?.takeaway || p.brief.title;
  else if (p.can_continue) text=p.discussion?.questions?.find(q=>q.priority)?.question ||
    '整理了 '+(p.discussion?.questions?.length || 0)+' 个方向。可以在这里讨论，也可以点「继续」深入分析。';
  else if(last) text=last.text || last.label;
  $('dialogue-text').textContent=text;
  $('dialogue-text').title='点击查看完整内容';
}
function renderClassroom(p) {
  if(!p) return;
  const room=p.classroom||{}, groups=schoolGroups(p), teams=room.teams||[];
  if(state.sceneId!==p.id) {state.roomSeat=''; state.sceneId=p.id; $('room-scene').scrollTop=0;}
  if(!groups && /^(g\d|round)/.test(state.roomSeat) ||
     groups && teams.length && /^(g\d|round-)/.test(state.roomSeat) &&
     !findTeam(teams,state.roomSeat.match(/\d+/)?.[0])) state.roomSeat='main';
  const last=document.activeElement?.dataset.seat;
  const scene=$('room-scene');
  replaceIfChanged(scene,schoolScene(p,state.roomSeat));
  if(last&&document.activeElement?.dataset.seat!==last)
    scene.querySelector('[data-seat="'+last+'"]')?.focus({preventScroll:true});
  renderFeed(p);
  if(!$('classroom-dialog').open)return;
  replaceIfChanged($('room-transcript'),speakerNote(p,state.roomSeat));
  const group=state.roomSeat.match(/^(?:g|round-)([1-5])/);
  const recipient=group?'g'+group[1]:'main';
  const send=$('send-seat');
  send.hidden=!(room.mailbox?.targets?.includes(recipient) && (group || p.busy));
  send.dataset.recipient=recipient;
  send.textContent='发意见给'+recipientName(recipient);
}
function selectSeat(seat) {
  state.roomSeat=seat;
  renderClassroom(state.project);
  $('classroom-dialog').querySelector('.modal-body').scrollTop=0;
}
function openClassroom(seat) {
  if(!$('classroom-dialog').open) $('classroom-dialog').showModal();
  selectSeat(seat || 'main');
}
function bindClassroom() {
  const toggleLog=open=>{
    $('room-layout').classList.toggle('log-folded',!open);
    $('log-toggle').setAttribute('aria-expanded',String(open));
    if(open) latestFeed();
  };
  $('log-toggle').addEventListener('click',()=>toggleLog(true));
  $('log-close').addEventListener('click',()=>toggleLog(false));
  $('recent-feed').addEventListener('click',latestFeed);
  $('room-feed').addEventListener('scroll',event=>{
    const f=event.currentTarget;
    if(f.scrollHeight-f.scrollTop-f.clientHeight<60)$('recent-feed').hidden=true;
  });
  $('room-feed').addEventListener('click',event=>{
    const d=event.target.closest('button')?.dataset;
    if(!d)return;
    if(d.entry!==undefined)showEntry(+d.entry);
    if(d.showIdea!==undefined)openResult('研究主张',ideaCard(state.project));
    if(d.showStage!==undefined)openResult('当前讨论',discussionCard(state.project));
  });
  $('speaker-open').addEventListener('click',()=>openClassroom(state.currentSeat));
  $('dialogue-text').addEventListener('click',()=>{
    const p=state.project, last=state.entries?.at(-1);
    if(p.busy)return openClassroom(state.currentSeat);
    if(last?.chat || last?.alert)return showEntry(state.entries.length-1);
    if(p.brief && p.status==='completed')return openResult('研究主张',ideaCard(p));
    if(p.can_continue && p.discussion?.questions?.length)return openResult('当前讨论',discussionCard(p));
    if(!last)$('composer').focus();else showEntry(state.entries.length-1);
  });
  $('recipient').addEventListener('change',e=>addressDraft(e.target.value));
  $('send-seat').addEventListener('click',e=>{
    $('classroom-dialog').close(); addressDraft(e.currentTarget.dataset.recipient);
  });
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
    openClassroom(seat);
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

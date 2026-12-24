'use strict';
const $ = id => document.getElementById(id);
const state = {
  token: '', projects: [], project: null, tab: 'discussion',
  providers: [], roles: [], roomSeat:'', routing: null, catalogs: new Map(), loading: new Map(),
  busy: false, fetching: false, epoch: 0, fingerprint: '', toastTimer: null,
  connected: true, details: false, viewStates: new Map(), paperFilters: new Map(),
  groups: [], follow: new Set()
};
const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const storage = {
  get(key) { try { return localStorage.getItem('research-idea:' + key) || ''; } catch { return ''; } },
  set(key, value) { try { localStorage.setItem('research-idea:' + key, value); } catch { /* Private browsing can disable storage. */ } }
};
const modelName = id => ({'gpt-6-astra': 'GPT 6 astra', 'gpt-6.1-sol': 'GPT 6.1 sol', 'gpt-6.1-terra': 'GPT 6.1 terra', 'gpt-6-sol': 'GPT 6 sol', 'gpt-6-luna': 'GPT 6 luna'}[id] || id || '沿用配置');
const effortName = id => ({'':'沿用配置',low:'轻量 · low',medium:'标准 · medium',high:'深入 · high',xhigh:'极高 · xhigh',max:'最高 · max',ultra:'超高 · ultra',minimal:'极简 · minimal',none:'关闭 · none'}[id] || id);
const labels = {review:'课题组评议',start:'开始',search:'检索文献',paper:'找到论文',read:'阅读文献',analysis:'分析进展',skill:'研究方法',concept:'研究构思',direction:'方向讨论',problem:'问题讨论',idea:'研究主张',method:'技术方案',design:'技术构思',error:'这一步未完成',budget:'预算提醒',stopped:'已暂停',update:'本轮修改',detail:'详细分析',retry:'正在重试',recovered:'已恢复',gap:'文献获取情况',saved:'已保存',system:'研究设置'};

function inline(text) {
  // Escape each source token once; never run replacements on generated HTML.
  let result='', offset=0;
  const pattern=/`([^`]+)`|\[([^\]]+)\]\((https?:\/\/[^\s()]+(?:\([^\s()]*\)[^\s()]*)*)\)|\*\*([^*]+)\*\*|(https?:\/\/[^\s<>`()[\]]+)/g;
  for (const m of String(text).matchAll(pattern)) {
    result+=esc(text.slice(offset,m.index));
    if(m[1]) result+='<code>'+esc(m[1])+'</code>';
    else if(m[2]) result+=`<a href="${esc(m[3])}" target="_blank" rel="noopener noreferrer">${esc(m[2])}</a>`;
    else if(m[4]) result+='<strong>'+inline(m[4])+'</strong>';
    else result+=`<a href="${esc(m[5])}" target="_blank" rel="noopener noreferrer">${esc(m[5])}</a>`;
    offset=m.index+m[0].length;
  }
  return result+esc(text.slice(offset));
}
function markdown(text) {
  // Deliberately render a small Markdown subset; raw HTML is always escaped.
  const lines = String(text || '').split('\n');
  let html = '', list = '', code = false, paragraph = [], details = 0;
  const flush = () => { if (paragraph.length) { html += '<p>' + paragraph.map(inline).join('<br>') + '</p>'; paragraph = []; } };
  const closeList = () => { if (list) { html += `</${list}>`; list = ''; } };
  for (let i=0; i<lines.length; i++) {
    const line=lines[i];
    if (line.trim().startsWith('```')) { flush(); closeList(); html += code ? '</code></pre>' : '<pre><code>'; code = !code; continue; }
    if (code) { html += esc(line) + '\n'; continue; }
    // Recognize only our report's exact disclosure markup; no arbitrary HTML.
    if (line.trim()==='<details>') { flush(); closeList(); html+='<details class="report-detail">'; details++; continue; }
    const summary=line.trim().match(/^<summary>(.*)<\/summary>$/);
    if (summary && details) { flush(); closeList(); html+='<summary>'+inline(summary[1])+'</summary>'; continue; }
    if(line.trim()==='</details>' && details) { flush(); closeList(); html+='</details>'; details--; continue; }
    if (!line.trim()) { flush(); closeList(); continue; }
    if (line.includes('|') && i+1<lines.length && /^\s*\|?[\s:|-]+\|[\s:|-]*$/.test(lines[i+1])) {
      flush();closeList();const cells=s=>s.trim().replace(/^\|/,'').replace(/\|$/,'').split('|');
      html+='<div class="table-wrap"><table><thead><tr>'+cells(line).map(c=>'<th>'+inline(c.trim())+'</th>').join('')+'</tr></thead><tbody>';
      i++;
      while(i+1<lines.length && lines[i+1].includes('|') && lines[i+1].trim()){i++;html+='<tr>'+cells(lines[i]).map(c=>'<td>'+inline(c.trim())+'</td>').join('')+'</tr>';}
      html+='</tbody></table></div>';continue;
    }
    const heading = line.match(/^(#{1,4})\s+(.+)$/);
    const bullet = line.match(/^\s*(?:[-*•]|\d+[.)、])\s+(.+)$/);
    if (heading) { flush(); closeList(); const level = heading[1].length; html += `<h${level}>${inline(heading[2])}</h${level}>`; }
    else if (bullet) { flush(); const type = /^\s*\d/.test(line) ? 'ol' : 'ul'; if (list !== type) { closeList(); html += type==='ol' ? `<ol start="${parseInt(line.trim(),10)}">` : '<ul>'; list = type; } html += `<li>${inline(bullet[1])}</li>`; }
    else if (/^---+$/.test(line)) { flush(); closeList(); html += '<hr>'; }
    else if (line.startsWith('> ')) { flush(); closeList(); html += `<blockquote>${inline(line.slice(2))}</blockquote>`; }
    else { closeList(); paragraph.push(line); }
  }
  flush(); closeList(); if (code) html += '</code></pre>';
  html+='</details>'.repeat(details);
  return html;
}

async function api(path, data) {
  const options = {headers: {}, signal: AbortSignal.timeout(path.endsWith('/attachments') ? 600000 : 25000)};
  if (data !== undefined) {
    options.method = 'POST'; options.headers = {'Content-Type':'application/json', 'X-Research-Token':state.token}; options.body = JSON.stringify(data);
  }
  const response = await fetch(path, options);
  const body = await response.json();
  if (!response.ok) throw new Error(body.error || `请求失败 (${response.status})`);
  return body;
}
function notify(text, error=false) {
  clearTimeout(state.toastTimer); $('toast').textContent = text; $('toast').className = 'toast' + (error ? ' error' : ''); $('toast').hidden = false;
  state.toastTimer = setTimeout(() => { $('toast').hidden = true; }, error ? 7000 : 3500);
}
function connection(ok) {
  state.connected = ok;
  $('save-status').textContent=ok ? '本地工作空间 · 自动保存' : '连接中断';
  $('connection-dot').classList.toggle('offline',!ok); $('offline').hidden = ok;
  $('offline').textContent = '本地服务连接中断，正在重新连接。尚未发送的文字已保留。';
  updateControls();
}
function saveDraft() {
  if (!state.project) return;
  const value=$('composer').value, id=state.project.id;
  storage.set('draft:' + id,value);
  storage.set('draft-address:' + id,value?JSON.stringify(state.mailAddress || null):'');
}
function restoreDraft(id) {
  $('composer').value=storage.get('draft:' + id);
  try { state.mailAddress=JSON.parse(storage.get('draft-address:' + id) || 'null'); }
  catch { state.mailAddress=null; }
}
function resizeComposer() { $('composer').style.height='auto';$('composer').style.height=Math.min(172,Math.max(46,$('composer').scrollHeight))+'px'; }

const icon = name => `<svg class="icon" aria-hidden="true"><use href="#i-${name}"/></svg>`;
const mark = '<svg class="mini-mark" aria-hidden="true"><use href="#logo"/></svg>';
const hasTopic = p => p && (p.has_topic ?? (p.title !== '新的研究'));
const isNew = p => p && !hasTopic(p) && !p.messages.length && !p.busy && !p.stage;
const canChooseReviews = p => p && p.stage <= 2 && !p.review_notes?.length;
const matchesQuery = (query, fields) => {
  const text = fields.filter(Boolean).join(' ').toLowerCase();
  return query.trim().toLowerCase().split(/\s+/).every(word => text.includes(word));
};

// Avoid replacing keyboard focus and open menus on each status poll.
const rendered = new WeakMap();
function replaceIfChanged(el, html) {
  if (rendered.get(el) === html) return;
  el.innerHTML = html;
  rendered.set(el, html);
}
function templateText(key, draft) {
  const prompt = {
    explore: ['我想研究', '请梳理这个方向的主要思路，对比几个值得深挖的问题。'],
    refine: ['我有一个初步想法', '请帮我理清它要解决的问题、为什么重要，以及最值得追问的地方。'],
    question: ['我想弄清一个问题', '请找最接近的工作，比较它们具体解决了什么，还有什么困难。']
  }[key];
  if (!prompt) return draft;
  const text = draft.trim() ? draft : prompt[0] + '…';
  return text.trimEnd().endsWith(prompt[1]) ? draft : text + '\n\n' + prompt[1];
}
function formatTime(iso) {
  if (!iso) return '';
  const date = new Date(iso);
  return Number.isNaN(date.valueOf()) ? '' : date.toLocaleTimeString('zh-CN', {hour:'2-digit',minute:'2-digit'});
}
function title(value) {
  const line = String(value || '新的研究').trim().split('\n')[0];
  return (line.replace(/^(我想研究|我希望研究|研究方向[：:]?)\s*/, '') || line).slice(0, 90);
}
function statusLabel(p) {
  if (p.stopping) return '正在停止';
  if (p.external) return 'CLI 运行中';
  if (p.busy) return ({chat:'正在讨论',method:'技术构思中',score:'正在评阅 Idea',compare:'正在匿名比较各组原案'})[p.mode] || '研究进行中';
  if (p.method?.pending) return '可恢复技术构思';
  if (p.method?.revision) return '方案 · 第 '+p.method.revision+' 版';
  if (p.method?.concept) return '概念已澄清';
  if (p.interrupted) return '可以恢复';
  if (p.pending_message) return '待重试';
  if (p.can_continue) return '等待讨论';
  if (p.status === 'completed') return '已完成';
  return p.steps?.[p.stage]?.label || '明确方向';
}
function progressLabel(step, i) {
  const current = step.state === 'current';
  const done = step.state === 'complete';
  return `<li class="step ${done ? 'complete' : current ? 'current' : 'pending'}" ${current ? 'aria-current="step"' : ''}>
    <span class="step-marker">${done ? icon('check') : i+1}</span><span>${esc(step.label)}</span></li>`;
}
function projectRow(item, current) {
  const id = esc(item.id), name = esc(title(item.title)), pin = item.pinned ? '取消置顶' : '置顶';
  return `<div class="project-row${current ? ' active' : ''}">
    <button class="project-item" data-project="${id}" title="${esc(item.title)}" ${current ? 'aria-current="true"' : ''}>
      ${icon(item.pinned ? 'pin' : 'chat')}<span>${name}</span>
      ${item.busy ? '<i class="running-dot" aria-label="进行中"></i>' : ''}
    </button>
    <div class="project-tools">
      <button data-pin="${id}" aria-label="${pin} ${name}" title="${pin}">${icon('pin')}</button>
      <button data-archive="${id}" aria-label="删除 ${name}" title="${item.busy ? '请先停止运行' : '移至回收站'}" ${item.busy ? 'disabled' : ''}>${icon('trash')}</button>
    </div>
  </div>`;
}
function usageRow(glyph, label, used, limit, unit) {
  if (!limit) return `<div class="usage-row unmetered"><span>${icon(glyph)}${label}</span><span><b>${used}</b> ${unit} · 不限</span></div>`;
  return `<div class="usage-row"><span>${icon(glyph)}${label}</span><span><b>${used}</b> / ${limit} ${unit}</span></div>
    <progress aria-label="${label}" value="${Math.min(used,limit)}" max="${limit}"></progress>`;
}
function setSidebar(open) {
  const mobile = matchMedia('(max-width:760px)').matches;
  $('sidebar').inert = !open;
  $('workspace').inert = mobile && open;
  $('app').classList.toggle('drawer-open', mobile && open);
  $('app').classList.toggle('folded', !mobile && !open);
  $('scrim').hidden = !open || !mobile;
  $('menu').setAttribute('aria-expanded', String(open));
  if (!mobile) storage.set('sidebar',open ? 'open' : 'folded');
  if (mobile && open) $('sidebar-close').focus();
}
function showSidebar(open) {
  setSidebar(matchMedia('(max-width:760px)').matches ? open : storage.get('sidebar') === 'open');
}
function renderProjects() {
  const query = $('project-filter').value;
  const items = state.projects.filter(item => matchesQuery(query,[item.title]));
  $('project-count').textContent = items.length;
  replaceIfChanged($('project-list'), items.map(item => projectRow(item,item.id===state.project?.id)).join('') ||
    '<p class="muted small">没有找到匹配的研究。</p>');
}
function renderSidebar() {
  const p = state.project;
  if (!p) return;
  renderProjects();
  replaceIfChanged($('steps'), p.steps.map(progressLabel).join(''));
  replaceIfChanged($('usage'), p.demo ? '<p class="muted small">离线演示 · 未调用真实模型</p>' :
    usageRow('calls','模型调用',p.calls || 0,p.max_calls,'次') +
    usageRow('clock','运行时间',Math.floor((p.elapsed || 0)/60),Number((p.max_seconds/60).toFixed(2)),'分钟'));
  $('project-title').textContent = title(p.title);
  $('project-title').title = p.title;
  $('paper-count').textContent = p.paper_count || 0;
  $('stage-badge').textContent = statusLabel(p);
  $('stage-badge').classList.toggle('running',p.busy);
  document.title = title(p.title)+' · Research Idea';
}


const tags = {...labels, evidence:'原文依据', thinking:'处理进展', context:'本轮参考材料', command:'快捷操作', review:'复核意见'};
const headingFor = tag => Object.hasOwn(tags,tag) ? tags[tag] : '研究进展';
const isDialogEvent = e => !!e.role || ['direction','problem','idea','method'].includes(e.tag);
const isAlert = e => ['error','budget','stopped'].includes(e.tag);

function groupsFor(p) {
  const entries = p.messages.map(m => ({time:m.time,role:m.role,text:m.display_text || m.content}));
  for (const note of p.classroom?.log || []) {
    if(note.role==='user' || note.note_id) entries.push({...note,role:note.role==='user'?'user':'assistant',
      text:note.label+' · '+note.text});
  }
  for (const e of p.events) {
    // The live status already shows this transient preamble.
    if (e.tag === 'assistant' || (e.tag==='start' && e.text==='正在回应你的想法')) continue;
    entries.push({...e});
  }
  const tag = p.status === 'completed' ? 'idea' : p.can_continue ? (p.stage === 2 ? 'direction' : 'problem') : '';
  if (tag) {
    // CLI projects and resumed projects may have no matching Web event.
    const last = entries.findLast(e => e.tag === tag &&
      (!p.checkpoint_time || !e.time || e.time >= p.checkpoint_time));
    if (last) last.current = true;
    else if (tag === 'idea' ? (p.brief || p.report) : p.problem) {
      entries.push({time:p.checkpoint_time,tag,current:true,text:tag === 'idea' ? p.report : p.problem});
    }
  }
  if (p.method?.card) {
    const found=entries.findLast(e=>e.tag==='method' && e.text===p.method.card);
    if (found) found.current=true;
    else entries.push({time:p.method.time,tag:'method',current:true,text:p.method.card});
  }
  entries.sort((a,b) => String(a.time || '').localeCompare(String(b.time || '')));
  const groups = [];
  for (const e of entries) {
    if (isDialogEvent(e) || isAlert(e)) groups.push(e);
    else {
      if (!groups.at(-1)?.items) groups.push({items:[]});
      groups.at(-1).items.push(e);
    }
  }
  return groups;
}
function firstLine(text) {
  return String(text || '').split('\n')[0].replace(/^(#+\s*|\s*\*+\s*)/, '')
    .replace(/\[([^\]]+)\]\(https?:\/\/[^)]+\)/g,'$1').replace(/\*+/g,'').slice(0,100);
}
function activityEntry(e) {
  return `<details class="activity" data-detail="event-${esc(e.id)}" ${state.details ? 'open' : ''}>
    <summary><strong>${esc(headingFor(e.tag))}</strong><span>${esc(firstLine(e.text))}</span>${icon('down')}</summary>
    <div class="prose">${markdown(e.text)}</div></details>`;
}
function activityGroup(group, index) {
  const events = group.items;
  if (state.details) return events.map(activityEntry).join('');
  const recent = events.at(-1);
  const unique = [...new Set(events.map(e => headingFor(e.tag)))];
  const summary = events.length === 1 ? firstLine(recent.text) : unique.slice(0,4).join('、') + (unique.length>4 ? '等' : '');
  return `<button class="activity-row" data-activity="${index}">
    ${icon('stack')}<strong>${events.length === 1 ? esc(unique[0]) : '研究过程 · '+events.length+' 条'}</strong>
    <span>${esc(summary)}</span><small>查看详情</small>${icon('right')}</button>`;
}
function reviewButton(p) {
  return p.review_notes?.length ?
    `<button class="button secondary" data-review="-1">${icon('group')}<span>复核意见 · ${p.review_notes.length}</span></button>` : '';
}
function methodLabel(p) {
  if (!p || p.demo) return '';
  if (p.method?.pending) return '恢复技术构思';
  if (p.method?.card) return '技术方案 · 第 '+p.method.revision+' 版';
  if (p.can_design) return '继续构思技术方案';
  return isNew(p) ? '我已有 Idea' : '';
}
function methodButton(p) {
  const label=methodLabel(p);
  return label ? '<button class="button secondary" data-method-open '+(p.busy ? 'disabled' : '')+'>'+esc(label)+'</button>' : '';
}
function methodPanel(p, draft='') {
  const m=p.method, direct=!p.can_design && isNew(p);
  const key=esc(p.idea_key || '');
  const label=direct ? '已有的研究主张' : m?.card ? '想追问或调整哪一步？' : '补充或纠正对课题的理解（选填）';
  const preview=p.saved_idea || p.brief?.research_claim || '';
  const context=p.confirmed_version ? '已保存 Idea · 第 '+p.confirmed_version+' 版' : '将确认并保存这版 Idea';
  const previous=m?.card ? '<div class="prose">'+markdown(m.card)+'</div>'+
    '<details><summary>算法、论文依据与质询记录</summary><div class="prose">'+markdown(m.detail)+'</div></details>'+
    (m.history?'<details><summary>修订历史</summary><div class="prose">'+markdown(m.history)+'</div></details>':'') : '';
  const seed=preview?'<details '+(!m?.card?'open':'')+'><summary>'+esc(context)+'</summary><div class="prose">'+markdown(preview)+'</div></details>':'';
  const concept=m?.concept ? '<details '+(!m.card?'open':'')+'><summary>目标与概念 · 第 '+Number(m.concept_version)+' 版</summary><div class="prose">'+markdown(m.concept)+'</div></details>' : '';
  const input=m?.pending || (!direct && !m?.concept && !m?.card) ? '' :
    '<label class="field-label">'+label+'<textarea rows="4" id="method-input" maxlength="31980" placeholder="'+
    (direct?'粘贴你的 Idea，可同时写下研究条件。':'写下具体疑问，保留其他已经确认的设计。')+'">'+esc(direct?draft:'')+'</textarea></label>';
  const hint=m?.pending ? '上次中断，恢复会沿用已完成的步骤。' :
    m?.card ? '这里只修订方法。要改研究问题，请回主对话讨论。' :
    m?.concept ? '确认这里的目标和可见信息，或先提交纠正。继续时会带上这份解释。' :
    '可以先澄清技术概念，也可以直接构思。系统会先保存 Idea，再澄清目标、推导难点，按需阅读近半年顶会顶刊论文。';
  const mode=m?.pending?'resume':m?.card?'edit':direct?'direct':'start';
  const title=m?.pending?'恢复构思':m?.card?'提交意见并修订':p.confirmed_version?'开始构思技术方案':'确认并构思技术方案';
  const save=p.confirmed_version?'':'<button class="button secondary" data-method-submit="'+(direct?'save-direct':'save')+'">只保存 Idea</button>';
  const clarify=m?.pending ? '' : '<button class="button secondary" data-method-submit="'+(direct?'clarify-direct':'clarify')+'">'+(m?.concept?'修正概念':'先澄清概念')+'</button>';
  return '<section class="method-panel" data-owner="'+esc(p.id)+'" data-key="'+key+'" data-concept="'+Number(m?.concept_version||0)+'" data-revision="'+(Number(m?.revision)||0)+'">'+
    previous+seed+concept+'<p class="muted small">'+hint+'</p>'+input+'<div class="actions">'+save+clarify+
    '<button class="button primary" data-method-submit="'+mode+'">'+title+'</button></div></section>';
}
function showMethod() {
  const p=state.project;
  if (!methodLabel(p) || p.busy) return;
  openResult(p.method?.card?'技术方案与修订':'Idea → Method',methodPanel(p,$('composer').value));
}
async function submitMethod(button) {
  const mode=button.dataset.methodSubmit, p=state.project, panel=button.closest('.method-panel');
  if (state.busy || p?.busy) return;
  if (!p || panel.dataset.owner!==p.id || panel.dataset.key!==(p.idea_key || '') ||
      Number(panel.dataset.concept)!==(p.method?.concept_version || 0) ||
      Number(panel.dataset.revision)!==(p.method?.revision || 0)) {
    return notify('研究内容有更新，请重新打开技术方案。',true);
  }
  const text=$('method-input')?.value.trim() || '';
  const direct=mode==='direct' || mode.endsWith('-direct'), save=mode.startsWith('save'), clarify=mode.startsWith('clarify');
  if (clarify && p.method?.concept && !text) return notify('请先写下需要修正的地方。',true);
  if (mode==='start' && text) return notify('请先点“修正概念”，再开始构思，避免遗漏你的纠正。',true);
  if ((direct || mode==='edit') && !text) return notify(direct?'请先写下已有的 Idea。':'请先写下想讨论的技术问题。',true);
  const raw=direct?'new '+text:mode==='edit' || clarify?text:'';
  const input=clarify?('clarify '+raw).trim():raw;
  button.disabled=true;
  try {
    await action(save?'chat':'method',save?('/confirm '+input).trim():input);
    if (direct && $('composer').value.trim()===text) {
      $('composer').value=''; resizeComposer(); saveDraft(); updateControls();
    }
    if (!save) {
      $('result-dialog').close();
      if ($('library-dialog').open) $('library-dialog').close();
      notify(clarify?'正在澄清研究概念，完成后可继续构思。':'正在按这版 Idea 构思，进展可在研讨日志查看。');
    }
  } finally { button.disabled=false; }
}
function scoreButton(p) {
  if (p.status !== 'completed' || !p.brief || (p.demo && !p.brief.score)) return '';
  if (p.brief.score) return `<button class="button secondary score-link" data-show-score>Idea 评分 · ${esc(p.brief.score.overall)}/10</button>`;
  return `<button class="button secondary" data-action="score" ${p.busy ? 'disabled' : ''}>${p.busy ? '处理中…' : '给 Idea 打分 · '+(p.brief.scorer ? esc(p.brief.scorer)+' · ' : '')+'通常 1 次调用'}</button>`;
}
function comparisonButton(p) {
  if (p.status !== 'completed' || !p.brief?.group_count || p.demo) return '';
  if (p.brief.group_comparison) return '<button class="button secondary" data-show-comparison>查看原案对照</button>';
  return `<button class="button secondary" data-action="compare" ${p.busy ? 'disabled' : ''}>比较各组原案 · 通常 1 次调用</button>`;
}
function showComparison() {
  const {brief,busy,demo}=state.project;
  const c=brief?.group_comparison;
  if (!c) return;
  openResult('各组原案对照',`<p class="muted small">${esc(c.model)} · 匿名比较 ${esc(brief.group_count)} 组答辩前的主张，评分员看不到旧分数和圆桌结论。</p>
    <div class="prose review-items"><section class="claim"><strong>优先追问 · ${esc(c.priority)}</strong>${markdown(c.reason)}</section>
      <h3>如果成立，影响最大 · ${esc(c.upside)}</h3>${markdown(c.upside_reason)}
      <h3>什么会改变选择</h3>${markdown(c.switch_if)}
      <h3>各组的收获、风险和依据</h3>
      ${c.findings.map(f=>`<details class="report-detail"><summary>第 ${esc(f.number)} 组 · ${inline(f.question)}</summary>
        ${markdown(f.gain)}<h4>风险</h4>${markdown(f.risk)}${sources(f.sources)}</details>`).join('')}</div>
    ${!demo && brief.can_recompare ? `<button class="button secondary" data-action="compare" ${busy ? 'disabled' : ''}>用 ${esc(brief.scorer)} 重新比较 · 通常 1 次调用</button>` : ''}`);
}
function sources(items) {
  return items?.length ? '<ul class="prose sources">'+items.map(s=>'<li>'+inline(s)+'</li>').join('')+'</ul>' : '';
}
function judgmentPanel(a, question, key, role='主研究者') {
  if (!a?.level) return '';
  const draft=`关于「${question}」，我想追问${role}的判断「${a.judgment}」\n最拿不准的是「${a.assumption}」\n哪些依据支持这一步？如果它不成立，你还会作出同样的判断吗？`;
  const canDiscuss=state.project && !state.project.demo && !state.project.busy && (state.project.can_continue || state.project.status==='completed');
  return `<details class="judgment" data-detail="judgment-${esc(key)}">
    <summary>为什么这样判断 <span>${esc(a.level)}${a.impact ? ' · '+esc(a.impact) : ''}</span>${icon('down')}</summary>
    <div class="prose">
      ${markdown(a.judgment)}
      <h4>依据是什么</h4>${markdown(a.basis)}${sources(a.sources)}
      <h4>最拿不准的地方</h4>${markdown(a.assumption)}
      <h4>什么会改变判断</h4>${markdown(a.revisit_if)}
      ${canDiscuss ? `<button class="button secondary" data-followup="${esc(draft)}">追问这条判断 · 放入草稿</button>` : ''}
    </div></details>`;
}
function discussionCard(p) {
  const d = p.discussion, direction = d.kind === 'direction';
  const heading = d.focused ? (direction ? '从哪些角度理解你的问题？' : '你的问题还可以怎样深入？')
    : (direction ? '哪些方向值得深入？' : '哪个问题最值得优先研究？');
  return `<div class="discussion-card">
    <div class="question-heading"><h2>${heading}</h2>${reviewButton(p)}</div>
    <details class="context-block" data-detail="context-${p.stage}">
      <summary>${icon('book')}研究背景与现有方法${d.approaches?.length ? ' · '+d.approaches.length+' 条思路' : ''}${icon('down')}</summary>
      <div class="prose">${markdown(d.background)}
        ${(d.approaches || []).map(a => `<h3>${inline(a.name)}</h3>${markdown(a.principle)}${markdown(a.progress)}${sources(a.sources)}`).join('')}
      </div>
    </details>
    ${d.questions.map((q,i) => `<details class="question${q.priority ? ' priority' : ''}" data-detail="question-${p.stage}-${i}" ${d.questions.length===1 ? 'open' : ''}>
      <summary><span class="ordinal">${i+1}</span><span>${inline(q.question)}</span>${q.priority ? '<small>优先</small>' : ''}${icon('down')}</summary>
      <div class="prose">
        ${q.priority ? '<h4>为什么优先选它</h4>'+markdown(q.priority) : ''}
        ${q.reason ? '<h4>为什么值得研究</h4>'+markdown(q.reason) : ''}
        ${q.decision?.level ? judgmentPanel(q.decision,q.question,'question-'+i) :
          q.decision ? '<h4>复核后的判断</h4>'+markdown(q.decision.judgment) : ''}
        ${q.sources?.length ? '<h4>最接近的工作</h4>'+sources(q.sources) : ''}
      </div>
    </details>`).join('')}
    <div class="actions"><button class="button secondary" data-discussion>${icon('doc')}${direction ? '查看方向与依据' : '查看完整论证'}</button></div>
  </div>`;
}
function ideaCard(p) {
  const b=p.brief, c=b.idea_card || {...b,idea:b.research_claim};
  const sections=[['background','背景'],['existing_methods','现有方法'],
    ['problem','我们发现的潜在问题'],['motivation','研究动机'],['idea','我们的 Idea']];
  return `<div class="discussion-card idea-card"><h2>${inline(b.title)}</h2>
    ${sections.filter(([key])=>c[key]).map(([key,label])=>
      `<section><h3>${label}</h3><p>${inline(c[key])}</p></section>`).join('')}
    ${c.takeaway ? `<blockquote class="claim"><strong>核心猜想</strong>${inline(c.takeaway)}</blockquote>` : ''}
    ${judgmentPanel(b.assessment,b.title,'claim')}
    <div class="actions"><button class="button secondary" data-full-report>${icon('doc')}查看完整报告</button>${methodButton(p)}${scoreButton(p)}${comparisonButton(p)}${reviewButton(p)}</div></div>`;
}
function messageCard(p, e, i) {
  const user = e.role === 'user';
  const label = user ? '你' : e.tag ? headingFor(e.tag) : 'Research Idea';
  let body;
  if (e.current && e.tag === 'method') {
    body='<div class="prose">'+markdown(e.text)+'</div>'+methodButton(p);
  } else if (e.current && e.tag === 'idea' && p.brief) {
    body = ideaCard(p);
  } else if (e.current && e.tag !== 'idea' && p.discussion?.questions?.length) {
    body = discussionCard(p);
  } else if (e.tag && !e.current && e.text.length > 500) {
    body = `<button class="button secondary" data-activity="${i}">${icon('history')}查看当时的${esc(label)}</button>`;
  } else {
    body = `<div class="prose">${user ? esc(e.text) : markdown(e.text)}</div>`;
  }
  return `<article class="message ${user ? 'user' : 'assistant'}" ${e.current ? 'data-current' : ''}>
    <div class="message-heading">${user ? '' : mark}<span>${esc(label)}</span><time>${formatTime(e.time)}</time></div>${body}</article>`;
}
function timeline(p) {
  const groups = groupsFor(p);
  state.groups = groups;
  if (!groups.length) return p.busy ? '' :
    emptyPanel('chat','从这里开始讨论','可以补充想法，也可以开始文献调研。');
  return groups.map((e,i) => {
    if (e.items) return activityGroup(e,i);
    if (isAlert(e)) return `<div class="notice"><strong>${esc(headingFor(e.tag))}</strong><div class="prose">${markdown(e.text)}</div></div>`;
    return messageCard(p,e,i);
  }).join('');
}
function showActivity(i) {
  const group = state.groups[i];
  if (!group) return;
  if (!group.items) return showResult(headingFor(group.tag),group.text);
  const events = group.items;
  if (events.length === 1) return showResult(headingFor(events[0].tag),events[0].text);
  const choices = [...new Set(events.map(e => e.tag))];
  // This dialog is a snapshot. New events must not move a record being read.
  state.activity = events;
  openResult('研究过程 · '+events.length+' 条',
    `<div class="filters"><label class="search-field">${icon('search')}<input id="activity-query" type="search" placeholder="搜索过程记录" aria-label="搜索过程记录"></label>
      <select id="activity-type" aria-label="记录类别"><option value="">所有类别</option>${choices.map(tag =>
        `<option value="${esc(tag)}">${esc(headingFor(tag))}</option>`).join('')}</select></div><div id="activity-list"></div>`);
  $('activity-query').addEventListener('input',filterActivity);
  $('activity-type').addEventListener('change',filterActivity);
  filterActivity();
}
function filterActivity() {
  const tag = $('activity-type').value;
  const events = state.activity.filter(e => (!tag || e.tag === tag) &&
    matchesQuery($('activity-query').value,[headingFor(e.tag),e.text]));
  $('activity-list').innerHTML = events.map(activityEntry).join('') || '<p class="muted">没有匹配的记录。</p>';
  if (events.length === 1) $('activity-list').querySelector('details').open = true;
}
function followupButton(question, point, revise=false) {
  if (!point || state.project.demo || !(state.project.can_continue || state.project.status === 'completed')) return '';
  const draft = revise
    ? `关于「${question}」，评分中有一条建议「${point}」。请对照论文判断这条建议是否成立。若有帮助，请围绕我原来的目标修改问题和动机，并告诉我具体改了哪里。`
    : `关于「${question}」，复核中有一条意见「${point}」。这点的依据是什么？它会怎样改变我们的问题或动机？`;
  return `<div class="actions"><button class="button secondary" data-followup="${esc(draft)}">${revise ? '把修改建议带回草稿' : '带回讨论，编辑后发送'}</button></div>`;
}
function useFollowup(text) {
  const input=$('composer'), draft=input.value.trimEnd();
  if (draft.trimStart().startsWith('/')) return notify('输入框里有未发送的命令，请先处理。');
  const combined=draft.endsWith(text) ? draft : [draft,text].filter(Boolean).join('\n\n');
  if (combined.length>32000) return notify('草稿太长，请先缩短输入框里的内容。');
  $('result-dialog').close();
  input.value=combined; saveDraft(); setTab('discussion'); resizeComposer();
  input.focus(); input.setSelectionRange(combined.length,combined.length);
}
function reviewItems(items, body) {
  return items.map((item,i) => `<details class="report-detail" ${i===0?'open':''}>
    <summary>${inline(item.question)}</summary>${body(item)}</details>`).join('');
}
function showReviews(index) {
  const p = state.project, notes = p.review_notes || [];
  const decisions = (p.discussion?.questions || []).filter(q=>q.decision)
    .sort((a,b)=>Number(b.decision.included)-Number(a.decision.included));
  const tabs = notes.map((n,i)=>({label:n.label,i}));
  if (decisions.length) tabs.unshift({label:'取舍',i:-1});
  if (!tabs.length) return;
  if (!tabs.some(t=>t.i===index)) index=tabs[0].i;
  const note=notes[index];
  let body;
  if (index===-1) {
    body=reviewItems(decisions,({question,decision:d})=>d.level ?
      (d.issue ? '<h4>争议在哪</h4>'+markdown(d.issue) : '')+judgmentPanel(d,question,'decision') : `
      <h4>争议在哪</h4>${markdown(d.issue)}
      <h4>如何取舍</h4>${markdown(d.judgment)}
      <h4>什么会改变判断</h4>${markdown(d.revisit_if)}
      ${sources(d.sources)}${followupButton(question,d.issue)}`);
  } else if (note.findings?.length) {
    body=`<p class="muted">选题时的意见 · ${esc(note.task)}</p>${markdown(note.insight)}
      ${reviewItems(note.findings,f=>markdown(f.body)+(f.assessment ?
        judgmentPanel(f.assessment,f.question,'review',note.label+'复核') : followupButton(f.question,f.challenge)))}`;
  } else body=markdown(note.text);
  openResult('选题复核',
    `<div class="review-nav">${tabs.map(t =>
      `<button data-review="${t.i}" aria-pressed="${index===t.i}">${esc(t.label)}</button>`).join('')}</div>
      ${note?.model ? `<p class="muted small">复核模型 · ${esc(note.model)}</p>` : ''}
      <div class="prose review-items">${body}</div>`);
}
function showScore() {
  const b=state.project.brief, s=b?.score;
  if (!s) return;
  openResult('Idea 评分',`<div class="score-total"><strong>${esc(s.overall)}<small> / 10</small></strong>
    <div class="prose">${markdown(s.rationale)}</div></div>
    <p class="muted">${s.model ? '评分模型 · '+esc(s.model) : '独立评阅这版主张'}。总分衡量选题潜力，判断把握只针对给分理由。</p>
    ${s.learning?.length ? `<div class="prose review-items"><h3>研究这个问题能学到什么</h3>
      ${s.learning.map(item=>`<h4>${esc(item.label)}</h4>${markdown(item.text)}`).join('')}</div>` : ''}
    ${judgmentPanel(s.assessment,b.title,'grade','评分者')}
    ${!state.project.demo && s.can_regrade ? `<button class="button secondary" data-action="score" ${state.project.busy ? 'disabled' : ''}>用 ${esc(b.scorer)} 重新评分 · 通常 1 次调用</button>` : ''}
    <div class="prose review-items">
      <h3>最值得改的一点</h3>${markdown(s.improvement)}${followupButton(b.title,s.improvement,true)}
      <h3>最强异议</h3>${markdown(s.objection)}${followupButton(b.title,s.objection)}
      ${s.dimensions.map(d=>`<section class="score-part"><h4>${esc(d.label)}<span>${esc(d.score)}/10</span></h4>
        <progress aria-label="${esc(d.label)}" value="${esc(d.score)}" max="10"></progress>${markdown(d.reason)}</section>`).join('')}
      ${s.comparisons.length ? '<h3>与最接近的工作对照</h3>' : ''}
      ${s.comparisons.map(c=>`<p>${inline(c.citation)} · ${esc(c.basis)}</p>
        ${c.overlap ? '<h4>已有进展</h4>'+markdown(c.overlap) : ''}
        ${c.difference ? '<h4>具体差别</h4>'+markdown(c.difference) : ''}${sources(c.locations)}`).join('')}
    </div>`);
}


function emptyPanel(symbol, heading, text) {
  return `<section class="empty-panel">${icon(symbol)}<h2>${esc(heading)}</h2><p>${esc(text)}</p>
    <button class="button secondary" data-tab="discussion">回到讨论</button></section>`;
}
const authorLine = paper => Array.isArray(paper.authors) ? paper.authors.join(', ') : paper.authors || '';
const paperKinds = {full_text:'有正文',abstract:'有摘要',notes:'导入文本'};
function readingIndex(p) {
  const notes = new Map((p.literature_landscape?.notes || []).map(n => [n.paper_id,n]));
  const refs = new Map();
  for (const ref of p.evidence) {
    if (!refs.has(ref.paper_id)) refs.set(ref.paper_id,[]);
    refs.get(ref.paper_id).push(ref);
  }
  return p.papers.map(paper => {
    const note = notes.get(paper.id);
    const evidence = refs.get(paper.id) || [];
    const fields = [paper.title,paper.venue,paper.year,authorLine(paper),paper.abstract,
      note?.approach,note?.problem,note?.claimed_progress,note?.conditions,note?.connection,
      note?.reading_question,...evidence.map(r => r.quote || r.statement)];
    return {paper,note,evidence,fields};
  });
}
function matchingPapers(index, query, kind) {
  return index.filter(({paper,note,evidence,fields}) =>
    (!kind || (kind === 'notes' && note) || (kind === 'evidence' && evidence.length) ||
      (kind === 'full' && paper.content_kind === 'full_text')) && matchesQuery(query,fields));
}
function paperMeta({paper,note,evidence}) {
  const venue = [paper.venue,paper.year].filter(Boolean).join(' · ');
  return `<div class="paper-meta">${venue ? '<strong>'+esc(venue)+'</strong>' : ''}
    <span>${paperKinds[paper.content_kind] || '题录'}</span>${note ? '<span>泛读笔记</span>' : ''}
    ${evidence.length ? '<span>'+evidence.length+' 条原文依据</span>' : ''}</div>`;
}
function paperLink(paper) {
  if (paper.citation) return inline(paper.citation) + (paper.citation.startsWith('[') ? icon('out') : '');
  return /^https?:\/\//i.test(paper.url || '') ?
    `<a href="${esc(paper.url)}" target="_blank" rel="noopener noreferrer">${esc(paper.title)}</a>` : esc(paper.title);
}
function paperCard(item) {
  const {paper,note} = item;
  const line = note?.connection || note?.problem || paper.abstract || authorLine(paper);
  return `<article class="paper-card"><div>${paperMeta(item)}
    <h3>${paperLink(paper)}</h3>${line ? `<p>${esc(line)}</p>` : ''}</div>
    <button class="button secondary" data-paper="${esc(paper.id)}" aria-label="查看详情 ${esc(paper.title)}">详情 ${icon('right')}</button></article>`;
}
function paperList() {
  const f = state.paperFilters.get(state.project.id) || {};
  const filtered = matchingPapers(state.readings,f.query || '',f.kind);
  $('paper-total').textContent = filtered.length+' / '+state.readings.length+' 篇';
  $('paper-results').innerHTML = filtered.map(paperCard).join('') ||
    '<div class="empty-panel"><p>没有符合条件的文献。</p><button class="button secondary" data-reset-papers>清空筛选</button></div>';
}
function updatePaperFilter(clear=false) {
  const query = clear ? '' : $('paper-query').value, kind = clear ? '' : $('paper-kind').value;
  state.paperFilters.set(state.project.id,{query,kind});
  if (clear) { $('paper-query').value=''; $('paper-kind').value=''; }
  paperList();
  $('scroll-region').scrollTop=0;
}
function renderPapers(p) {
  state.readings = readingIndex(p);
  if (!state.readings.length) {
    $('content').innerHTML = emptyPanel('book','还没有文献','开始调研或通过输入框旁的“＋”导入论文后，可在这里查看来源与依据。');
    return;
  }
  const notes = state.readings.filter(item => item.note).length;
  const full = state.readings.filter(item => item.paper.content_kind==='full_text').length;
  if (!$('paper-query')) {
    $('content').innerHTML = `<div class="panel-heading"><h2>研究文献</h2><span id="paper-counts"></span></div>
      <div class="filters">
        <label class="search-field">${icon('search')}<input type="search" id="paper-query" aria-label="搜索文献" placeholder="搜索标题、作者、会议、摘要、笔记…"></label>
        <select id="paper-kind" aria-label="筛选文献">
          <option value="">全部文献</option><option value="notes">有泛读笔记</option>
          <option value="full">有正文</option><option value="evidence">有原文依据</option>
        </select><span id="paper-total" role="status"></span>
      </div><div id="paper-results"></div>`;
    $('paper-query').addEventListener('input',()=>updatePaperFilter());
    $('paper-kind').addEventListener('change',()=>updatePaperFilter());
  }
  const saved = state.paperFilters.get(p.id);
  $('paper-query').value = saved?.query || '';
  $('paper-kind').value = saved?.kind || '';
  $('paper-counts').textContent = `${notes} 篇有泛读笔记 · ${full} 篇有正文 · ${p.evidence.length} 条原文依据`;
  paperList();
}
function showPaper(id) {
  const item = state.readings.find(r=>r.paper.id===id);
  if (!item) return;
  const {paper,note,evidence} = item;
  openResult('文献详情', `<article class="paper-detail">
    ${paperMeta(item)}<h3>${paperLink(paper)}</h3><p class="muted small">${esc(authorLine(paper))}</p>
    ${note ? skimDetails(id,state.project.literature_landscape) : ''}
    ${paper.abstract ? `<details ${note ? '' : 'open'}><summary>摘要</summary><p>${esc(paper.abstract)}</p></details>` : ''}
    ${evidence.map((e,i)=>`<details><summary>原文依据 ${i+1}${e.page ? ' · 第 '+esc(e.page)+' 页' : ''}</summary>
      <div class="prose">${markdown(e.display_text || e.quote || e.statement || '')}</div></details>`).join('')}
    ${paper.text_excerpt ? `<details><summary>${paper.content_kind==='full_text' ? '正文' : '导入文本'}节选</summary>
      <div class="prose">${markdown(paper.text_excerpt)}</div><small>最多展示前 8000 字，完整材料保存在项目中。</small></details>` : ''}
    </article>`);
}
function reportText(p) {
  if (p.report) return p.report;
  if (p.brief) {
    const b = p.brief, a=b.assessment;
    const sections = [['背景',b.background],['现有方法',b.existing_methods],['重要问题',b.problem],
      ['研究动机',b.motivation],['研究主张',b.research_claim],['为什么优先',b.why_priority],
      ['从哪里入手',b.why_tractable],
      ...(a ? [['关键判断 · '+a.level,a.judgment],['为什么这样判断',[a.basis,...a.sources].join('\n\n')],
        ['最拿不准的地方',a.assumption],['什么会改变判断',a.revisit_if]] : []),
      ['相关论文',b.sources.join('\n\n')]];
    return ['# '+b.title,...sections.filter(([,text])=>text).map(([name,text])=>'## '+name+'\n\n'+text)].join('\n\n');
  }
  return p.stage >= 2 && p.status !== 'completed' ? p.problem : '';
}
function renderReport(p) {
  const b = p.brief;
  const body = reportText(p);
  if (!b && p.saved_idea) return '<div class="prose">'+markdown(p.saved_idea)+'</div>'+methodButton(p);
  if (!b && !body) return emptyPanel('doc','研究主张将在这里生成','讨论方向和问题后，可以在这里查看研究主张和论文依据。');
  const parts = [['background','背景'],['existing_methods','现有方法'],['problem','重要问题'],
    ['motivation','研究动机'],['why_priority','为什么优先研究这个问题'],['why_tractable','从哪里入手，为什么有希望']];
  const argument = b ? `<article class="report-article">
    <h1>${inline(b.title)}</h1>${b.model ? `<p class="muted small">主研究者 · ${esc(b.model)}</p>` : ''}
    <div class="claim prose">${markdown(b.research_claim)}</div>
    ${judgmentPanel(b.assessment,b.title,'claim')}
    ${parts.filter(([key]) => b[key]).map(([key,label]) => `<h2>${label}</h2><div class="prose">${markdown(b[key])}</div>`).join('')}
    ${b.sources.length ? '<h2>相关论文</h2>'+sources(b.sources) : ''}
  </article>` : `<div class="prose report-prose">${markdown(body)}</div>`;
  return `<div class="panel-heading">
    <h2>${p.status === 'completed' ? '研究主张' : '当前讨论稿'}</h2>
    <div class="actions report-tools">${methodButton(p)}${scoreButton(p)}${comparisonButton(p)}${reviewButton(p)}
      ${b && body ? '<button class="button secondary" data-full-report>完整报告</button>' : ''}
      ${body ? '<button class="button secondary" data-download="report">'+icon('save')+'导出 Markdown</button>' : ''}
    </div></div>${argument}<button class="button secondary" data-tab="discussion">回到讨论</button>`;
}
function rememberView() {
  const key=$('content').dataset.view;
  if(key) state.viewStates.set(key,{scroll:$('scroll-region').scrollTop,open:new Map([...$('content').querySelectorAll('details[data-detail]')].map(el=>[el.dataset.detail,el.open]))});
}

function trackScroll() {
  const region = $('scroll-region');
  const remaining = region.scrollHeight-region.clientHeight-region.scrollTop;
  $('jump-latest').hidden = state.tab!=='discussion' || remaining < 160;
}
function readLatest(region) {
  const last = $('content').lastElementChild;
  const target = last?.matches('.notice') ? last : $('content').querySelector('.message:last-of-type');
  const top = target && target.getBoundingClientRect().top-region.getBoundingClientRect().top;
  // Long answers start at their heading. Short messages settle at the bottom.
  region.scrollTop = target ? region.scrollTop+top-12 : region.scrollHeight;
  trackScroll();
}
function renderContent(force=false) {
  const p = state.project;
  if (!p || !$('library-dialog').open) return;
  const viewKey = p.id+':'+state.tab;
  const discussion = state.tab==='discussion';
  const region = $('scroll-region'), content = $('content');
  const signature = JSON.stringify([viewKey,p.busy,p.status,p.stage,p.can_continue,p.checkpoint_time,
    p.method?.time,p.method?.pending,p.method?.concept_version,p.confirmed_version,
    discussion ? [p.messages,p.events,p.discussion,p.brief,p.review_notes] :
    state.tab==='papers' ? [p.papers,p.evidence,p.literature_landscape] :
    state.tab==='report' ? [p.report,p.problem,p.brief,p.review_notes] : p.memory]);
  if (!force && signature===state.fingerprint) return;
  state.fingerprint=signature;
  const nearBottom = region.scrollHeight-region.scrollTop-region.clientHeight < 100;
  const changed = content.dataset.view !== viewKey;
  rememberView();
  const previous = state.viewStates.get(viewKey);
  if (discussion) content.innerHTML = timeline(p);
  else if (state.tab==='papers') renderPapers(p);
  else if (state.tab==='report') content.innerHTML = renderReport(p);
  else content.innerHTML = `<div class="panel-heading"><h2>研究要点</h2><span>持续要求、当前意见与修改理由</span></div>
    <div class="prose report-prose">${markdown(p.memory)}</div><button class="button secondary" data-tab="discussion">回到讨论</button>`;
  content.dataset.view = viewKey;
  for (const [i,el] of [...content.querySelectorAll('details')].entries()) {
    el.dataset.detail ||= 'disclosure-'+i;
    if (previous?.open.has(el.dataset.detail)) el.open=previous.open.get(el.dataset.detail);
  }
  const requested = state.follow.has(p.id);
  if (discussion && (requested || (changed ? !previous : nearBottom))) {
    if (p.busy) region.scrollTop=region.scrollHeight;
    else {
      readLatest(region);
      state.follow.delete(p.id);
    }
  } else region.scrollTop = previous?.scroll || 0;
  trackScroll();
}
// A catalogue belongs to one project and connection. Late replies can only
// refresh matching menus and never choose a model or change a saved setting.
const catalogKey = backend => state.project.id + '/' + backend;
const catalogFor = backend => state.catalogs.get(catalogKey(backend));
const provider = backend => state.providers.find(p=>p.id===backend);
const usesCLI = backend => ['codex','claude','antigravity'].includes(backend);
function fetchCatalog(backend, refresh=false) {
  const p=state.project, key=catalogKey(backend);
  if (state.loading.has(key)) return state.loading.get(key);
  if (!refresh && state.catalogs.has(key)) return Promise.resolve(state.catalogs.get(key));
  const request=backend==='codex' && p.server_codex ?
    api('/api/models?backend=codex'+(refresh?'&refresh=1':'')) :
    api('/api/projects/'+encodeURIComponent(p.id)+'/models',{backend,refresh});
  const pending=request.catch(error=>({models:[],error:error.message})).then(data=>{
    state.loading.delete(key);
    const old=state.catalogs.get(key);
    if (data.error && !data.models?.length && old?.models.length) {
      data={...data,models:old.models,error:data.error+' 保留上次读取的列表。'};
    }
    state.catalogs.set(key,data);
    if (state.project?.id===p.id) {
      if (state.project.config.backend===backend) renderModels();
      if (state.routing?.id===p.id) renderAgents();
    }
    return data;
  });
  state.loading.set(key,pending);
  return pending;
}
function modelOptions(choice) {
  const options = (catalogFor(choice.backend)?.models || []).map(m=>m.id);
  if (choice.model) options.push(choice.model);
  if (usesCLI(choice.backend)) options.unshift('');
  return [...new Set(options)];
}
function levelsFor(choice) {
  const levels=catalogFor(choice.backend)?.models.find(m=>m.id===choice.model)?.levels;
  return levels?.length ? levels : provider(choice.backend)?.levels || [];
}
function renderModels() {
  if (!state.project) return;
  const cfg = state.project.config;
  if (usesCLI(cfg.backend) && !catalogFor(cfg.backend)) fetchCatalog(cfg.backend);
}
function nextStep(p) {
  if (!p || p.busy) return null;
  if (p.pending_message) return ['retry','上一条讨论未完成','重试消息'];
  if (p.can_continue) return p.stage===2 ?
    ['continue','方向讨论','继续深入分析'] : ['continue','问题讨论','继续整理主张'];
  if (!hasTopic(p) && !p.stage) return null;
  if (p.status==='completed') return null;
  return p.stage===0 ? ['run','方向明确后就可以开始','开始文献调研'] : ['run','已保留完成的步骤','恢复研究'];
}
function updateControls() {
  const p = state.project, busy = !!(p?.busy || state.busy), draft = $('composer').value.trim();
  const target = p ? renderRecipients(p) : '';
  $('send').disabled = !p || p.demo || state.busy || (!draft.startsWith('/') && (state.needRecipient || p.busy && !target || target && [...draft].length>2000)) || !state.connected || !draft;
  $('new-project').disabled = state.busy || !state.connected;
  $('attachment-open').disabled = !p || p.demo || busy || !state.connected;
  $('settings-open').disabled = !p || state.busy;
  $('new-scroll').disabled = $('new-project').disabled;
  $('records-open').disabled = !p || state.busy || !state.connected;
  if (!p) return;
  $('composer-area').hidden=false;
  const entry=$('method-open'), label=methodLabel(p);
  entry.textContent=label;
  entry.hidden=!label || p.busy;
  entry.disabled=busy || !state.connected;
  $('composer-form').hidden=!!p.demo;
  $('composer-hints').hidden=!!p.demo;
  $('composer').placeholder = target ? '补充线索或纠正判断…' : p.busy ? '运行中也可以先写下想法，完成后再发送…' :
    isNew(p) ? '输入研究方向、具体问题，或一段初步想法…' : '继续追问、纠正，或补充你的想法…';
  const next = nextStep(p);
  let hint = p.busy ? '运行中可先写草稿。' :
    p.can_continue ? '发消息只讨论当前步骤，点击“继续”才推进。' :
    p.status==='completed' ? '可以继续发消息修改研究主张。' :
    p.stage ? '发消息可补充意见，恢复研究后继续。' : '发送先讨论方向，确认后再开始文献调研。';
  if (next && draft && next[0]!=='retry') hint='有未发送的意见，发送或清空后再推进。';
  if(!p.busy && p.method?.card && !draft) hint='点“技术方案”追问方法，主对话讨论研究问题。';
  if(target) hint=target==='auto'?'主研分派给相关组，下一次发言起生效。':'本阶段的后续讨论会收到这条意见。';
  if(target && [...draft].length>2000) hint='现场意见限 2000 字，请分次发送。';
  if(state.needRecipient && !draft.startsWith('/')) hint=p.busy&&!p.classroom?.mailbox?.targets?.length?
    '草稿已保留，当前环节暂不接收意见。':'草稿已保留，请重新选择发给谁。';
  $('discussion-hint').textContent=hint;
  $('run-status').hidden = !p.busy;
  if (p.busy) {
    const latest = p.events.findLast(e => ['search','read','analysis','concept','thinking','retry','start'].includes(e.tag));
    const description = p.stopping ? '正在停止并保留已完成的进度…' : p.external ? '此研究正在命令行中运行' :
      firstLine(latest?.text) || '正在处理';
    replaceIfChanged($('run-status'),`<span class="spinner"></span><span class="status-copy">${esc(description)}</span>
      ${p.external ? '' : `<button class="stop-button" data-action="stop" ${p.stopping || state.busy ? 'disabled' : ''}>停止运行</button>`}`);
  }
  let html='';
  if (p.demo) {
    html='<span>离线演示 · 合成材料，点人物回看讨论</span><button type="button" class="button primary" data-new-research>新建研究</button>';
  } else if (next) {
    const [mode,label,button]=next;
    const blocked=state.busy || !state.connected || (mode!=='retry' && draft);
    html=`<span>${esc(label)}</span>${p.can_continue ? '<button class="text-button" data-discussion>查看详情</button>' : ''}
      <button class="button primary" data-action="${mode}" ${blocked?'disabled':''}>${button}${icon('go')}</button>`;
  }
  replaceIfChanged($('next-action'),html);
}
function render(force=false) {
  renderSidebar(); renderModels(); updateControls(); renderContent(force); renderClassroom(state.project);
}
async function selectProject(ident) {
  saveDraft();
  state.busy = true; updateControls();
  try {
    const p = await api('/api/projects/' + encodeURIComponent(ident)+'?compact=1');
    state.project = p; state.tab = 'discussion'; storage.set('selected', ident);
    restoreDraft(ident);
    resizeComposer();
    setTab('discussion'); showSidebar(false); renderSidebar(); renderModels();
  } finally { state.busy = false; updateControls(); }
}
async function refresh(immediate=false) {
  if (!immediate && (state.fetching || state.busy)) return;
  const epoch = ++state.epoch;
  state.fetching = epoch;
  const ident = state.project?.id;
  try {
    if (!state.connected) state.token=(await api('/api/session')).token;
    const [list,p] = await Promise.all([api('/api/projects'),ident ? api('/api/projects/'+encodeURIComponent(ident)+'?compact=1') : Promise.resolve(null)]);
    if (epoch!==state.epoch || ident!==state.project?.id || (!immediate && state.busy)) return;
    state.projects = list.projects; if (p) state.project = p;
    connection(true); render();
  } catch {
    if (epoch===state.epoch && ident===state.project?.id) connection(false);
  } finally {
    if (state.fetching===epoch) state.fetching = false;
  }
}
async function createProject() {
  saveDraft(); state.busy = true; updateControls();
  try {
    const p = await api('/api/projects', state.project ? {inherit:state.project.id} : {});
    $('project-filter').value='';
    state.project=p;
    state.projects.unshift(p);
    storage.set('selected',p.id);
    $('composer').value='';
    setTab('discussion'); renderSidebar(); renderModels(); showSidebar(false);
    $('composer').focus();
  } finally { state.busy = false; updateControls(); }
}
function savedNotice(values, config) {
  if (values.agent_models && Object.keys(config.agent_models || {}).length) {
    return config.multi_agent ? '模型分工已保存，自动复核已开启。' :
      '模型分工已保存。自动复核已关闭，可在设置中开启。';
  }
  if ('multi_agent' in values) {
    return config.multi_agent ? '已开启独立构思、选题复核与评分' : '已关闭多 Agent 复核';
  }
  return '设置已保存';
}
async function configure(values) {
  if (!state.project || state.busy) return;
  state.epoch++;
  state.busy = true; updateControls();
  try {
    state.project = await api('/api/projects/'+state.project.id+'/settings', values);
    render();
    notify(savedNotice(values, state.project.config));
  }
  finally { state.busy = false; updateControls(); }
}
async function action(mode, message='', details={}) {
  if (state.busy || !state.project) return;
  const ident=state.project.id;
  state.busy = true; updateControls();
  let result;
  try {
    result=await api('/api/projects/'+ident+'/actions',{action:mode,message,...details});
    if ((mode === 'chat' || mode==='intervene') && $('composer').value.trim()===message) { $('composer').value='';resizeComposer(); saveDraft(); }
    if (result.accepted) state.follow.add(ident);
    if (mode==='intervene') {
      if(!$('composer').value) state.mailAddress=null;
      notify('意见已入队，日志会显示哪些成员实际收到。');
    }
    if (result.project_id && result.project_id!==ident) await selectProject(result.project_id);
    await refresh(true);
  } finally { state.busy=false; updateControls(); }
  if(result.command) {
    if(result.details!==undefined) {
      state.details=result.details;
      renderContent(true);
    }
    if (result.ui==='report' && (state.project.report_path || state.project.report)) await viewReport();
    else if (['papers','report','memory'].includes(result.ui)) setTab(result.ui);
    else if (result.ui==='settings') openSettings(result.panel);
    else if(result.ui==='help')openHelp();
    else if(result.ui==='reasoning' && !levelsFor(state.project.config).length) {
      notify('当前模型由厂商管理思考强度。可在设置的“成员与模型”页更换连接。');
    } else if(['model','reasoning'].includes(result.ui)) {
      openSettings('agents');
      const field=result.ui==='model'?'model':'reasoning_effort';
      $('agent-grid').querySelector('[data-role="main"] [data-field="'+field+'"]')?.focus();
    } else if(result.messages?.length) showResult(({'/history':'历史对话','/problems':'当前讨论','/status':'研究状态','/details':'最近一步分析','/config':'当前设置','/account':'登录方式'}[result.command]) || '操作结果', result.messages.map(m=>m.text).join('\n\n'));
  }
}
function setTab(tab) {
  if (!['discussion','papers','report','memory'].includes(tab)) return;
  state.tab = tab;
  if (tab==='discussion') $('library-dialog').close();
  else openLibrary(tab);
  updateControls(); renderContent(true); renderClassroom(state.project);
}

function openLibrary(tab) {
  state.tab=tab;
  const modal=$('library-dialog');
  if(!modal.open) modal.showModal();
  for (const b of $('tabs').querySelectorAll('[data-page]')) {
    if (b.dataset.page===tab) b.setAttribute('aria-current','page');
    else b.removeAttribute('aria-current');
  }
  renderContent(true);
}

function routingDraft(p) {
  const {backend,model,reasoning_effort,agent_models={}}=p.config;
  return {id:p.id,main:{backend,model,reasoning_effort},...structuredClone(agent_models)};
}
function routingChanges(draft,p) {
  if (draft.id!==p.id) throw new Error('当前研究已切换，请重新打开设置。');
  const {id,main,...agents}=draft, changes={};
  for (const role of state.roles) {
    const choice=draft[role.id];
    if (choice && !usesCLI(choice.backend) && !choice.model) {
      throw new Error('请给“'+role.label+'”选择模型，或恢复跟随主研究者。');
    }
  }
  if (Object.keys(main).some(k=>main[k]!==p.config[k])) Object.assign(changes,main);
  if (JSON.stringify(agents)!==JSON.stringify(p.config.agent_models || {})) changes.agent_models=agents;
  return changes;
}
function menu(role,field,name,options,current,disabled=false) {
  return `<select aria-label="${esc(role.label+' · '+name)}" data-field="${field}" ${disabled?'disabled':''}>
    ${options.map(([key,label])=>`<option value="${esc(key)}" ${key===current?'selected':''}>${esc(label)}</option>`).join('')}</select>`;
}
function agentRow(role,draft) {
  const choice=draft[role.id], main=draft.main;
  const backends=state.providers.map(p=>[p.id,p.label]);
  if (role.id!=='main') backends.unshift(['','跟随主研究者']);
  const connection=menu(role,'backend','连接方式',backends,choice?.backend || '');
  let controls;
  if (!choice) {
    const label=[provider(main.backend)?.label,main.model || (usesCLI(main.backend)?'默认模型':'待选择'),main.reasoning_effort].filter(Boolean).join(' · ');
    controls=`<small class="inherited">${esc(label)}</small>`;
  } else {
    const levels=levelsFor(choice), options=modelOptions(choice).map(id=>[id,id || '默认模型']);
    if (!usesCLI(choice.backend) && !choice.model) {
      const loading=state.loading.has(catalogKey(choice.backend));
      options.unshift(['',loading?'正在读取…':options.length?'请选择模型':'暂无可选模型']);
    }
    controls=menu(role,'model','模型',options,choice.model,!usesCLI(choice.backend) && options.length===1 && !choice.model);
    if (levels.length) {
      const choices=[...new Set(['',...levels,choice.reasoning_effort])].map(v=>[v,v?effortName(v):'默认强度']);
      controls+=menu(role,'reasoning_effort','思考强度',choices,choice.reasoning_effort);
    } else controls+='<small>后端默认</small>';
    const data=catalogFor(choice.backend);
    const loading=state.loading.has(catalogKey(choice.backend));
    if (!loading && data?.error) {
      controls+=`<small class="catalog-error">${esc(data.error)}</small>`;
    }
  }
  const caps=state.roleLimits?.[role.id] || {}, used=state.project.agent_usage?.[role.id] || {};
  const timeCap=caps.max_seconds?caps.max_seconds/60:'', countCap=caps.max_calls || '';
  const minutes=Number(((used.seconds || 0)/60).toFixed(1));
  const use=(used.calls || 0)+(countCap?' / '+countCap:'')+' 次 · '+minutes+(timeCap?' / '+Number(timeCap.toFixed(2)):'')+' 分钟';
  const limits='<details class="seat-limit" '+(state.openLimits?.has(role.id)?'open':'')+'><summary>'+use+'　个人上限</summary>'+
    '<label>调用次数 <input type="number" min="0" step="1" max="2147483647" placeholder="不限" data-cap="max_calls" value="'+countCap+'"></label>'+
    '<label>时间（分钟） <input type="number" min="0" max="35791394" step="any" placeholder="不限" data-cap="max_seconds" value="'+timeCap+'"></label></details>';
  return '<div class="agent-row" data-role="'+esc(role.id)+'"><b>'+esc(role.label)+'</b>'+connection+controls+limits+'</div>';
}
function selectedBackends(draft) {
  if (state.project?.demo || state.project?.busy) return [];
  return [...new Set(state.roles.map(r=>draft[r.id]?.backend).filter(Boolean))];
}
function renderAgents() {
  const draft=state.routing;
  if (!draft || draft.id!==state.project.id) return;
  const active=document.activeElement;
  const restore=active?.dataset.field && active.closest('.agent-row')?.dataset.role;
  const header='<div class="agent-columns" aria-hidden="true"><span>角色</span><span>连接方式</span><span>模型</span><span>思考强度</span></div>';
  replaceIfChanged($('agent-grid'),header+state.roles.map(r=>agentRow(r,draft)).join(''));
  if (restore && !active.isConnected) {
    $('agent-grid').querySelector(`[data-role="${restore}"] [data-field="${active.dataset.field}"]`)?.focus({preventScroll:true});
  }
  if(state.project.busy || state.project.demo)
    $('agent-grid').querySelectorAll('input,select').forEach(input=>{input.disabled=true;});
  const providers=selectedBackends(draft);
  $('agent-routing-help').textContent=!$('agent-enabled').checked ?
    '已关闭协作，主研究者照常工作。下方已配置的分工会保留。' :
    canChooseReviews(state.project) ? '各角色可选不同厂商。选择后，相关研究材料会发送给对应服务。' :
    '更改分工只对后续调用生效。已完成的主张可在评分详情里单独重新评分。';
  const locked=state.project.busy || state.project.demo;
  $('agent-reset').disabled=locked || Object.keys(draft).length===2;
  $('agent-refresh').disabled=locked || providers.some(b=>state.loading.has(catalogKey(b)));
  $('agent-notices').innerHTML=providers.map(backend=>{
    const data=catalogFor(backend);
    const note=state.loading.has(catalogKey(backend)) ? provider(backend)?.label+' · 正在读取…' :
      ['claude','antigravity'].includes(backend) ? data?.note : '';
    return note ? `<p>${esc(note)}</p>` : '';
  }).join('');
}
function changeAgent(role,field,value) {
  const draft=state.routing;
  if (field==='backend') {
    if (!value) delete draft[role];
    else {
      draft[role]={backend:value,model:'',reasoning_effort:''};
      fetchCatalog(value,!!catalogFor(value)?.error);
    }
  } else {
    const choice=draft[role];
    choice[field]=value;
    if (field==='model' && !levelsFor(choice).includes(choice.reasoning_effort)) choice.reasoning_effort='';
  }
  $('settings-error').textContent='';
  renderAgents();
}
function settingsPanel(key='general') {
  for (const panel of document.querySelectorAll('[data-settings-panel]')) panel.hidden=panel.dataset.settingsPanel!==key;
  for (const b of document.querySelectorAll('[data-settings]')) {
    if (b.dataset.settings===key) b.setAttribute('aria-current','page');
    else b.removeAttribute('aria-current');
  }
  $('settings-body').scrollTop=0;
  if (key==='agents') {
    $('agent-enabled').checked=$('settings-form').elements.multi_agent.checked;
    for (const b of selectedBackends(state.routing)) fetchCatalog(b);
    renderAgents();
  }
}
function openSettings(panel='general') {
  const p = state.project;
  if (!p) return;
  const c=p.config, f=$('settings-form').elements;
  state.roleLimits=structuredClone(p.config.agent_limits || {});
  state.openLimits=new Set();
  state.routing=routingDraft(p);
  const locked=p.busy || p.demo;
  $('refresh-models').disabled=locked;
  $('settings-form').querySelector('button[type=submit]').disabled=locked;
  $('settings-form').querySelector('button[type=submit]').textContent=locked?'当前只读':'保存设置';
  $('settings-body').querySelectorAll('input,select').forEach(c=>{c.disabled=!!locked;});
  for (const k of ['max_calls','max_papers','timeout_s','constraints','search_date_mode','strategy_months','novelty_months',
                   'search_since','search_until','conference_policy','search_results_per_query','max_candidates']) {
    f[k].value=c[k] ?? '';
  }
  if (c.constraints?.startsWith('Resources unspecified;')) f.constraints.value='';
  f.search_venues.value=(c.search_venues || []).join(' ');
  f.minutes.value=c.max_seconds/60;
  f.auto_search.checked=c.auto_search;
  f.multi_agent.checked=!!c.multi_agent;
  $('agent-setting-help').textContent = canChooseReviews(p) ? '开启后由 7 位成员协作。关闭后仅用主研究者，保留已保存的分工。' :
    '修改只影响后续调用。已保存的复核意见和评分会保留。';
  $('model-note').textContent='主研究者 · '+(p.demo?'离线演示':provider(c.backend)?.label || c.backend)+' · '+(c.model || '默认模型');
  dateFields();
  settingsPanel(panel);
  $('project-path').textContent=p.path;
  $('output-path').textContent=c.output_dir || '项目默认目录';
  $('settings-error').textContent='';
  if (!$('settings-dialog').open) $('settings-dialog').showModal();
}
function dateFields() {
  const f=$('settings-form').elements, fixed=f.search_date_mode.value==='fixed';
  $('fixed-dates').hidden=!fixed;
  $('rolling-dates').hidden=fixed;
  for (const name of ['search_since','search_until','strategy_months','novelty_months']) {
    const on = name.startsWith('search_') ? fixed : !fixed;
    f[name].required=on;
    f[name].disabled=!on || state.project?.busy || state.project?.demo;
  }
}
function editedSettings(f,c) {
  const values = {
    max_seconds:Math.round(Number(f.minutes.value)*60),
    constraints:f.constraints.value || (c.constraints?.startsWith('Resources unspecified;') ? c.constraints : ''),
    auto_search:f.auto_search.checked, multi_agent:f.multi_agent.checked,
    search_date_mode:f.search_date_mode.value, conference_policy:f.conference_policy.value,
    search_venues:f.search_venues.value.split(/[\s,，]+/).filter(Boolean),
  };
  for (const key of ['max_calls','max_papers','timeout_s','search_results_per_query','max_candidates']) {
    values[key]=Number(f[key].value);
  }
  if (values.search_date_mode==='fixed') {
    values.search_since=f.search_since.value;
    values.search_until=f.search_until.value;
  } else {
    values.strategy_months=Number(f.strategy_months.value);
    values.novelty_months=Number(f.novelty_months.value);
  }
  const changes = Object.fromEntries(Object.entries(values).filter(([k,v]) => JSON.stringify(v)!==JSON.stringify(c[k])));
  if (changes.search_venues?.length) changes.search_source='hybrid';
  return changes;
}
function openResult(heading,html) {
  $('result-title').textContent=heading;
  $('result-body').innerHTML=html;
  if (!$('result-dialog').open) $('result-dialog').showModal();
  $('result-body').scrollTop=0;
}
function showResult(heading,text) {
  openResult(heading,'<div class="prose">'+markdown(text)+'</div>');
}
function showDiscussion() {
  const p=state.project;
  const heading=p.stage===2 ? '方向与依据' : '完整论证';
  const text = p.problem.replace(/\n+(?:可以纠正背景|直接输入你的意见)[^\n]*\/continue[^\n]*\s*$/, '');
  showResult(heading,text);
}
async function refreshModels() {
  const button=$('refresh-models');
  button.disabled=true;
  $('model-note').textContent='正在读取主研究者模型目录…';
  try {
    const project=state.project;
    const data=await fetchCatalog(project.config.backend,true);
    if (state.project.id===project.id) $('model-note').textContent=data.error || `读取到 ${data.models.length} 个模型。${data.note || ''}`;
  } catch(error) { $('model-note').textContent=error.message; }
  finally { button.disabled=false; }
}

async function openHelp() {
  if(!$('help-dialog').open)$('help-dialog').showModal();
  try { const data=await api('/api/help'); $('command-guide').innerHTML=markdown(data.text); }
  catch(error) { $('command-guide').textContent=error.message; }
}
async function fullReport(p) {
  if (p.report || !p.report_path) return reportText(p);
  const data=await api('/api/projects/'+encodeURIComponent(p.id)+'/report');
  if (!data.report) throw new Error('未找到已保存的报告，请重新导出。');
  return data.report;
}
async function viewReport() {
  const p=state.project, body=await fullReport(p);
  if (state.project?.id===p.id) showResult('完整报告',body);
}
async function downloadReport() {
  const p=state.project, body=await fullReport(p);if(!body)return;
  const url=URL.createObjectURL(new Blob([body],{type:'text/markdown;charset=utf-8'}));
  const a=document.createElement('a');a.href=url;a.download='research-idea-'+p.id+'.md';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
function handleError(error) { notify(error.message || '操作未完成，请重试',true); renderModels(); }

async function projectOperation(ident,operation) {
  if(state.busy)return;
  const item=state.projects.find(p=>p.id===ident);
  state.busy=true;updateControls();
  try {
    await api('/api/projects/'+ident+'/actions',operation==='pin'?{action:'pin',pinned:!item.pinned}:{action:'archive'});
    state.projects=(await api('/api/projects')).projects;
    if(operation==='archive' && state.project?.id===ident){
      saveDraft();state.project=null;
      if(state.projects.length){state.busy=false;await selectProject(state.projects[0].id);}
      else {state.busy=false;await createProject();}
    } else if(state.project?.id===ident) state.project=await api('/api/projects/'+ident);
    renderSidebar();notify(operation==='pin'?(item.pinned?'已取消置顶':'已置顶'):'已移入回收站，可随时恢复');
  } finally {state.busy=false;updateControls();}
}
async function loadTrash() {
  const data=await api('/api/trash');
  $('trash-list').innerHTML=data.projects.length?data.projects.map(p=>`<div class="trash-row"><span>${esc(title(p.title))}</span><button class="button secondary" data-restore="${esc(p.id)}">恢复</button></div>`).join(''):'<p class="muted small">回收站是空的。</p>';
}
async function restoreProject(ident) {
  await api('/api/trash/'+ident+'/restore',{});await loadTrash();await refresh();notify('研究已恢复');
}

function bindEvents() {
  bindClassroom();
  $('jump-latest').addEventListener('click',()=>{
    $('scroll-region').scrollTop=$('scroll-region').scrollHeight;
    trackScroll();
  });
  $('scroll-region').addEventListener('scroll',trackScroll,{passive:true});
  for (const type of ['wheel','touchmove','keydown','pointerdown']) {
    $('scroll-region').addEventListener(type,()=>state.follow.delete(state.project?.id),{passive:true});
  }
  $('library-dialog').addEventListener('close',()=>{ state.tab='discussion'; });
  $('new-scroll').addEventListener('click',()=>createProject().catch(handleError));
  $('new-project').addEventListener('click',()=>createProject().catch(handleError));
  $('next-action').addEventListener('click',e=>{
    if (e.target.closest('[data-new-research]') && !state.busy) createProject().catch(handleError);
  });
  $('composer').addEventListener('input',()=>{resizeComposer();saveDraft();updateControls();});
  $('composer').addEventListener('keydown',event=>{if(event.key==='Enter'&&!event.shiftKey&&!event.isComposing&&event.keyCode!==229){event.preventDefault();if(!$('send').disabled)$('composer-form').requestSubmit();}});
  $('composer-form').addEventListener('submit',event=>{
    event.preventDefault();
    const text=$('composer').value.trim(), box=state.project?.classroom?.mailbox;
    if (!text || $('send').disabled) return;
    if(!text.startsWith('/') && state.recipient && box) {
      action('intervene',text,{recipient:state.recipient,channel:box.channel}).catch(handleError);
    } else action('chat',text).catch(handleError);
  });
  $('settings-open').addEventListener('click',()=>openSettings('agents'));
  $('budget-open').addEventListener('click',()=>openSettings('budget'));
  $('help-open').addEventListener('click',openHelp);
  $('refresh-models').addEventListener('click',refreshModels);
  $('assign-agents').addEventListener('click',()=>settingsPanel('agents'));
  $('settings-dialog').addEventListener('close',()=>{state.routing=null;});
  $('agent-enabled').addEventListener('change',()=>{
    $('settings-form').elements.multi_agent.checked=$('agent-enabled').checked;
    renderAgents();
  });
  $('agent-grid').addEventListener('input',event=>{
    const key=event.target.dataset.cap;
    if (!key) return;
    const role=event.target.closest('.agent-row').dataset.role;
    const cap=state.roleLimits[role] || {};
    const n=Number(event.target.value);
    if(n>0) cap[key]=key==='max_seconds'?Math.round(n*60):n;
    else delete cap[key];
    if(Object.keys(cap).length) state.roleLimits[role]=cap;
    else delete state.roleLimits[role];
  });
  $('agent-grid').addEventListener('toggle',event=>{
    if(!event.target.matches('details.seat-limit'))return;
    const role=event.target.closest('.agent-row').dataset.role;
    if(event.target.open)state.openLimits.add(role);
    else state.openLimits.delete(role);
  },true);
  $('agent-grid').addEventListener('change',event=>{
    const input=event.target;
    if (input.dataset.field) changeAgent(input.closest('.agent-row').dataset.role,input.dataset.field,input.value);
  });
  $('agent-refresh').addEventListener('click',()=>{
    for (const b of selectedBackends(state.routing)) fetchCatalog(b,true);
    renderAgents();
  });
  $('agent-reset').addEventListener('click',()=>{
    const {id,main}=state.routing;
    state.routing={id,main};
    $('settings-error').textContent='';
    renderAgents();
  });
  $('account-open').addEventListener('click',()=>action('chat','/account').catch(handleError));
  $('settings-form').elements.search_date_mode.addEventListener('change',dateFields);
  $('records-open').addEventListener('click',()=>$('records-dialog').showModal());
  $('attachment-open').addEventListener('click',()=>{$('attachment-error').textContent='';$('attachment-dialog').showModal();});
  $('history-form').addEventListener('submit',event=>{event.preventDefault();action('chat','/history '+$('history-query').value.trim()).catch(handleError);});
  $('attachment-form').addEventListener('submit',async event=>{
    event.preventDefault();const files=[...$('attachment-files').files],button=event.currentTarget.querySelector('button[type=submit]');
    button.disabled=true;$('attachment-error').textContent='';
    try {
      if(!files.length || files.length>10 || files.reduce((n,f)=>n+f.size,0)>8*1024*1024)throw new Error('请选择 1–10 个文件，合计不超过 8 MB。');
      if($('attachment-kind').value==='brief') {
        if(files.some(f=>!/\.(txt|md)$/i.test(f.name)))throw new Error('研究说明请选择 TXT 或 Markdown 文本；PDF 可作为论文导入。');
        let parts;
        try {parts=await Promise.all(files.map(async f=>new TextDecoder('utf-8',{fatal:true}).decode(await f.arrayBuffer())));}
        catch {throw new Error('研究说明需要 UTF-8 编码，请转换后重试。');}
        const combined=[$('composer').value,...parts].filter(Boolean).join('\n\n');
        if(combined.length>32000)throw new Error('研究说明与当前草稿合计最多 32000 字，请分次发送。');
        $('composer').value=combined;resizeComposer();saveDraft();setTab('discussion');notify('研究说明已放入输入框，请确认后发送。');
      } else {
        state.busy=true;updateControls();
        const uploads=await Promise.all(files.map(f=>new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve({name:f.name,data:reader.result.split(',')[1]});reader.onerror=()=>reject(new Error('文件读取失败，请重新选择。'));reader.readAsDataURL(f);} )));
        const result=await api('/api/projects/'+state.project.id+'/attachments',{files:uploads});
        state.paperFilters.delete(state.project.id);await refresh(true);setTab('papers');notify(`已导入 ${result.imported} 条论文资料。`);
      }
      $('attachment-files').value='';$('attachment-dialog').close();
    } catch(error) {$('attachment-error').textContent=error.message;}
    finally {button.disabled=false;state.busy=false;updateControls();}
  });
  $('trash-open').addEventListener('click',()=>{loadTrash().then(()=>$('trash-dialog').showModal()).catch(handleError);});

  $('menu').addEventListener('click',()=>setSidebar($('sidebar').inert));
  $('sidebar-close').addEventListener('click',()=>{ setSidebar(false); $('menu').focus(); });
  $('scrim').addEventListener('click',()=>{ setSidebar(false); $('menu').focus(); });
  $('project-filter').addEventListener('input',renderProjects);
  document.addEventListener('keydown',event=>{
    if (event.key==='Escape' && !$('scrim').hidden && !document.querySelector('dialog[open]')) {
      setSidebar(false);
      $('menu').focus();
    }
  });
  $('settings-form').addEventListener('invalid',event=>{
    const panel = event.target.closest('[data-settings-panel]');
    if (panel?.hidden) settingsPanel(panel.dataset.settingsPanel);
  },true);
  $('settings-form').addEventListener('submit',async event=>{
    event.preventDefault();
    const form=event.currentTarget, button=form.querySelector('button[type=submit]');
    if (state.busy || state.project.busy || state.project.demo) return;
    button.disabled=true;
    $('settings-error').textContent='';
    try {
      const changes=editedSettings(form.elements,state.project.config);
      if(JSON.stringify(state.roleLimits)!==JSON.stringify(state.project.config.agent_limits || {})) changes.agent_limits=state.roleLimits;
      try { Object.assign(changes,routingChanges(state.routing,state.project)); }
      catch(error) { settingsPanel('agents'); throw error; }
      if (Object.keys(changes).length) await configure(changes);
      $('settings-dialog').close();
    } catch(error) { $('settings-error').textContent=error.message; }
    finally {button.disabled=false;}
  });
  function useTemplate(key) {
    const input=$('composer'), hasDraft=!!input.value.trim();
    const text=templateText(key,input.value);
    if (text.length>input.maxLength) return notify('加入模板后会超过 32000 字，请先缩短草稿。',true);
    input.value=text;
    resizeComposer(); saveDraft(); updateControls();
    input.focus();
    if (!hasDraft) {
      const pos=text.indexOf('…');
      if (pos!==-1) input.setSelectionRange(pos,pos+1);
    }
  }
  document.addEventListener('click',event=>{
    const b=event.target.closest('button');
    if(!b || b.disabled) return;
    const d=b.dataset;
    if(d.project && !state.busy) { setSidebar(false); selectProject(d.project).catch(handleError); }
    if(d.tab) setTab(d.tab);
    if(d.library) openLibrary(d.library);
    if(d.close) $(d.close).close();
    if(d.pin) projectOperation(d.pin,'pin').catch(handleError);
    if(d.archive) projectOperation(d.archive,'archive').catch(handleError);
    if(d.restore) restoreProject(d.restore).catch(handleError);
    if(d.download) downloadReport().catch(handleError);
    if(d.settings) settingsPanel(d.settings);
    if(d.command) action('chat',d.command).catch(handleError);
    if(d.activity!==undefined) showActivity(Number(d.activity));
    if(d.review!==undefined) showReviews(Number(d.review));
    if(d.methodOpen!==undefined) showMethod();
    if(d.methodSubmit) submitMethod(b).catch(handleError);
    if(d.showScore!==undefined) showScore();
    if(d.showComparison!==undefined) showComparison();
    if(d.followup) useFollowup(d.followup);
    if(d.discussion!==undefined) showDiscussion();
    if(d.fullReport!==undefined) viewReport().catch(handleError);
    if(d.paper) showPaper(d.paper);
    if(d.resetPapers!==undefined) updatePaperFilter(true);
    if(d.action) {
      if(['score','compare'].includes(d.action) && $('result-dialog').open) $('result-dialog').close();
      if(d.action==='retry') {
        const last=state.project.messages.findLast(m=>m.role==='user');
        if(last) action('chat',last.content).catch(handleError);
      } else action(d.action).catch(handleError);
    }
    if(d.example) useTemplate(d.example);
  });
}

async function boot() {
  if(state.booting)return;state.booting=true;
  try {
    const session=await api('/api/session');state.token=session.token;
    state.providers=session.providers;state.roles=session.roles;
    state.projects=(await api('/api/projects')).projects;
    const selected=storage.get('selected'); const target=state.projects.find(p=>p.id===selected)||state.projects.find(p=>p.id==='main')||state.projects[0];
    if(target)await selectProject(target.id);else await createProject();
    connection(true);
  } catch(error) { connection(false);$('content').innerHTML=emptyPanel('history','暂时无法连接本地研究服务',error.message); }
  finally {state.booting=false;}
}
// Hidden workspaces catch up once on return, without pulling long reports in the background.
function poll() {
  if (document.hidden || state.booting) return;
  if (!state.token || !state.project) boot();
  else refresh();
}
function skimDetails(id, landscape) {
  const n = landscape?.notes?.find(n => n.paper_id === id);
  if (!n) return '';
  const fields = [['研究问题','problem'],['主要思路','approach'],['摘要中的作者主张','claimed_progress'],['明确条件','conditions'],['与当前方向的联系','connection'],['值得补读的问题','reading_question']];
  return `<details open data-detail="skim-${esc(id)}"><summary>泛读笔记</summary>${fields.filter(([,key]) => n[key]).map(([label,key]) => `<p><strong>${esc(label)}：</strong>${esc(n[key])}</p>`).join('')}<p>依据：${n.relevance === 'insufficient' ? '资料不足以形成摘要笔记' : '摘要泛读，未据此判定研究重叠'}</p></details>`;
}

if (typeof document !== 'undefined') {
  bindEvents();
  showSidebar(false);
  matchMedia('(max-width:760px)').addEventListener('change',()=>showSidebar(false));
  document.addEventListener('visibilitychange',poll);
  window.addEventListener('beforeunload',saveDraft);
  setInterval(poll,2000);
  boot();
}

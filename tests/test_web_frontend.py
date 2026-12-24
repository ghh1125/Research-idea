"""Exercise the actual browser renderer with Node when available; no DOM libraries."""
from html.parser import HTMLParser
from pathlib import Path
import re
import shutil
import subprocess
import unittest


ASSETS = Path(__file__).resolve().parents[1] / 'src/research_idea/web_assets'


class ControlTests(unittest.TestCase):
    def test_controls_and_icons_resolve_and_do_not_require_a_cdn(self):
        ids, references, external = [], [], []

        class Controls(HTMLParser):
            def handle_starttag(self, tag, attrs):
                a = dict(attrs)
                if 'id' in a:
                    ids.append(a['id'])
                for key in ('aria-controls', 'aria-describedby', 'aria-labelledby', 'data-close'):
                    if key in a:
                        references.extend(a[key].split())
                if tag == 'use':
                    references.append(a['href'].removeprefix('#'))
                if tag in ('script', 'link', 'img'):
                    external.extend(v for k, v in attrs if k in ('src', 'href') and v.startswith('http'))

        Controls().feed((ASSETS / 'index.html').read_text(encoding='utf-8'))
        source = '\n'.join((ASSETS / name).read_text(encoding='utf-8') for name in ('classroom.js', 'app.js'))
        dynamic = set(re.findall(r'id="([\w-]+)"', source))
        controls = set(re.findall(r"\$\('([\w-]+)'\)", source))
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(set(references) - set(ids), set())
        self.assertEqual(controls - set(ids) - dynamic, set())
        self.assertEqual(external, [])
        html = (ASSETS / 'index.html').read_text(encoding='utf-8')
        for old_control in ('team-mode', 'quick-agents', 'mode-dialog', 'data-pick-mode', 'agent-teams',
                            'group_parallelism', 'group_max_calls', 'group_minutes', 'team_mode'):
            self.assertNotIn(old_control, html)
            self.assertNotIn(old_control, source)
        self.assertIn('name="multi_agent"', html)
        self.assertIn('id="agent-enabled"', html)


@unittest.skipUnless(shutil.which('node'), 'Node is optional for renderer checks')
class FrontendTests(unittest.TestCase):
    def test_antigravity_menu_inherits_defaults_and_displays_discovered_ids(self):
        self.run_ui(r"""
state.providers=[{id:'antigravity',label:'Antigravity CLI',levels:['medium','high']}];
state.project={id:'p1',config:{backend:'antigravity',model:'',reasoning_effort:'',multi_agent:true}};
state.catalogs.set('p1/antigravity',{models:[{id:'gemini-4-carbon-high',levels:['high']}]});
assert(usesCLI('antigravity'));
assert.equal(modelOptions(state.project.config).join(';'),';gemini-4-carbon-high');
assert.deepEqual([...levelsFor({...state.project.config,model:'gemini-4-carbon-high'})],['high']);
""")

    def test_optional_method_panel_separates_editing_from_the_main_chat(self):
        self.run_ui(r"""
const p={id:'study',status:'initialized',busy:false,has_topic:false,stage:0,messages:[],events:[]};
assert.equal(methodLabel(p),'我已有 Idea');
let view=methodPanel(p,'</textarea><img src=x>');
assert(view.includes('data-method-submit="direct"') && view.includes('data-method-submit="save-direct"'));
assert(!view.includes('<img src=x>'));
p.has_topic=true; p.stage=2; p.can_continue=true;
assert.equal(methodLabel(p),'');
p.can_continue=false; p.status='completed'; p.can_design=true; p.idea_key='abc';
p.brief={research_claim:'已选问题',title:'问题'};
assert.equal(methodLabel(p),'继续构思技术方案');
assert(methodPanel(p).includes('只保存 Idea'));
assert(methodPanel(p).includes('先澄清概念'));
p.method={revision:0,concept_version:1,concept:'目标 <script>hidden</script>'};
assert(methodPanel(p).includes('修正概念') && !methodPanel(p).includes('<script>hidden</script>'));
assert(methodPanel(p).includes('data-concept="1"'));
p.method={revision:2,time:'2025',card:'新版卡片',detail:'<script>unsafe</script>',history:'旧建议'};
p.saved_idea='# 原始问题';p.confirmed_version=1;
view=methodPanel(p);
assert(view.includes('data-method-submit="edit"') && view.includes('旧建议'));
assert(!view.includes('<script>') && view.includes('已保存 Idea'));
p.events.push({tag:'method',text:'新版卡片',time:'2025'});
assert.equal(groupsFor(p).filter(x=>x.tag==='method').length,1);
p.method.pending=true;
assert(methodPanel(p).includes('data-method-submit="resume"'));
assert(!methodPanel(p).includes('id="method-input"'));
""")

    def run_ui(self, checks):
        script = r'''
const fs=require('fs'), vm=require('vm'), assert=require('assert').strict;
const code=process.argv.slice(1,3).map(x=>fs.readFileSync(x,'utf8')).join('\n');
vm.runInNewContext(code+'\n'+process.argv[3],{assert,structuredClone});
'''
        subprocess.run(['node', '-e', script, str(ASSETS / 'classroom.js'), str(ASSETS / 'app.js'), checks], check=True)

    def test_seminar_log_and_drafts_never_redirect_to_a_different_group(self):
        self.run_ui(r'''
const p={id:'project', busy:true, messages:[], events:[{tag:'skill',text:'阅读',time:'01'}],
  classroom:{mailbox:{channel:'one',targets:['auto','main','all','g1','g2']}, log:[
    {time:'02',role:'user',label:'发给第 1 组',text:'<img src=x>',id:'4',delivered:['g1-lead']},
    {time:'03',role:'main',label:'分派给第 1 组',text:'相关主题',note_id:'4'}]}};
const address={target:'g1',channel:'one',project:'project'};
assert.equal(recipientState(p,'',null).target,'auto');
assert.equal(recipientState(p,'文字',address).target,'g1');
assert.equal(recipientState(p,'文字',{...address,target:''}).needsChoice,true);
assert.equal(recipientState(p,'文字',{...address,channel:'other'}).needsChoice,true);
assert.equal(recipientState(p,'文字',{...address,project:'other'}).needsChoice,true);
p.classroom.mailbox.targets.pop(); p.classroom.mailbox.targets.pop();
assert.equal(recipientState(p,'文字',address).needsChoice,true);
p.busy=false;
assert.equal(recipientState(p,'文字',address).needsChoice,true);
assert.equal(recipientState(p,'文字',{...address,target:''}).needsChoice,false);
const log=fieldEntries(p);
assert.equal(log.length,3);
const html=entryView(log[1],1);
assert.ok(html.includes('&lt;img src=x&gt;') && !html.includes('<img src=x>'));
assert.ok(html.includes('已带入'));
assert.ok(groupsFor(p).find(row=>row.role==='user' && row.text.includes('发给第 1 组')));
''')

    def test_classroom_uses_real_groups_speakers_evidence_and_historical_models(self):
        self.run_ui(r'''
const solo=schoolScene({config:{multi_agent:false,team_mode:'groups'}});
assert.ok(solo.includes('data-seat="main"'));
assert.ok(!solo.includes('data-seat="brainstorm"') && !solo.includes('data-seat="roundtable"'));
const p={config:{multi_agent:true,team_mode:'groups',backend:'codex',model:'new'},
    classroom:{teams:[],drafts:{brainstorm:'Independent <script> text'},brainstorm:'Why this question?',
      brainstorm_models:{brainstorm:'original author'}},busy:false,can_continue:true,stage:2};
const stage=schoolScene(p);
assert(stage.includes('data-seat="brainstorm"'));
assert(!stage.includes('待分题'));
assert.equal((stage.match(/class="npc /g)||[]).length,7);
assert(!stage.includes('总课题组'));
assert(!stage.includes('主研圆桌'));
assert(speakerNote(p,'brainstorm').includes('Independent &lt;script&gt; text'));
assert(speakerNote(p,'brainstorm').includes('original author'));
const single=schoolScene({...p,config:{...p.config,team_mode:'single'}});
assert(!single.includes('待分题'));
assert.equal((single.match(/class="npc /g)||[]).length,7);
assert(single.includes('data-seat="score"'));
p.config.team_mode='single';
p.classroom.phase='complete';
p.classroom.teams=[1,2,3,4,5].map(number=>({number,question:'Question '+number,models:{critic:'original critic'},
   steps:[{title:'本组查证',role:'reader',text:'[Paper](https://example.org/paper) <b>'}]}));
p.classroom.teams[1].exchanges=[{from:1,to:2,contrast:'Difference',question:'Why?',reply:'Because',effect:'Effect <script>'}];
const scene=schoolScene(p,'g2');
assert.equal((scene.match(/data-seat="g[1-5]"/g)||[]).length,5);
assert.equal((scene.match(/data-seat="g[1-5]-/g)||[]).length,35);
assert.equal((scene.match(/data-seat="round-[1-5]"/g)||[]).length,5);
assert(!scene.includes('undefined'));
assert(!scene.includes('待分题'));
for(let i=1;i<=5;i++) {
  assert(scene.includes('Question '+i));
  for (const role of localRoles) assert(scene.includes('data-seat="g'+i+'-'+role+'"'));
}
for(const seat of ['roundtable','round-1','round-2']) {
  const detail=speakerNote(p,seat);
  for(const part of ['Why?','Because','Effect &lt;script&gt;']) assert(detail.includes(part),part);
}
assert(!speakerNote(p,'round-3').includes('Because'));
p.classroom.chair_record=[{group:2,question:'Selected?',reason:'Reason <script>'}];
p.classroom.panel='Cross-group insight';
const meeting=speakerNote(p,'roundtable');
assert(meeting.includes('总课题组在会后评议'));
assert(meeting.includes('会后首选 · 第 2 组'));
assert(meeting.includes('Reason &lt;script&gt;'));
assert(meeting.indexOf('Cross-group insight') < meeting.indexOf('Why?'));
assert(!speakerNote(p,'round-1').includes('Selected?'));
const detail=speakerNote(p,'g2');
for (const part of ['Question 2','本组查证','https://example.org/paper','&lt;b&gt;','original critic'])
  assert(detail.includes(part),part);
assert(!speakerNote(p,'g2-critic').includes('本组查证'));
assert(!speakerNote(p,'g2-critic').includes('data-seat-model'));
assert(!speakerNote(p,'round-2').includes('data-seat-model'));
assert(speakerNote(p,'main').includes('data-seat-model'));
assert(speakerNote(p,'g2-reader').includes('本组查证'));
p.classroom.active={group:2,role:'g2-reader',label:'查阅正文',stage:'read_problem_source'};
assert(!schoolScene(p).includes(' working'));
p.busy=true;
assert.equal(roomActivity(p),'第 2 组 · 已有工作与查证 · 查阅正文');
const live=schoolScene(p);
assert.equal((live.match(/ working/g)||[]).length,1);
assert(live.includes('working" data-seat="g2-reader"'));
assert.equal((live.match(/npc speaking/g)||[]).length,1);
p.classroom.active={group:2,role:'g2-lead',label:'答辩',stage:'group_defense'};
assert(schoolScene(p).includes('working" data-seat="round-2"'));
assert.equal((schoolScene(p).match(/npc speaking/g)||[]).length,1);
p.classroom.speakers=[p.classroom.active,{group:4,role:'g4-lead',stage:'group_defense',label:'答辩'}];
assert(schoolScene(p).includes('working" data-seat="round-4"'));
assert(!schoolScene(p).includes('working" data-seat="g4-lead"'));
assert.equal((schoolScene(p).match(/npc speaking/g)||[]).length,2);
assert(roomActivity(p).includes('第 2、4 组'));
p.classroom.speakers=[{group:0,role:'prior',stage:'review_prior_work'},
                     {group:0,role:'value',stage:'review_significance'}];
assert.equal((schoolScene(p).match(/npc speaking/g)||[]).length,2);
assert(roomActivity(p).includes('2 项并行'));
delete p.classroom.speakers;
assert(!speakerNote(p,'g2').includes('data-seat-model'));
p.busy=false; p.brief={scorer:'replacement',score:{overall:7,model:'actual reviewer'}};
assert(speakerNote(p,'score').includes('actual reviewer'));
assert(!speakerNote(p,'score').includes('replacement'));
p.demo=true;
assert(!speakerNote(p,'g1').includes('data-seat-model'));
''')

    def test_per_role_dropdown_inheritance_reset_and_late_provider_replies(self):
        self.run_ui(r'''
state.providers=[{id:'codex',label:'Codex CLI',levels:['low','high']},
  {id:'claude',label:'Claude Code',levels:[]},{id:'openai',label:'OpenAI API',levels:[]}];
state.roles=[{id:'main',label:'主研究者'},{id:'value',label:'研究价值'},{id:'score',label:'Idea 评分'}];
state.project={id:'p1',config:{backend:'codex',model:'lead',reasoning_effort:'high',
  agent_models:{score:{backend:'claude',model:'sonnet',reasoning_effort:''}}}};
state.catalogs.set('p1/codex',{models:[{id:'lead',levels:['low','high']},{id:'second',levels:['low']}]});
state.catalogs.set('p1/claude',{models:[{id:'sonnet'},{id:'opus'}]});
const draft=state.routing=routingDraft(state.project);
assert.equal(Object.keys(routingChanges(draft,state.project)).length,0);
const value=agentRow(state.roles[1],draft);
assert(value.includes('跟随主研究者') && value.includes('Codex CLI · lead · high'));
const score=agentRow(state.roles[2],draft);
assert(score.includes('sonnet') && score.includes('opus') && !score.includes('lead'));
assert(!score.includes('data-field="reasoning_effort"'));
draft.main.model='second';
assert.equal(levelsFor(draft.main).join(','),'low');
draft.score.model='opus';
assert.equal(state.project.config.agent_models.score.model,'sonnet');
delete draft.score;
assert.equal(Object.keys(routingChanges(draft,state.project).agent_models).length,0);
draft.score={backend:'openai',model:'',reasoning_effort:''};
assert.throws(()=>routingChanges(draft,state.project),/Idea 评分/);
draft.score.model='stored-model';
state.catalogs.set('p1/claude',{models:[{id:'late-reply'}]});
const updated=agentRow(state.roles[2],draft);
assert(!updated.includes('late-reply') && updated.includes('stored-model'));
state.project.id='p2';
assert(!catalogFor('claude'));
assert.throws(()=>routingChanges(draft,state.project),/已切换/);
''')

    def test_assignment_only_does_not_toggle_review_and_notice_uses_saved_settings(self):
        self.run_ui(r'''
const p={id:'p',config:{backend:'codex',model:'lead',reasoning_effort:'',multi_agent:false}};
const draft=routingDraft(p);
draft.score={backend:'claude',model:'sonnet',reasoning_effort:''};
const changes=routingChanges(draft,p);
assert.deepEqual(Object.keys(changes),['agent_models']);
assert.match(savedNotice(changes,{...p.config,...changes}),/自动复核已关闭/);
assert.match(savedNotice(changes,{...p.config,...changes,multi_agent:true}),/自动复核已开启/);
assert.match(savedNotice({multi_agent:false},{multi_agent:false}),/已关闭/);
''')

    def test_starter_keeps_the_original_subject_and_never_sends_it(self):
        self.run_ui(r'''
for (const key of ['explore','refine','question']) {
  const draft = '一个领域之外的问题\n原文有换行';
  const out = templateText(key,draft);
  assert(out.startsWith(draft));
  assert.equal(templateText(key,out),out);
  assert(!templateText(key,'').includes('自演化智能体'));
}
const p={has_topic:false,title:'新的研究',stage:0,messages:[],events:[]};
assert(isNew(p)); assert.equal(nextStep(p),null);
p.has_topic=true;
assert(!isNew(p)); assert.equal(nextStep(p)[0],'run');
for (const stage of [2,4]) {
  const pause={...p,stage,can_continue:true};
  assert.equal(canChooseReviews(pause),stage===2);
  assert.equal(nextStep(pause)[0],'continue');
  assert.equal(nextStep({...pause,busy:true}),null);
  assert.equal(nextStep({...pause,pending_message:true})[0],'retry');
}
assert.equal(nextStep({...p,stage:5,status:'completed'}),null);
''')

    def test_prompt_to_checkpoints_and_final_result_in_old_and_new_projects(self):
        self.run_ui(r'''
const p = {stage:4,can_continue:true,messages:[],checkpoint_time:'2026-12-12',
  problem:'完整论证',events:[{tag:'direction',text:'前一阶段',time:'2026-12-09'},
    {id:2,tag:'search',text:'a',time:'2026-12-10'},{id:3,tag:'read',text:'b',time:'2026-12-11'}],
  discussion:{kind:'problem',focused:true,background:'领域背景',approaches:[],
    questions:[{question:'有何影响',priority:'优先理由',reason:'重要性'}]}};
assert.equal(groupsFor(p)[1].items.length,2);
assert.equal(groupsFor(p).at(-1).tag,'problem');
const view=timeline(p);
assert(view.includes('研究过程 · 2 条') && view.includes('领域背景'));
assert(view.includes('优先理由') && view.includes('你的问题'));
assert(!view.includes('复核意见'));
p.events.push({id:4,tag:'problem',text:'最新结论',time:'2026-12-13'});
assert.equal(groupsFor(p).filter(e=>e.tag==='problem').length,1);
p.review_notes=[{stage:'review_prior_work'}];
assert(timeline(p).includes('复核意见 · 1'));
p.stage=5; p.status='completed'; p.can_continue=false;
p.brief={title:'新的主张',research_claim:'这是最终研究主张。',sources:[]};
assert(timeline(p).includes('这是最终研究主张。'));
assert(reportText(p).includes('这是最终研究主张。'));
assert(!reportText(p).includes('完整论证'));
p.report='# 完整的原始报告'; assert.equal(reportText(p),p.report);
p.brief.idea_card={background:'目标',existing_methods:'已做到',problem:'具体困难',
 motivation:'动机重要性',idea:'关键思路',takeaway:'大胆假设<script>'};
const card=timeline(p);
for (const label of ['目标','已做到','具体困难','动机重要性','关键思路','大胆假设&lt;script&gt;','data-full-report','查看完整报告']) assert(card.includes(label),label);
assert(card.indexOf('具体困难') < card.indexOf('动机重要性'));
assert(!card.includes('完整的原始报告') && !card.includes('这是最终研究主张。'));
''')

    def test_review_decisions_and_score_are_readable_and_draft_only(self):
        self.run_ui(r'''
const p=state.project={id:'test',status:'completed',brief:{title:'Topic',research_claim:'Claim',sources:[]},
  discussion:{questions:[{question:'Original',decision:{issue:'Keep <original>?',judgment:'Read again',
      included:true,revisit_if:'New fact',sources:['[Paper](https://example.org)']}}]},
  review_notes:[{label:'已有工作',task:'Prior work',insight:'Check this',
    findings:[{question:'Original',challenge:'Still "missing"?',body:'Check the strongest answer.'}]}]};
let html,closed=false,tab='';
openResult=(_,value)=>{html=value;};
assert(scoreButton(p).includes('data-action="score"'));
p.busy=true;
assert(scoreButton(p).includes('disabled'));
p.busy=false;
showReviews(-1);
assert(html.includes('New fact') && html.includes('href="https://example.org"'));
assert(!html.includes('<original>'));
showReviews(0);
assert(html.includes('data-followup') && html.includes('&quot;missing&quot;'));
p.brief.score={overall:7,rationale:'Useful',improvement:'One change',objection:'Other reason',
  dimensions:[{score:6,label:'Novelty',reason:'Related work'}],comparisons:[
  {citation:'[Other](https://example.com)',basis:'正文',difference:'Different goal',locations:[]}]};
assert(scoreButton(p).includes('7/10') && !scoreButton(p).includes('data-action'));
assert(renderReport(p).includes('data-show-score'));
showScore();
assert(html.includes('One change') && html.includes('Related work') && html.includes('Different goal'));
assert(!html.includes('研究这个问题能学到什么'));
p.brief.score.learning=[{label:'如果猜想被推翻',text:'A different cause <script>alert(1)</script>'},
                         {label:'什么情况还分不清',text:'Missing signal'}];
showScore();
assert(html.includes('研究这个问题能学到什么') && html.includes('如果猜想被推翻'));
assert(html.includes('A different cause') && html.includes('Missing signal') && !html.includes('<script>'));
assert.equal(comparisonButton(p),'');
p.brief.group_count=5;
assert(comparisonButton(p).includes('data-action="compare"'));
p.brief.group_comparison={priority:'第 2 组',upside:'第 4 组',reason:'Read this <script>alert(1)</script>',
    findings:[{number:4,question:'Is this a risk?',gain:'A gain',risk:'A risk',sources:['[Paper](https://example.net)']}]};
assert(comparisonButton(p).includes('data-show-comparison') && !comparisonButton(p).includes('data-action'));
const saved=html;
showComparison();
assert(html.includes('5 组') && html.includes('Read this') && !html.includes('<script>'));
assert(html.includes('第 4 组 · Is this a risk?') && html.includes('href="https://example.net"'));
html=saved;
const [change,draft]=Array.from(html.matchAll(/data-followup="([^"]+)"/g),m=>m[1]);
assert(change.includes('One change') && change.includes('我原来的目标'));
const input={value:'Existing text',focus(){},setSelectionRange(){}};
globalThis.document={getElementById:id=>id==='composer'?input:{close(){closed=true;}}};
setTab=t=>{tab=t;}; resizeComposer=()=>{}; saveDraft=()=>{};
action=()=>{throw Error('should never send a follow-up');};
useFollowup(draft); useFollowup(draft);
assert(closed && tab==='discussion');
assert.equal(input.value,'Existing text\n\n'+draft);
assert(input.value.includes('Other reason'));
''')

    def test_judgment_details_quote_the_weak_link_in_a_draft_and_never_send(self):
        self.run_ui(r'''
const a={confidence:'low',level:'初步猜想',judgment:'Claim <name>。',basis:'Reason',
  assumption:'Missing information。',revisit_if:'A complete log',sources:['正文 · [Paper](https://example.org)']};
const p=state.project={id:'test',status:'completed',brief:{title:'Question',research_claim:'Claim',sources:[],assessment:a},
  review_notes:[{label:'研究价值',task:'Priority',findings:[{question:'Case',body:'Issue',assessment:a}]}]};
let html=renderReport(p);
for(const text of ['初步猜想','为什么这样判断','Reason','Missing information','A complete log','正文','href="https://example.org"'])
  assert(html.includes(text),text);
assert(html.includes('&lt;name&gt;') && !html.includes('<name>'));
assert(!judgmentPanel(null,'Question','claim'));
p.busy=true;
assert(!renderReport(p).includes('data-followup'));
p.busy=false;
openResult=(_,value)=>{html=value;};
showReviews(0);
const draft=html.match(/data-followup="([^"]+)"/)[1];
assert(draft.includes('研究价值') && draft.includes('Case') && draft.includes('Missing information'));
assert(!draft.includes('。」。'));
const input={value:'My note',focus(){},setSelectionRange(){}};
globalThis.document={getElementById:id=>id==='composer'?input:{close(){}}};
setTab=()=>{}; resizeComposer=()=>{}; saveDraft=()=>{};
action=()=>{throw Error('must not start a model');};
useFollowup(draft); useFollowup(draft);
assert.equal(input.value,'My note\n\n'+draft);
p.brief.score={overall:8,dimensions:[],comparisons:[],assessment:{...a,judgment:'Scorer reason'}};
showScore();
assert(html.includes('Scorer reason') && html.includes('评分者的判断'));
''')

    def test_paper_filter_keeps_notes_and_evidence_on_the_right_source(self):
        self.run_ui(r'''
const index = readingIndex({
  papers:[{id:'a',title:'Same title',venue:'NAACL',year:2025,authors:['Lee'],content_kind:'abstract'},
          {id:'b',title:'Same title',venue:'ACL',year:2026,content_kind:'full_text'}],
  literature_landscape:{notes:[{paper_id:'a',connection:'想法如何产生'}]},
  evidence:[{paper_id:'b',quote:'One exact line'}]
});
assert.equal(matchingPapers(index,'NaAcL Lee 2025 想法','notes')[0].paper.id,'a');
assert.equal(matchingPapers(index,'same','evidence')[0].paper.id,'b');
assert.equal(matchingPapers(index,'line','full')[0].paper.id,'b');
assert.equal(matchingPapers(index,'Lee','evidence').length,0);
assert(!paperCard({paper:{id:'p',title:'<b>raw</b>',url:'javascript:alert(1)'},evidence:[]}).includes('<a '));
assert(!projectRow({title:'<script>',id:'"onclick="x'},true).includes('<script>'));
''')

    def test_budget_edits_do_not_change_the_literature_source_or_models(self):
        self.run_ui(r'''
const cfg = {max_seconds:18000,max_calls:200,max_papers:6,timeout_s:1200,constraints:'',
  auto_search:true,multi_agent:false,search_venues:['ACL','ICLR'],search_source:'openalex',
  search_date_mode:'rolling',conference_policy:'latest',strategy_months:12,novelty_months:6,
  search_results_per_query:20,max_candidates:3};
const controls={};
for(const [k,v] of Object.entries(cfg)) controls[k]={value:String(v),checked:v};
controls.minutes={value:'300'};
assert.equal(JSON.stringify(editedSettings(controls,cfg)),'{}');
controls.max_calls.value='240';
assert.equal(JSON.stringify(editedSettings(controls,cfg)),'{"max_calls":240}');
Object.assign(cfg,{max_calls:240,team_mode:'groups',group_max_calls:0,group_max_seconds:0,group_parallelism:3});
Object.assign(controls,{team_mode:{value:'groups'},group_max_calls:{value:''},group_minutes:{value:''},
                        group_parallelism:{value:'2'}});
assert.equal(JSON.stringify(editedSettings(controls,cfg)),'{}');
''')

    def test_markdown_links_code_and_report_disclosures_are_safe_and_readable(self):
        source = ASSETS / 'app.js'
        script = r'''
const fs=require('fs'), vm=require('vm'), assert=require('assert');
const code=fs.readFileSync(process.argv[1],'utf8');
const context=vm.createContext({}); vm.runInContext(code,context);
const render=text=>vm.runInContext('markdown('+JSON.stringify(text)+')',context);
const safe=render('<script>alert(1)</script>\n\n[paper](https://example.org/\"onclick=\"evil)');
assert(safe.includes('&lt;script&gt;'));
assert(!safe.includes('<script>'));
assert(!safe.includes('href="https://example.org/"onclick='));
const example=render('`[paper](https://example.org)`');
assert(example.includes('<code>[paper](https://example.org)</code>'));
assert(!example.includes('<a '));
const links=render('[paper](https://example.org/?a=1&b=2) and https://example.org/paper');
assert(links.includes('href="https://example.org/?a=1&amp;b=2"'));
assert.equal((links.match(/<a /g)||[]).length,2);
const detail=render('<details>\n<summary>原文依据</summary>\n\n正文\n\n</details>');
assert(detail.includes('<details class="report-detail"><summary>原文依据</summary>'));
assert(!detail.includes('&lt;details&gt;'));
assert(render('<details onclick="evil">').includes('&lt;details onclick='));
'''
        subprocess.run(['node', '-e', script, str(source)], check=True, capture_output=True, text=True)

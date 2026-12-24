"""Structured calls for the optional method workspace. No experiment orchestration."""
from __future__ import annotations


CONCEPT_FIELDS = ('definition', 'deliverable', 'at_use', 'visible', 'unknown', 'role',
                  'added_value', 'assumption')


def schemas(obj, array, string, *, references=None, source_groups=None):
    text = string()
    ids = array(text)
    citations = array(string(references)) if references else ids
    request = obj(question=text, query=text, paper_ids=ids,
                  relation=string(['shared_obstacle', 'information_access', 'closest_work']))
    challenge = obj(premise=text, difficulty=text, cause=text, required_change=text,
                    distinguishing_case=text, general_problem=text, adjacent_field=text,
                    search_query=text)
    operation = dict(original_operation=text, original_condition=text, shared_structure=text,
                     adaptation=text, original_obstacle=text, missing_input=text, alternative=text)
    if source_groups:
        # A row cannot name a different source from the one owning its passages.
        alternatives = {key: array(obj(evidence_ids=array(string(group['evidence_ids'])), **operation))
                        for key, group in source_groups.items()}
        transfer = obj(by_source=obj(**alternatives), implication=text)
    else:
        transfer = obj(transfers=array(obj(paper_id=text, evidence_ids=ids, **operation)), implication=text)
    signal = obj(name=text, origin=text, access=string(['observed', 'training_only', 'unavailable', 'upstream']))
    step = obj(phase=string(['prepare', 'apply']), uses=ids, compute=text, result=text)
    fields = dict(challenge_id=text, input=text, operation=text, output=text, learning=text,
                  signals=array(signal), steps=array(step), effect=text, evidence_ids=citations)
    part = obj(**fields)
    written_part = obj(reader_question=text, **fields)
    route = obj(thesis=text, interpretation=text, parts=array(part), assumption=text, loss_if_removed=text)
    judgment = obj(challenge_id=text, replay=text, weak_link=text, question=text,
                   correction=text, action=string(['keep', 'repair', 'rebuild']), evidence_ids=citations)
    return {
        'method_concept': obj(goal_quote=text, definition=text, deliverable=text, at_use=text,
                              visible=text, unknown=text, role=text, added_value=text, assumption=text),
        'method_scope': obj(bottleneck=text, challenges=array(challenge),
                            concept_updates=array(obj(field=string(list(CONCEPT_FIELDS)), value=text, quote=text)),
                            withdrawals=array(obj(source=text, requirement=text, correction=text)),
                            requests=array(request), revision_focus=text, revision_targets=ids,
                            commitments=array(obj(source=text, requirement=text))),
        'method_scout': obj(gap=text, perspectives=array(obj(
            challenge_id=text, field=text, question=text, operation=text, query=text, alternate=text,
            purpose=string(['transfer', 'competing_principle', 'boundary'])))),
        'method_pick': obj(rationale=text, picks=array(obj(
            perspective=text, hit=text, why=text, question=text))),
        'method_transfer': transfer,
        'method_minimal': route, 'method_alternative': route,
        'method_compare': obj(choice=string(['A', 'B', 'combine']), rationale=text,
                              closest_response=text, difference=text, dispensable=text,
                              resolution=text, revisit=ids,
                              evidence_ids=citations),
        'method_walk': obj(findings=array(judgment), strongest_rival=text,
                           discriminating_prediction=text, requests=array(request)),
        'method_rebuild': obj(parts=array(part), change=text, assumption=text),
        'method_verify': obj(findings=array(judgment), resolution=text),
        'method_write': obj(thesis=text, transition=text, parts=array(written_part), connection=text,
                            contribution=text, prediction=text, evidence_ids=citations,
                            responses=array(obj(challenge_id=text, decision=string(['adopt', 'adapt', 'decline']),
                                                reason=text)), changes=text),
        'method_assess': obj(alignment=string(['aligned', 'different_goal']), fit=text, depth=text,
                             feasibility=text, rival=text,
                             strongest_assumption=text, next_decision=text,
                             rating=string(['promising', 'revise', 'rethink'])),
    }


LABELS = {
    'method_concept': '澄清目标、核心概念和使用时点',
    'method_scope': '从研究动机推导技术难点',
    'method_scout': '寻找未覆盖的领域和替代原理',
    'method_pick': '按难点选择跨领域原文',
    'method_transfer': '比较跨领域技术的适用条件',
    'method_minimal': '构思最简可行路线',
    'method_alternative': '独立构思另一条路线',
    'method_compare': '对照已有方法和两条路线',
    'method_walk': '逐步推演并质询关键假设',
    'method_rebuild': '重构受质询的技术步骤',
    'method_verify': '复核新的操作能否解决原难点',
    'method_write': '串起动机、挑战与技术方案',
    'method_assess': '独立评阅技术贡献',
}

# Keep the seven existing seats, including their per-role settings. No new
# mandatory agents or changes to the stages used for question discovery.
ROLES = {'method_concept': 'main', 'method_minimal': 'main', 'method_write': 'main',
         'method_scope': 'value', 'method_alternative': 'brainstorm',
         'method_scout': 'prior', 'method_pick': 'prior', 'method_transfer': 'prior',
         'method_compare': 'alternative',
         'method_walk': 'evidence', 'method_verify': 'evidence',
         'method_rebuild': 'brainstorm', 'method_assess': 'score'}

COMMON = """
这是用户主动选择的技术构思。anchor 是本版研究目标、已有回应、问题、动机和约束，必须贯穿所有方案。
concept 是对当前主张的操作性定义。按它核对交付物、使用时点、可见信息和相对简单路线的价值。
先前方法意见中仍有效的约束在 commitments，decision_memory 摘录曾被质询的设计和实际调整，不能代替论文证据。
不能为方便实现改题。feedback 是本轮方法意见，previous 是上版；保留仍成立的判断，优先修正受影响部分。
只把 evidence 内提供的原文当论文依据，paper_index 是选文线索。evidence_ids 只填本次提供的 ID。
新借鉴的技术只来自 transfer_paper_ids 内有正文支持的近半年顶会和顶刊论文。其余材料仅可交代已有工作与对照。
没有合适原文仍可独立构思，清楚标出哪些是自己的推断。
新的构思允许大胆推断。用自己的话说明依赖的事实与猜想，不能把推演写成实测。正文不用内部编号。
只返回指定结构。用通俗中文，围绕实质困难，跳过与当前技术无关的检查项。没有适用的引用可用空数组。
"""

REQUEST = """
requests 每项提出一个能改变设计选择的具体问题。优先复用已读内容，有缺口才查。query 用简短英文检索词，
paper_ids 最多两个现有 paper_index 的 ID，可留空。查询和现有论文至少给一种。相邻领域共用结构选
shared_obstacle，追溯关键信息来源选 information_access，查最接近的具体机制选 closest_work。
"""

FLOW = """
每个 part 给出真实的信息流。signals 只列外部输入，name 为短的唯一名字，origin 具体解释如何取得。
access 分 observed（运行可见）、training_only（离线监督）、unavailable（不可取得）、upstream（上一个难点的输出，name 用其 C 编号）。
steps 按顺序写。uses 只能引用本 part 已有信号名或之前的结果名。compute 说清算法和必要公式，出现符号就解释含义。
result 是新结果的短名字。prepare 表示事先拟合或建索引，产出可复用参数或资料。apply 是实际使用，不可偷看离线标签。
最后一个 apply 的结果用于输出。operation 用两三句说清主要操作，细节和公式只写在 steps，避免重复。
即使不训练也要写清推断规则。遇到无法直接观察的量，区分能估计的部分、估计依据和无法分辨的情况。
"""

ROUTE = """
先对照原话独立理解，不默认主研究者对概念的解释正确。interpretation 指出最影响路线的一条工作假设，
它是否由原始主张支持，若不成立如何改设计。不要把假设说成用户要求。
每个 challenge_id 只写一个 part，按提供的顺序覆盖所有难点。可能由同一个操作解决多个困难，毋须堆模块。
给出可复现的关键变换和下游用途。learning 交代参数、监督如何获得、如何训练或无需训练时的推断规则。
操作必须解释信号从何而来，不能用“模型判断/学习/模拟”替代这个推断。effect 说明哪个行为会怎样变。
thesis 用一句话交代核心原理。assumption 写最可能失效的前提，loss_if_removed 说明去掉核心操作会失去什么。
"""

TASKS = {
    'method_concept': """
先澄清概念，暂不提出算法、挑选论文或改变问题。goal_quote 从 anchor.research_claim 原文逐字摘一句关键目标。
definition 用通俗话说明这个课题里的技术概念具体指什么，不能只展开缩写。deliverable 写最终要交付或预测什么，
包括必要的单位与范围。at_use 写何时必须给出结果，visible 和 unknown 分清此刻可取得的信号与尚未发生或不能读取的信息。
role 说清中间过程如何服务最终目标，哪些内容只是可选载体。added_value 写它相对于直接做原任务应提供的独特能力。
assumption 写最影响方案但需要推断的一个前提。用户未指定的细节明确标为工作假设。各项简短具体，整体约 200 到 350 字。
""",
    'method_scope': """
premise 必须逐字摘取 anchor.problem、anchor.motivation 或 anchor.research_claim 中能引出难点的短句，不要改写。
general_problem 写去掉领域术语后仍成立的技术难题，adjacent_field 给出研究相同结构的相邻领域，search_query 写该领域具体英文检索词。
仅当 supplied_paper_ids 非空时才有额外材料。一般用每个难点最有用的技术原理分别检索，避开泛泛的方向词。
每个 query 聚焦 2 到 5 个有辨别力的英文关键词。优先跨领域解决同种结构的问题，勿伪造论文。
由原始动机倒推：现有最强回应正常发挥时还缺什么，为什么这个能力决定原目标？
先找出最重要的一个或两个互补困难，再找技术。不要先选模块。对每个困难写出必要变化和能区分两种原因的情形。
辨别信息不可见、表示丢失、目标奖励捷径、可用信息无法组合等原因。若有上一版，先说明修订影响哪一步；
局部修订在 revision_targets 只列受影响的旧 challenge_id，系统会保留原挑战。改变输出接口时也纳入依赖它的环节。
首轮、重新拆分困难、整体换路线用空数组。revision_focus 首轮可为空。最多两个阅读请求。已有充分资料时不必重复检索。
若 feedback 明确纠正概念、输出口径、信息可见性或使用条件，先用新理解推导难点。
在 concept_updates 中只给受影响的字段，value 是修正后的完整含义，quote 逐字摘自本轮反馈。
用户只是在提问、临时限制或质疑备选路线时不要重定义概念，返回空数组。不能把用户原始目标替换为更容易的子任务。
commitments 只新增用户明确要求后续沿用的约束，source 填本次 feedback_id，requirement 逐字摘自反馈中的原话。
程序会自动保留既有要求。只有用户明确撤销或替换了旧要求，才在 withdrawals 逐项复制之前的 source 和 requirement，
并把当前 feedback 的撤回原话逐字摘入 correction。除非明确撤回，不要删改旧要求。临时要求和单轮提问都不记。没有时给空数组。
""" + REQUEST,
    'method_scout': """
先看初轮实际读到的证据与 initial_questions，指出哪些技术操作仍缺解释，哪些检索困在了同一个领域。
把 bottleneck 当成待检验的判断。指出其中可能只在特定条件下成立的部分，并考虑现有方法的最强回应。
gap 概括这个判断和它会改变的选择。为仍会改变技术决定的缺口提出最多四个不同研究领域的搜索视角，兼顾各个 challenge_id。
每个视角填写一个已有难点编号、该领域的通用名称 field、要找的操作 operation 和能改变选择的具体问题 question。
用该领域自己的英文术语分别写 query 和 alternate。每个二到五个关键词。alternate 要换一个术语体系或切入点。
transfer 寻找可借鉴操作，competing_principle 寻找另一种解释或更简单原理，boundary 查明迁移失效条件。
同一研究社区内换几种模型名只算一个视角。问题合适时从三个或四个领域出发，覆盖充分可少选或返回空数组。
用户既有想法决定目标。不要把私有内容或具体数据复制到检索词中。只提出待查问题，不预先指定答案或论文。
""",
    'method_pick': """
各领域彼此独立检索，candidates 是按检索视角分组的标题与摘要。它们只帮助选文，不能直接证明技术有效或重复。
优先选能改变设计决定的正文，每个 perspective 最多选一个属于该组的 hit，同篇论文只选一次。
why 具体说明可能提供的原理，question 提出原文必须答清的操作和依赖条件。比较简单路线、不同方法和反例。
论文来自某个检索视角不代表它真的属于该领域。无实质相关性就跳过。rationale 说明取舍，空列表也可以。
""",
    'method_transfer': """
从已核对的论文正文中提炼最多五项可迁移的操作。先比较不同难点与不同领域能提供的原理，保留互补或互相挑战的发现。
同一种算法换名称无须重复。先根据 coverage_gap 和证据核对原难点的适用条件，指出发现的反例。再说明最值得借鉴的具体运算，回答每个跨领域问题时同时指出不能直接迁移的地方。每项只能绑定同一篇全文的 evidence_ids，且只能从 transfer_paper_ids 中选择。
其他论文只供理解原问题、直接对比，不能称为符合日期和会议期刊要求的技术来源。
original_obstacle 写原文在解决的困难。original_operation 还原核心计算，original_condition 写这套操作需要的输入与假设。
shared_structure 指出它和本课题难点共享的结构。missing_input 写本课题中失去的条件，若没有说明为什么可直接借用。
adaptation 具体说明保留和改变的操作。alternative 说明直接用原算法或更简单的方法会有什么不同。
引用要落在可复核的原文，只有作者声称的效果、没有算法细节时不要补造。
source_groups 按论文列出本次能用的正文引文。by_source 中每篇分别填操作列表，evidence_ids 只从同一组复制。
只在确有原文依据时写入对应的组。未采用的组返回空数组，所有组总计最多五项。implication 点明这些技术怎样改变选路。
""",
    'method_minimal': """
从已有最强方案出发，提出一个最小而充分的改动。优先复用真实可用的能力。解释它能改变原困难的哪个成因。
""" + ROUTE + FLOW,
    'method_alternative': """
独立从另一种信息来源、结构、推断原理或学习信号切入。借鉴其他领域时说明迁移限制，保留用户研究目标。
不假定需要训练，不为显得创新增加模块。提供原理上可辨别的路线。
""" + ROUTE + FLOW,
    'method_compare': """
先核对两位作者的 interpretation 和原始目标，resolution 写清有实际影响的分歧，依据什么采用哪种解释，
这会改变哪一步。若推荐路线仍依赖有问题的解释，revisit 只列需要重新设计的 challenge_id，否则给空数组。
区分增加了可见信息、利用同一信息改变了学习方式、仅改变了表述。不要假定直接方法只能学到平均值。不要用投票、文风、长度和复杂度选方案。匿名路线 A 与 B 共享同一目标。对照最接近的已有工作及它合理调优后的表现，
比较关键操作、所需信息与预期能力。讲清独特增量与可删部分。优先选择足以解释变化的简单路线。
只有各自解决不可互换的困难才 combine。证据不足以归因时直接比较最强朴素路线，避免声称文献空白。
重点比较哪一步实际增加了有用信息或改变了计算。若拿掉拟议过程、保留相同输入和计算预算，直接完成原任务会少什么？
""",
    'method_walk': """
作为未参与设计的技术质询者，以 anchor 原话为准。只收到路线选择，独立检验其假设，不受评审理由影响。
从原始输入逐步计算到目标，指出哪一步带来原目标需要的额外信息。若关键假设失效，允许建议换路线。
逐个 challenge_id 各给一项 finding。replay 写对外可核对的输入、具体操作、结果与下游用途。
寻找同样可见输入但要求不同输出的情况，排查未来信息、隐性人工标签和走捷径的监督。
weak_link 指出真正影响结论的步骤，correction 提出保住原目标的改法或维持理由。
检查程序定位的 flow_issues 以及它查不到的语义错误。question 要追到最难操作如何获得信号、怎样具体计算。
能成立用 keep，局部断点用 repair，原理不能支持目标用 rebuild。给出最强替代解释和能区分它的预测。
仅当资料会改变修正时，允许至多一次新补读。不要为评审而凑问题。
""" + REQUEST,
    'method_rebuild': """
只重做 challenges 指定的环节。按顺序逐一给出 parts。对照 comparison.resolution 与独立推演。
即使质询员接受原路线，被其他角色指出的概念分歧也应逐一回应。针对质询和补读，指出旧机制卡在哪一步，
换掉实际操作、信息来源或监督方式。允许推翻整条路线。保持其余环节的输入输出约定，交代改动与仍依赖的假设。
""" + FLOW,
    'method_verify': """
只复核重构环节。根据原 question 和评审指出的设计分歧，从实际输入重新走一遍。逐个 challenge_id 写 finding。检查新方案是否还在
用同一份不可见信息，是否只是把难点转交给另一个模型。有效用 keep，仍有问题用 repair 或 rebuild 并给出具体改法。
resolution 说明这轮追问改变了哪个设计决定，避免重复第一轮的质询。
""",
    'method_write': """
只展开 challenges 列出的部分。preserved_parts 会原样保留，整篇的过渡、接口与贡献仍需覆盖全部难点。
每条回应对应各 challenge 的最新质询。若有 realign，先按原始研究目标纠正偏离，保留有用的做法。
形成完整的当前方法。沿 anchor 的问题与动机写一段 transition，自然引出难点。thesis 一句说明核心思路。
每个 challenge_id 只写一个 part，与上文难点一一对应。写清 input、operation、output、learning、effect。
最困难的信息如何可靠获得必须展开，训练与使用阶段分开。connection 说清前一步如何使后一步成为可能，
若只有一个技术点则说明它如何作用于原目标。contribution 要与最接近的已有机制比较，prediction 给一个
有区分力的可观察后果。不要编造实验结果或输出实验计划。每条质询对应一个 response，采纳、调整或有理由地
保留原设计，修订写回具体操作。changes 说明本次实际改动和原因。读者只读过渡、核心操作和贡献也能复述
同一个研究故事。每个 part 的 reader_question 用读者会问的一句短问句点明难处，约 20 至 35 个字。
保留问题中的关键条件，用日常用语，避免内部编号、文献名、算法名或整段背景。operation 直接回答这个问题，
用两三句说清用什么输入、做什么操作、为什么有帮助。默认卡片展示 thesis、reader_question、operation、
contribution 和本轮 changes，合计约 400 至 600 个汉字。推导、公式和评审过程留在详情里。
""" + FLOW,
    'method_assess': """
将设计实际得到的对象和使用时点与 anchor 原目标比较。只有替换了研究目标、回避了核心难题才用 different_goal，
fit 要指出怎样回到原问题。技术不够好、证据尚少或存在风险仍用 aligned，另在 rating 评价。
只评独立拿到的最终方法。fit 说明解决的是原问题的哪一部分，depth 指出实质变化及其来源，
feasibility 检查实际可见输入与必要的假设。rival 说最强简单替代或其他收益来源。指出影响最大的
一个假设与下一项设计决定。依据机制给定性意见，不预测录用，不把没有实验当失败，不按模块数量加分。
""",
}

INSTRUCTIONS = {name: COMMON + task for name, task in TASKS.items()}

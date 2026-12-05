/* Compatible helpers for the existing static course sites. No content is generated. */
(function(root,factory){'use strict';const api=factory(root);if(typeof module==='object'&&module.exports)module.exports=api;else root.MedicalLibrary=api;})(typeof window!=='undefined'?window:globalThis,function(root){
 'use strict';
 const TYPE_NAMES={A1:'A1型题',A2:'A2型题',A3A4:'A3/A4型题',X:'X型多选题',single:'单选题（待细分）',multiple:'多选题',term:'名词解释',short:'简答题',case:'病例分析题',image:'实验识图',fill:'填空题',matching:'配伍题'};
 const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'})[c]);
 const config=()=>root.MEDICAL_LIBRARY_CONFIG||{};
 const course=()=>config().courseId||'course';
 const safeUrl=v=>{try{const u=new URL(v);return u.protocol==='https:'&&!u.username&&!u.password?u.href:'';}catch{return '';}};
 function metadata(q,source='',id=course()){
  const entry=(config().questionMetadata||{})[(source?source+':':'')+q.id]||{};
  const chapter=q.chapter||q.chapterId||'';
  const defaults=(config().chapterMetadata||{})[chapter]||{};
  return {...defaults,...entry,chapter,system:q.system||entry.system||defaults.system||'',diseaseIds:q.diseaseIds||entry.diseaseIds||[],knowledgeIds:q.knowledgeIds||entry.knowledgeIds||(chapter?[chapter]:[]),courseId:id};
 }
 function type(q,source=''){
  const explicit=q.examType||metadata(q,source).examType;
  if(explicit&&Object.hasOwn(TYPE_NAMES,explicit))return explicit;
  const raw=q.questionType||q.type||'single';return raw==='multiple'?'X':raw;
 }
 function uncertain(q){return !q||!!(q.requiresReview||q.autoGrade===false||q.answerVerified===false||['draft','needs-review','legacy-imported','pending','disputed','unverified','rejected'].includes(q.review?.status||q.review)||/存疑|待核|未核|不完整|答案冲突|相关但需补核/.test(q.reviewStatus||''));}
 function matches(q,source,filters={}){
  const m=metadata(q,source);
  return (!filters.type||filters.type==='all'||type(q,source)===filters.type||['single','multiple'].includes(filters.type)&&(q.questionType||q.type)===filters.type)
   &&(!filters.system||filters.system==='all'||m.system===filters.system)
   &&(!filters.disease||filters.disease==='all'||m.diseaseIds.includes(filters.disease))
   &&(!filters.knowledge||filters.knowledge==='all'||m.knowledgeIds.includes(filters.knowledge));
 }
 function select(name,label,values,value,attribute='data-ml-filter'){
  return `<label class="ml-select">${esc(label)}<select ${attribute}="${esc(name)}" aria-label="${esc(label)}"><option value="all">全部${esc(label)}</option>${values.map(([id,title])=>`<option value="${esc(id)}"${value===id?' selected':''}>${esc(title)}</option>`).join('')}</select></label>`;
 }
 function facets(list,source,filters={}){
  const ms=list.map(q=>metadata(q,source)),c=config(),distinct=k=>[...new Set(ms.flatMap(m=>m[k]||[]))].filter(Boolean);
  const names=c.labels||{};
  return select('system','系统',distinct('system').map(x=>[x,names[x]||x]),filters.system)+select('disease','疾病',distinct('diseaseIds').map(x=>[x,(c.diseases||[]).find(d=>d.id===x)?.name||names[x]||x]),filters.disease)+select('knowledge','知识点',distinct('knowledgeIds').map(x=>[x,names[x]||x]),filters.knowledge);
 }
 function typeOptions(value='all',attribute='data-ml-filter',name='type',extras=true){return select(name,'题型',Object.entries(TYPE_NAMES).filter(([k])=>extras||['term','short'].includes(k)),value,attribute);}
 const memory={};let storageError='';
 const storage=()=>root.CourseSync?.storage||root.localStorage;
 function read(){if(memory[course()]&&storageError)return memory[course()];try{const x=JSON.parse(storage()?.getItem('medical-library:v1:'+course())||'null');return x?.version===1?{version:1,favorites:Array.isArray(x.favorites)?x.favorites.filter(v=>typeof v==='string'):[],mastered:Array.isArray(x.mastered)?x.mastered.filter(v=>typeof v==='string'):[],reviewed:x.reviewed&&typeof x.reviewed==='object'?x.reviewed:{}}:{version:1,favorites:[],mastered:[],reviewed:{}};}catch{return memory[course()]||{version:1,favorites:[],mastered:[],reviewed:{}};}}
 function toggle(kind,id){const s=read(),field=kind==='mastered'?'mastered':'favorites';s[field]=s[field].includes(id)?s[field].filter(x=>x!==id):[...s[field],id];s.reviewed[id]=new Date().toISOString();memory[course()]=s;try{const store=storage();if(!store)throw Error('storage unavailable');store.setItem('medical-library:v1:'+course(),JSON.stringify(s));storageError='';return true;}catch{storageError='本次标记暂未保存，请检查浏览器存储设置。';return false;}}
 function statusButtons(id){const s=read();return `<div class="ml-actions"><button type="button" class="tiny-btn button" data-ml-favorite="${esc(id)}" aria-pressed="${s.favorites.includes(id)}">${s.favorites.includes(id)?'★ 已收藏':'☆ 收藏'}</button><button type="button" class="tiny-btn button" data-ml-mastered="${esc(id)}" aria-pressed="${s.mastered.includes(id)}">${s.mastered.includes(id)?'已掌握 · 改为待复习':'标记已掌握'}</button></div>`;}
 function favoriteButton(id){return `<button type="button" class="tiny-btn button" data-ml-favorite="${esc(id)}" aria-pressed="${read().favorites.includes(id)}">${read().favorites.includes(id)?'★ 已收藏':'☆ 收藏'}</button>`;}
 function click(e){const b=e.target.closest('[data-ml-favorite],[data-ml-mastered]');if(!b)return false;e.preventDefault();toggle(b.hasAttribute('data-ml-favorite')?'favorites':'mastered',b.dataset.mlFavorite||b.dataset.mlMastered);return true;}
 function notice(){return storageError?`<p class="ml-error" role="alert">${esc(storageError)}</p>`:'';}
 function resourcesPage(){const entries=(config().sharedResources||[]).filter(r=>safeUrl(r.url));return `<div class="page-head"><div><h1>共享学习资料</h1><p>原始课件与教材由独立共享网盘保存。知识点、题目与图谱仍在本网站学习。</p></div></div><section class="content-panel topic-card">${entries.length?entries.map(r=>`<p><a class="button btn btn-primary" href="${esc(safeUrl(r.url))}" target="_blank" rel="noopener noreferrer">${esc(r.title||'打开共享资料')} ↗</a></p>`).join(''):'<p>共享资料入口尚未设置。</p>'}<p class="muted">网站内的来源文件名、年份和页码仍保留，便于到共享资料中核对。</p></section>`;}
 function sourceRecord(s,year=''){return `<div class="page-head"><h1>${esc(s.name||s.title||s.id)}</h1></div><section class="content-panel"><h2>资料来源</h2>${year}<p>本页保留来源索引，用于核对知识点和题目。原文件在独立共享网盘管理。</p><a class="button" href="#materials">共享学习资料</a></section>`;}
 function keywords(c){if(Array.isArray(c.keywords)&&c.keywords.length)return c.keywords;return String(c.answer||c.referenceAnswer||'').split(/[。；;\n]/).map(x=>x.trim()).filter(Boolean).slice(0,6);}
 function recitation(data){
  const normalize=s=>String(s||'').replace(/[\s？?：:]/g,'');
  const bank=['legacy','recall','practice'].flatMap(source=>(data[source]||[]).filter(q=>!q.archiveOnly&&!q.mergedInto&&['term','short'].includes(q.questionType)));
  const cards=(data.recitation||[]).map(c=>{const same=bank.find(q=>normalize(q.prompt||q.stem)===normalize(c.prompt));const definition=/^(?:什么是|何谓|名词解释[：:]?|解释[：:]?)[^？?，,；;]+[？?]?$/.test(c.prompt);return {...c,questionType:c.questionType||same?.questionType||(definition?'term':'short')};});
  const stems=new Set(cards.map(c=>String(c.prompt).replace(/[\s？?：:]/g,'')));
  for(const source of ['legacy','recall','practice'])for(const q of data[source]||[]){if(q.archiveOnly||q.mergedInto||!['term','short'].includes(q.questionType))continue;const stem=q.prompt||q.stem;if(stems.has(String(stem).replace(/[\s？?：:]/g,'')))continue;
   cards.push({id:'bank-'+source+'-'+q.id,prompt:stem,answer:q.courseReferenceAnswer||q.answer||q.originalAnswer||'',module:q.module||'immunology',chapter:q.chapter,questionType:q.questionType,source:q.pptCitation||q.citation||q.source||'',sourceRefs:q.sourceRefs,requiresReview:uncertain(q)||!q.answer&&!q.courseReferenceAnswer,questionId:q.id,questionSource:source,keywords:q.keywords});stems.add(String(stem).replace(/[\s？?：:]/g,''));
  }return cards;
 }
 function reciteCard(c,{mastered=false,chapter='',years='',source=''}={}){const pending=uncertain(c)||!c.answer;return `<article class="flashcard ${mastered?'mastered':''}" data-card="${esc(c.id)}"><span class="label">${esc(chapter)} · ${esc(TYPE_NAMES[c.questionType]||'问答')} · ${pending?'答案存疑':mastered?'已掌握':'待复习'}</span>${years}<h3>${esc(c.prompt)}</h3><div class="answer" hidden>${esc(c.answer).replace(/\n/g,'<br>')}</div><details class="ml-keywords"><summary>关键词 / 原答案提纲</summary><ul>${keywords(c).map(k=>`<li>${esc(k)}</li>`).join('')}</ul></details>${pending?'<p class="xt-review-note">保留原答案供核对，不参与掌握自评。</p>':''}<div class="flash-foot"><button type="button" class="tiny-btn primary" data-reveal="${esc(c.id)}" aria-expanded="false">翻转查看答案</button>${favoriteButton('recite:'+c.id)}<button type="button" class="tiny-btn" data-mastery="${esc(c.id)}"${pending?' disabled':''}>${mastered?'改为待复习':'标记已掌握'}</button><small>来源：${esc(source)}</small></div></article>`;}
 function related(chapter,knowledge=''){
  const ds=(config().diseases||[]).filter(d=>(d.chapterIds||[]).includes(chapter)&&(!knowledge||!d.knowledgeIds?.length||d.knowledgeIds.includes(knowledge))),atlas=(config().chapterMetadata||{})[chapter]?.atlasLinks||[];
  if(!ds.length&&!atlas.length)return '';
  return `<div class="ml-related"><strong>关联学习</strong>${ds.map(d=>`<a class="link" href="#diseases/${esc(d.id)}">${esc(d.name)}</a>`).join('')}${atlas.filter(a=>safeUrl(a.url)).map(a=>`<a class="link" href="${esc(safeUrl(a.url))}">${esc(a.title)}</a>`).join('')}</div>`;
 }
 const SECTIONS=[['overview','疾病概述'],['etiology','病因'],['pathogenesis','发病机制'],['pathology','病理改变'],['clinical','临床表现'],['investigations','辅助检查'],['diagnosis','诊断'],['treatmentPrinciples','治疗原则']];
 function diseasesPage(id=''){
  const list=config().diseases||[],d=list.find(x=>x.id===id);
  if(!id)return `<div class="page-head"><div><h1>系统疾病</h1><p>按疾病串联已有知识点、正常组织对照与习题。当前先整理已有课件支持的机制示例。</p></div></div><div class="chapter-grid">${list.map(x=>`<a class="chapter-card" href="#diseases/${esc(x.id)}"><h2>${esc(x.name)}</h2><p>${esc(x.systemLabel)} · 机制示例</p></a>`).join('')}</div>`;
  if(!d)return '<h1>未找到疾病专题</h1><a href="#diseases">返回疾病目录</a>';
  return `<div class="page-head"><div><a href="#diseases">← 系统疾病</a><h1>${esc(d.name)}</h1><p>${esc(d.systemLabel)} · 已有课件支持的机制示例</p></div></div>${statusButtons('disease:'+d.id)}${SECTIONS.map(([key,title])=>`<section class="topic-card content-panel"><h2>${title}</h2>${(d[key]||[]).length?d[key].map(x=>`<p>${esc(x.text)}</p><p class="citation">${esc(x.citation)}</p>`).join(''):'<p class="muted">尚未整理</p>'}</section>`).join('')}<section class="topic-card content-panel"><h2>相关图谱</h2>${(d.atlasLinks||[]).map(a=>`<p><a class="link" href="${esc(safeUrl(a.url))}">${esc(a.title)}</a></p>`).join('')||'<p>尚无已核对图谱关联</p>'}</section><section class="topic-card content-panel"><h2>关联题目与知识点</h2>${(d.chapterIds||[]).map(c=>`<p><a class="link" href="#chapter/${esc(c)}">${esc((config().labels||{})[c]||c)}</a></p>`).join('')}${(d.questionLinks||[]).map(q=>`<p><a class="link" href="#bank" data-bank-module="${esc(q.module)}" data-bank-tab="${esc(q.source)}" data-bank-question="${esc(q.id)}">${esc(q.title)}</a></p>`).join('')}</section>`;
 }
 return {TYPE_NAMES,SECTIONS,esc,safeUrl,metadata,type,uncertain,matches,facets,typeOptions,read,toggle,click,notice,statusButtons,favoriteButton,resourcesPage,sourceRecord,keywords,recitation,reciteCard,related,diseasesPage};
});

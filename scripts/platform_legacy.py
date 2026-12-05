"""Lossless regional-anatomy adapter; canonical medical fields remain editable."""
from pathlib import Path
from urllib.parse import urlsplit
import json,copy
from platform_contracts import VERSION,digest,canonical,REPOS
def base(id,sources,status='legacy-imported'):
 return {'id':id,'schemaVersion':VERSION,'sourceRecords':sources,'review':{'status':status,'by':None}}
def export_regional(data,sites,seed_hash):
 sites=Path(sites);repo='regional-anatomy-class';cid=data['id'];source_index={};import_id='import:regional-anatomy:legacy-v1'
 origin=[{'sourceId':import_id,'role':'provenance','locator':{'snapshotSha256':seed_hash}}]
 unknown={'status':'unknown','license':None,'evidence':None,'reviewedBy':None}
 source_index[import_id]={**base(import_id,[{'sourceId':import_id,'role':'provenance'}]),'title':'Regional anatomy phase-two data export','uri':'','rights':copy.deepcopy(unknown),'contentSha256':seed_hash}
 def ensure_source(id,title='',uri=''):
  if id not in source_index:source_index[id]={**base(id,origin),'title':title or id,'uri':uri,'rights':copy.deepcopy(unknown)}
  return id
 def refs(raw,role):
  rows=[]
  for r in raw or []:
   sid=r.get('sourceId') or 'external:'+digest(r.get('url','').encode())[:24]
   ensure_source(sid,r.get('file') or r.get('title') or sid,r.get('url',''))
   rows.append({'sourceId':sid,'role':role,'locator':{k:r[k] for k in ['pages','paragraphs','imageNumbers'] if k in r},'legacy':copy.deepcopy(r)})
  return rows
 resources=[]
 for r in data['resources']:
  uri='site://'+repo+'/'+r['url'] if r.get('url') else ''
  source_index[r['id']]={**base(r['id'],origin),'title':r['name'],'uri':uri,'rights':copy.deepcopy(unknown),'compatibility':{'resource':copy.deepcopy(r)}};resources.append(r['id'])
 manifest=json.loads((sites/repo/'optimized/manifest.json').read_text(encoding='utf8'));assets=[];by_path={}
 source_by_image={x['url']:x.get('sourceId') for x in data['images']}
 for r in manifest['images']:
  aid='sha256:'+r['sha256'];by_path[r['original']]=aid
  sid=source_by_image.get(r['original']) or import_id;ensure_source(sid)
  if any(x['id']==aid for x in assets):continue
  variants=[]
  for name,v in r['variants'].items():
   p=sites/repo/v['path'];variants.append({'role':'thumbnail' if name=='thumb' else 'preview','uri':'site://'+repo+'/'+v['path'],'sha256':digest(p.read_bytes()),'bytes':p.stat().st_size,'width':v['width'],'height':v['height']})
  assets.append({**base(aid,[{'sourceId':sid,'role':'image'}]),'kind':'raster','original':{'uri':'site://'+repo+'/'+r['original'],'sha256':r['sha256'],'bytes':r['bytes'],'width':r['width'],'height':r['height']},'renditions':variants,'rights':copy.deepcopy(unknown)})
 knowledge={};chapter_records=[];topic_order={};original_order=[];note_order=[]
 def add_knowledge(k,view,chapter=None):
  kid=k['id'];srefs=refs(k.get('refs'),view)+refs(k.get('externalRefs'),'external')
  if kid not in knowledge:knowledge[kid]={**base(kid,srefs or origin,'needs-review' if k.get('review')=='pending' else 'legacy-imported'),'courseId':cid,'chapterId':chapter or k.get('chapterId'),'title':k['title'],'body':{'format':'plain','text':k['body']},'entityIds':[],'compatibility':{'views':{}}}
  record=knowledge[kid]
  if record['title']!=k['title'] or record['body']['text']!=k['body']:raise ValueError('Conflicting legacy knowledge ID '+kid)
  record['compatibility']['views'][view]={'keys':list(k),'extra':{key:copy.deepcopy(value) for key,value in k.items() if key not in ['id','title','body','refs','externalRefs']},'refs':refs(k.get('refs'),view),'externalRefs':refs(k.get('externalRefs'),'external')}
  return kid
 for c in data['chapters']:
  ids=[add_knowledge(k,'topic',c['id']) for k in c['topics']];topic_order[c['id']]=ids
  chapter_records.append({**base(c['id'],refs([{'sourceId':x} for x in c.get('sourceIds',[])],'chapter') or origin),'courseId':cid,'title':c['title'],'knowledgeIds':ids,'order':c.get('number'),'compatibility':{'extra':{k:copy.deepcopy(v) for k,v in c.items() if k not in ['id','title','topics']}}})
 for k in data['knowledgeOriginal']:original_order.append(add_knowledge(k,'original',k.get('chapterId')))
 for k in data['reviewNotes']:note_order.append(add_knowledge(k,'note',k.get('chapterId')))
 questions=[]
 mapped=['id','chapterId','type','stem','options','answer','referenceAnswer','explanation','image','answerImage','refs','answerRefs','externalRefs']
 for q in data['questions']:
  answer={'kind':'choice' if q['type'] in ['single','multiple'] else 'text','optionIds':copy.deepcopy(q.get('answer',[])),'text':q.get('referenceAnswer',''),'explanation':q.get('explanation',''),'imageAssetId':by_path.get(q.get('answerImage'))}
  questions.append({**base(q['id'],refs(q.get('refs'),'question')+refs(q.get('answerRefs'),'answer')+refs(q.get('externalRefs'),'external') or origin,'needs-review' if q.get('review')=='pending' else 'legacy-imported'),'courseId':cid,'chapterId':q.get('chapterId'),'type':q['type'],'stem':q['stem'],'options':copy.deepcopy(q.get('options',[])),'answer':answer,'imageAssetId':by_path.get(q.get('image')),'compatibility':{'keys':list(q),'extra':{k:copy.deepcopy(v) for k,v in q.items() if k not in mapped}}})
 course={**base(cid,origin),'title':data['name'],'status':'ready','chapterIds':[c['id'] for c in data['chapters']],'enabledFeatures':['knowledge','mnemonics','photos','bank','recite','notes','wrong','history'],'subject':'regional-anatomy','semester':data['semester']}
 ext={'adapter':'regional-v1','runtimeBase':{k:copy.deepcopy(v) for k,v in data.items() if k not in ['chapters','resources','questions','images','reviewNotes','knowledgeOriginal']},'resourceOrder':resources,'originalOrder':original_order,'noteOrder':note_order,'imageBindings':[{'assetId':by_path[x['url']],'legacy':copy.deepcopy(x)} for x in data['images']]}
 record={model:[] for model in ['Course','Chapter','Knowledge','Question','Asset','Source','Entity','LearningState']}
 record.update(Course=[course],Chapter=chapter_records,Knowledge=list(knowledge.values()),Question=questions,Asset=assets,Source=list(source_index.values()))
 return record,ext
def legacy_regional(bundle):
 records=bundle['records'];ext=bundle['extensions'];course=records['Course'][0];cid=course['id'];repo='regional-anatomy-class'
 if ext.get('adapter')!='regional-v1':raise ValueError('This compiler supports regional-v1 only; no bulk course migration')
 index={model:{r['id']:r for r in rows} for model,rows in records.items()};result=copy.deepcopy(ext['runtimeBase']);result['id']=cid;result['name']=course['title'];result['semester']=course['semester']
 def cite(rows,role):
  refs=[]
  for r in rows:
   if r.get('role')!=role:continue
   raw=copy.deepcopy(r.get('legacy',{}))
   if 'sourceId' in raw:raw['sourceId']=r['sourceId']
   refs.append(raw)
  return refs
 def uri(aid):
  if not aid:return None
  value=index['Asset'][aid]['original']['uri'];u=urlsplit(value)
  return u.path.lstrip('/') if u.scheme=='site' and u.netloc==repo else value
 def know(kid,view):
  k=index['Knowledge'][kid];v=k['compatibility']['views'][view];r=copy.deepcopy(v['extra']);values={'id':k['id'],'title':k['title'],'body':k['body']['text'],'refs':cite(v['refs'],view),'externalRefs':cite(v['externalRefs'],'external')}
  for key,value in values.items():
   if key in v['keys']:r[key]=value
  return r
 result['chapters']=[]
 for id in course['chapterIds']:
  c=index['Chapter'][id];r=copy.deepcopy(c['compatibility']['extra']);r.update(id=c['id'],title=c['title'],topics=[know(k,'topic') for k in c['knowledgeIds']]);result['chapters'].append(r)
 result['resources']=[]
 for id in ext['resourceOrder']:
  s=index['Source'][id];r=copy.deepcopy(s['compatibility']['resource']);r['id']=id;r['name']=s['title'];u=urlsplit(s['uri']);r['url']=u.path.lstrip('/') if u.scheme=='site' and u.netloc==repo else s['uri'];result['resources'].append(r)
 result['questions']=[]
 for q in records['Question']:
  keys=q['compatibility']['keys'];r=copy.deepcopy(q['compatibility']['extra']);a=q['answer'];fields={'id':q['id'],'chapterId':q.get('chapterId'),'type':q['type'],'stem':q['stem'],'options':q['options'],'answer':a['optionIds'],'referenceAnswer':a['text'],'explanation':a['explanation'],'image':uri(q.get('imageAssetId')),'answerImage':uri(a.get('imageAssetId')),'refs':cite(q['sourceRecords'],'question'),'answerRefs':cite(q['sourceRecords'],'answer'),'externalRefs':cite(q['sourceRecords'],'external')}
  for key,value in fields.items():
   if key in keys:r[key]=copy.deepcopy(value)
  result['questions'].append(r)
 result['reviewNotes']=[know(k,'note') for k in ext['noteOrder']];result['knowledgeOriginal']=[know(k,'original') for k in ext['originalOrder']]
 result['images']=[]
 for binding in ext['imageBindings']:
  r=copy.deepcopy(binding['legacy']);r['url']=uri(binding['assetId']);result['images'].append(r)
 return result
def compile_regional(bundle):
 data=legacy_regional(bundle);core={k:v for k,v in data.items() if k not in ['questions','reviewNotes','knowledgeOriginal']};core.update(questions=[],reviewNotes=[],knowledgeOriginal=[])
 compact=lambda x:json.dumps(x,ensure_ascii=False,separators=(',',':'))
 index={'schemaVersion':'1.0.0','courseId':data['id'],'chapters':[{'id':c['id'],'title':c['title'],'knowledgeIds':[k['id'] for k in c['topics']]} for c in data['chapters']],'questionCount':len(data['questions'])}
 return {'data.js':'window.STUDY_DATA='+compact(core)+';\n','study-index.js':'/* Standard course core is already assembled. */\n','study-questions.js':'if(window.STUDY_DATA)Object.assign(window.STUDY_DATA,'+compact({'questions':data['questions']})+');\n','study-notes.js':'if(window.STUDY_DATA)Object.assign(window.STUDY_DATA,'+compact({k:data[k] for k in ['reviewNotes','knowledgeOriginal']})+');\n','course-index.json':json.dumps(index,ensure_ascii=False,indent=2)+'\n'}

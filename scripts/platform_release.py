"""License-driven independent artifacts. Never copies a repository wholesale."""
from pathlib import Path
import copy,json,re,zipfile,io
from xml.etree import ElementTree as ET
from platform_contracts import *
from platform_generic import compile_generic
PORTAL=Path(__file__).resolve().parents[1];SITES=PORTAL.parent

def generated_source():
 id='source:generated-release-navigation'
 return {'id':id,'schemaVersion':VERSION,'sourceRecords':[{'sourceId':id,'role':'navigation-code'}],'review':{'status':'approved'},'title':'自动生成的导航与状态说明（不含教材内容）','uri':'','rights':{'status':'owned','license':'project-generated-navigation','evidence':'Project-generated navigation and status labels only; no claim over third-party medical material','reviewedBy':'local-build-tool','allowDerivatives':True}}

def grant_for(ledger,uri,sha,source_id=None):
 for g in reversed(ledger.get('grants',[])):
  match=(g.get('scope','asset')=='asset' and g.get('uri')==uri or g.get('scope')=='source' and g.get('sourceId')==source_id)
  if match and g.get('sha256')==sha and redistributable(g):return copy.deepcopy(g)
 return None

def atlas_bundle(ledger):
 base=SITES/'medical-atlas';manifest=load_json(base/'optimized/manifest.json');origin=generated_source();records={m:[] for m in MODELS};records['Source']=[origin];asset_ids=[];excluded=[]
 for row in manifest['images']:
  uri='site://medical-atlas/'+row['original'];grant=grant_for(ledger,uri,row['sha256'])
  if not grant or not grant.get('allowDerivatives'):
   excluded.append({'kind':'Asset','id':'sha256:'+row['sha256'],'uri':uri,'reason':'No exact original+derivative redistribution approval'});continue
  sid='source:atlas-file:'+row['sha256'][:24];rights={k:grant[k] for k in ['status','license','evidence','reviewedBy','allowDerivatives']};source={**origin,'id':sid,'title':grant.get('sourceTitle',row['original']),'uri':grant.get('sourceUri',''),'sourceRecords':[{'sourceId':sid,'role':'original'}],'rights':rights};records['Source'].append(source)
  variants=[]
  for role,v in row['variants'].items():
   p=base/v['path'];variants.append({'role':'thumbnail' if role=='thumb' else 'preview','uri':'site://medical-atlas/'+v['path'],'sha256':digest(p.read_bytes()),'bytes':p.stat().st_size,'width':v['width'],'height':v['height']})
  aid='sha256:'+row['sha256'];asset_ids.append(aid);records['Asset'].append({'id':aid,'schemaVersion':VERSION,'sourceRecords':[{'sourceId':sid,'role':'image'}],'review':{'status':'legacy-imported'},'kind':'raster','original':{'uri':uri,'sha256':row['sha256'],'width':row['width'],'height':row['height'],'bytes':row['bytes']},'renditions':variants,'rights':rights})
 cid='medical-atlas-public';chapter_id='chapter:authorized-atlas';chapters=[chapter_id] if asset_ids else []
 if chapters:records['Chapter']=[{'id':chapter_id,'schemaVersion':VERSION,'sourceRecords':origin['sourceRecords'],'review':{'status':'draft'},'courseId':cid,'title':'已登记授权的图谱','knowledgeIds':[],'assetIds':list(dict.fromkeys(asset_ids))}]
 records['Course']=[{'id':cid,'schemaVersion':VERSION,'sourceRecords':origin['sourceRecords'],'review':{'status':'draft'},'title':'医学图谱公开资源目录','status':'partial','chapterIds':chapters,'enabledFeatures':['photos'] if chapters else []}]
 return {'manifest':{'schemaVersion':VERSION,'courseId':cid},'records':records,'extensions':{'adapter':'generic-v1'},'inputs':[],'packageDir':str(PORTAL)},excluded

def permitted_bundle(bundle,ledger):
 b=copy.deepcopy(bundle);r=b['records'];excluded=[];origin=generated_source();sources={s['id']:s for s in r['Source']}
 for s in sources.values():
  grant=grant_for(ledger,s.get('uri'),s.get('contentSha256'),s['id'])
  if grant:s['rights']={**s['rights'],**{k:grant[k] for k in ['status','license','evidence','reviewedBy','allowDerivatives'] if k in grant}}
 allowed_sources={id for id,s in sources.items() if redistributable(s.get('rights',{}))};link_sources={id for id,s in sources.items() if permitted_link(s)}
 def provenance(record):return all(c.get('sourceId') in allowed_sources or c.get('role') in ['external','link'] and c.get('sourceId') in link_sources for c in record['sourceRecords'])
 assets=[]
 for a in r['Asset']:
  grant=grant_for(ledger,a['original']['uri'],a['original']['sha256'])
  owners=[sources.get(c.get('sourceId')) for c in a['sourceRecords'] if c.get('role') not in ['external','link']]
  if not grant and not redistributable(a['rights']) and owners and all(s and redistributable(s['rights']) and s['rights'].get('allowDerivatives') is True for s in owners):a['rights']=copy.deepcopy(owners[0]['rights'])
  if grant:a['rights']={**a['rights'],**{k:grant[k] for k in ['status','license','evidence','reviewedBy','allowDerivatives'] if k in grant}}
  if not redistributable(a['rights']) or not provenance(a) or a.get('renditions') and not a['rights'].get('allowDerivatives'):excluded.append({'kind':'Asset','id':a['id'],'reason':'Asset/source/derivative rights incomplete'})
  else:assets.append(a)
 r['Asset']=assets;asset_ids={a['id'] for a in assets};entity_ids={e['id'] for e in r['Entity'] if provenance(e)}
 for model in ['Knowledge','Question','Entity']:
  keep=[]
  for row in r[model]:
   refs=[row.get('imageAssetId'),row.get('answer',{}).get('imageAssetId')]
   ok=provenance(row) and all(not a or a in asset_ids for a in refs) and all(e in entity_ids for e in row.get('entityIds',[]))
   if ok:keep.append(row)
   else:excluded.append({'kind':model,'id':row['id'],'reason':'Content source or resource rights incomplete'})
  r[model]=keep
 knowledge_ids={k['id'] for k in r['Knowledge']};chapters=[]
 for c in r['Chapter']:
  c['knowledgeIds']=[k for k in c['knowledgeIds'] if k in knowledge_ids];c['assetIds']=[a for a in c.get('assetIds',[]) if a in asset_ids]
  if c['knowledgeIds'] or c['assetIds'] or any(q.get('chapterId')==c['id'] for q in r['Question']):
   c['sourceRecords']=[s for s in c['sourceRecords'] if s['sourceId'] in allowed_sources|link_sources] or copy.deepcopy(origin['sourceRecords']);chapters.append(c)
 r['Chapter']=chapters;r['Course'][0]['chapterIds']=[c['id'] for c in chapters];r['Course'][0]['sourceRecords']=copy.deepcopy(origin['sourceRecords']);r['LearningState']=[]
 for s in r['Source']:
  if s['id'] not in allowed_sources|link_sources:excluded.append({'kind':'Source','id':s['id'],'reason':'Source redistribution/link approval missing'})
 r['Source']=[s for s in r['Source'] if s['id'] in allowed_sources|link_sources]+[origin]
 source_ids={s['id'] for s in r['Source']}
 for s in r['Source']:
  # A retained lawful link must not depend on a withheld source record. Its
  # registration remains self-identifying; full provenance stays private.
  s['sourceRecords']=[c for c in s['sourceRecords'] if c['sourceId'] in source_ids] or [{'sourceId':s['id'],'role':'source-registration'}]
 # Source.uri is provenance, not automatic permission to attach the raw PDF/PPTX.
 for s in r['Source']:
  if s.get('uri') and not s['uri'].startswith('https://'):s['uri']=''
 return b,excluded

def closure(files,bundle):
 errors=[];checked=0
 for name,body in files.items():
  if name.endswith('.html'):
   text=body.decode('utf8') if isinstance(body,bytes) else body
   for uri in re.findall(r'(?:src|href)="([^"]+)"',text):
    if uri.startswith('#'):continue
    if urlsplit(uri).scheme:errors.append('External executable/embedded resource in HTML: '+uri);continue
    path=uri.removeprefix('./').split('?',1)[0].split('#',1)[0]
    if path not in files:errors.append('Missing HTML reference '+path)
    checked+=1
 for asset in bundle['records']['Asset']:
  for item in [asset['original']]+asset.get('renditions',[]):
   # compile_generic rewrites each URI to this deterministic content address.
   uri=item['sha256']+Path(urlsplit(item['uri']).path).suffix.lower();name='assets/'+uri
   if name not in files or digest(files[name])!=item['sha256']:errors.append('Missing/incorrect original or rendition '+asset['id'])
   checked+=1
 for name,body in files.items():
  if name.endswith('.css'):
   text=body.decode('utf8') if isinstance(body,bytes) else body
   for uri in re.findall(r'url\(\s*[\"\x27]?([^\)\"\x27\s]+)',text)+re.findall(r'@import\s+[\"\x27]([^\"\x27]+)',text):
    if urlsplit(uri).scheme or uri.startswith('//'):errors.append('External CSS resource disallowed: '+uri)
    elif uri.split('?',1)[0].removeprefix('./') not in files:errors.append('Missing CSS reference '+uri)
    checked+=1
  if name.endswith('.js') and name!='course-data.js':
   text=body.decode('utf8') if isinstance(body,bytes) else body
   if re.search(r'\b(?:fetch|importScripts|import)\s*\(',text):errors.append('Additional JS network modules require an explicit release closure adapter')
  if name.endswith('.svg'):
   try:
    for node in ET.fromstring(body).iter():
     if node.tag.split('}')[-1] in ['script','foreignObject']:errors.append('Active SVG disallowed')
     for key,value in node.attrib.items():
      if key.lower().startswith('on') or key.split('}')[-1]=='href' and not value.startswith('#') or 'url(' in value:errors.append('Unclosed SVG reference')
   except ET.ParseError:errors.append('Invalid SVG')
 return {'valid':not errors,'errors':errors,'checkedReferences':checked,'originalPathsVerified':len(bundle['records']['Asset'])}

def build_release(bundle,excluded,out,site):
 cfg=load_json(PORTAL/'config/resource-budget.json');limit=cfg['sites'][site]['hardBytes'];result=validate(bundle,SITES)
 if not result['valid']:return {'ready':False,'errors':result['errors'],'created':False},2
 rights=public_rights(bundle)
 if not rights['allowed']:return {'ready':False,'errors':rights['blocked'],'created':False},3
 public=copy.deepcopy(bundle)
 # Publish only the fields consumed by the v1 reader, never arbitrary private
 # compatibility payloads, processing paths or review correspondence.
 common={'id','schemaVersion','sourceRecords','review'}
 fields={'Course':{'title','status','chapterIds','enabledFeatures','semester','subject'},'Chapter':{'courseId','title','knowledgeIds','assetIds','order'},'Knowledge':{'courseId','chapterId','title','body','entityIds'},'Question':{'courseId','chapterId','type','stem','options','answer','imageAssetId'},'Asset':{'title','kind','original','renditions','rights'},'Source':{'title','uri','rights','contentSha256'},'Entity':{'type','names','aliases'},'LearningState':set()}
 for model in MODELS:
  public['records'][model]=[{k:v for k,v in row.items() if k in common|fields[model]} for row in public['records'][model]]
  for row in public['records'][model]:
   row['review']={'status':row['review']['status']};row['sourceRecords']=[{k:v for k,v in c.items() if k in ['sourceId','role','locator']} for c in row['sourceRecords']]
 for model in ['Source','Asset']:
  for row in public['records'][model]:
   row['rights']={k:v for k,v in row['rights'].items() if k in ['status','license','evidence','reviewedBy','allowDerivatives']};proof=row['rights'].get('evidence','');row['rights']['evidence']='proof-sha256:'+digest(proof.encode());row['rights']['reviewedBy']='rights-record-on-file'
 files=compile_generic(public);refs=closure(files,public)
 if not refs['valid']:return {'ready':False,'closure':refs,'created':False},2
 release={'schemaVersion':VERSION,'site':site,'ready':not excluded,'withheldCount':len(excluded),'assetCount':len(public['records']['Asset']),'files':{n:{'sha256':digest(b),'bytes':len(b)} for n,b in files.items()},'capacityBudgetBytes':limit}
 files['release-manifest.json']=(json.dumps(release,ensure_ascii=False,indent=2)+'\n').encode('utf8');bytes_total=sum(len(b) for b in files.values())
 if bytes_total>limit:return {'ready':False,'created':False,'bytes':bytes_total,'budgetBytes':limit,'reason':'CAPACITY_EXCEEDED'},3
 existing=Path(out)/'.generated-state.json'
 if existing.exists():
  stale=set(load_json(existing)['files'])-set(files)
  if stale:return {'ready':False,'created':False,'reason':'NEW_RELEASE_TARGET_REQUIRED','retainedPreviousFiles':len(stale),'hint':'Use a new output directory for the changed/revoked resource set. Previous files are preserved, not part of the new release.'},3
 # Rights-withheld builds are explicit safe holding catalogs, never complete sites.
 status=write_owned(out,files,'platform-independent-release-v1');buffer=io.BytesIO()
 with zipfile.ZipFile(buffer,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
  for name in sorted(files):
   info=zipfile.ZipInfo(name,date_time=(1980,1,1,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;z.writestr(info,files[name])
 archive=Path(str(out)+'.zip');body=buffer.getvalue()
 if archive.exists():
  # Existing ZIP can only be replaced if recorded by this owned artifact.
  record=Path(str(out)+'.zip.sha256')
  if not record.exists() or digest(archive.read_bytes())!=record.read_text().strip():raise ValueError('ZIP was modified; preserved')
 if not archive.exists() or archive.read_bytes()!=body:archive.write_bytes(body)
 Path(str(out)+'.zip.sha256').write_text(digest(body)+'\n',encoding='ascii')
 return {'ready':not excluded,'created':True,'site':site,'publishTreeBytes':bytes_total,'zipBytes':len(body),'zipSha256':digest(body),'budgetBytes':limit,'withinBudget':True,'withheldCount':len(excluded),'includedAssets':len(public['records']['Asset']),'closure':refs,'changedFileCount':len(status['changedFiles']),'archive':str(archive.resolve()),'originalsDeleted':0,'deploymentPerformed':False,'reason':'RIGHTS_WITHHELD_SAFE_HOLDING_ONLY' if excluded else 'READY_FOR_REVIEW'},3 if excluded else 0

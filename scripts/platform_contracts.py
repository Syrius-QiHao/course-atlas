"""Small, explicit v1 course contract validator. No network or document parsing."""
from pathlib import Path,PurePosixPath
from urllib.parse import urlsplit,unquote
import json,re,hashlib,copy
VERSION='1.0.0'
MODELS=['Course','Chapter','Knowledge','Question','Asset','Source','Entity','LearningState']
REPOS=['course-atlas','medical-atlas','regional-anatomy-class','disease-biology-class']
ID=re.compile(r'^[A-Za-z0-9][A-Za-z0-9:._-]{0,180}$')
REVIEW=['draft','needs-review','legacy-imported','approved','rejected']
def digest(data):return hashlib.sha256(data).hexdigest()
def canonical(value):return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode('utf8')
def load_json(path):return json.loads(Path(path).read_text(encoding='utf-8-sig'))
def safe_path(base,value):
 if not isinstance(value,str) or not value or '\\' in value or ':' in value:raise ValueError('Unsafe package path: '+str(value))
 value=unquote(value);parts=PurePosixPath(value).parts
 if value.startswith('/') or any(x in ['..','.git'] for x in parts):raise ValueError('Unsafe package path: '+value)
 target=(Path(base)/value).resolve()
 if not target.is_relative_to(Path(base).resolve()):raise ValueError('Path escapes package: '+value)
 return target
def asset_file(uri,package,sites):
 u=urlsplit(uri)
 if u.scheme=='site':
  if u.netloc not in REPOS:raise ValueError('Unknown local site: '+u.netloc)
  return safe_path(Path(sites)/u.netloc,u.path.lstrip('/'))
 if u.scheme:raise ValueError('Asset import does not fetch external URLs')
 return safe_path(package,uri)
def valid_uri(uri,external=True):
 if not isinstance(uri,str):return False
 if uri=='':return True
 u=urlsplit(uri)
 if u.username or u.password or '\\' in uri:return False
 if u.scheme=='https':return external and bool(u.netloc)
 if u.scheme=='site':
  if u.netloc not in REPOS:return False
  value=unquote(u.path);return not any(x in ['..','.git'] for x in PurePosixPath(value).parts)
 if u.scheme or uri.startswith('/'):return False
 try:safe_path(Path.cwd(),uri);return True
 except ValueError:return False
def markdown_record(path):
 text=Path(path).read_text(encoding='utf-8-sig')
 if not text.startswith('---json\n'):raise ValueError('Markdown requires ---json front matter')
 front,separator,body=text[8:].partition('\n---\n')
 if not separator:raise ValueError('Markdown front matter is not closed')
 record=json.loads(front)
 if record.pop('model',None)!='Knowledge':raise ValueError('Markdown v1 supports Knowledge only')
 record['body']={'format':'markdown','text':body};return record
def read_package(folder):
 folder=Path(folder);manifest=load_json(folder/'manifest.json')
 if manifest.get('schemaVersion')!=VERSION:raise ValueError('Unsupported package schemaVersion')
 if set(manifest.get('collections',{}))-set(MODELS):raise ValueError('Unknown collection model')
 result={model:[] for model in MODELS};inputs=[{'path':'manifest.json','sha256':digest((folder/'manifest.json').read_bytes())}]
 for model,name in manifest['collections'].items():
  p=safe_path(folder,name);b=p.read_bytes();value=json.loads(b.decode('utf-8-sig'))
  result[model]=value if isinstance(value,list) else [value];inputs.append({'path':name,'sha256':digest(b)})
 for name in manifest.get('markdown',[]):
  p=safe_path(folder,name);result['Knowledge'].append(markdown_record(p));inputs.append({'path':name,'sha256':digest(p.read_bytes())})
 if manifest.get('extensions'):
  p=safe_path(folder,manifest['extensions']);extensions=load_json(p);inputs.append({'path':manifest['extensions'],'sha256':digest(p.read_bytes())})
 else:extensions={}
 return {'manifest':manifest,'records':result,'extensions':extensions,'inputs':inputs,'packageDir':str(folder.resolve())}
def validate(bundle,sites=None,verify_assets=True):
 records=bundle['records'];errors=[];warnings=[];index={}
 def error(where,msg):errors.append({'at':where,'message':msg})
 required={'Course':['title','status','chapterIds','enabledFeatures'], 'Chapter':['courseId','title','knowledgeIds'], 'Knowledge':['courseId','title','body'], 'Question':['courseId','type','stem','options','answer'], 'Asset':['kind','original','renditions','rights'], 'Source':['title','uri','rights'], 'Entity':['type','names','aliases'], 'LearningState':['courseId','storageKey','legacyVersion','payload','scope']}
 for model in MODELS:
  index[model]={}
  for n,r in enumerate(records.get(model,[])):
   where=model+'/'+str(n)
   if not isinstance(r,dict):error(where,'Record must be an object');continue
   for key in ['id','schemaVersion','sourceRecords','review']+required[model]:
    if key not in r:error(where,'Missing '+key)
   if not isinstance(r.get('id'),str) or not ID.fullmatch(r.get('id','')) or r.get('id') in ['__proto__','constructor','prototype']:error(where,'Invalid stable ID')
   elif r['id'] in index[model]:error(where,'Duplicate ID '+r['id'])
   else:index[model][r['id']]=r
   if r.get('schemaVersion')!=VERSION:error(where,'Unsupported schemaVersion')
   if not isinstance(r.get('sourceRecords'),list) or not r['sourceRecords']:error(where,'Provenance sourceRecords required')
   if not isinstance(r.get('review'),dict) or r['review'].get('status') not in REVIEW:error(where,'Invalid review status')
 if len(records.get('Course',[]))!=1:error('Course','Exactly one course required')
 def ref(model,id,where,optional=False):
  if optional and id is None:return
  if not isinstance(id,str):error(where,'Reference must be a stable string ID');return
  if id not in index[model]:error(where,'Unknown '+model+' reference: '+str(id))
 for model,rows in records.items():
  for r in rows:
   if not isinstance(r,dict):continue
   where=model+'/'+str(r.get('id'))
   def array(key):
    value=r.get(key,[])
    if not isinstance(value,list):error(where,key+' must be an array');return []
    if key in ['chapterIds','knowledgeIds','assetIds']:
     strings=[v for v in value if isinstance(v,str)]
     if len(strings)!=len(set(strings)):error(where,'Duplicate '+key+' reference')
    return value
   for source in array('sourceRecords'):
    if not isinstance(source,dict):error(where,'Invalid source record');continue
    ref('Source',source.get('sourceId'),where)
   if 'courseId' in r:ref('Course',r['courseId'],where)
   if 'chapterId' in r:ref('Chapter',r['chapterId'],where,True)
   if model=='Course':
    if r.get('status') not in ['planned','framework','partial','ready']:error(where,'Invalid construction status')
    if not isinstance(r.get('enabledFeatures'),list):error(where,'enabledFeatures must be an array')
    for id in array('chapterIds'):ref('Chapter',id,where)
   if model=='Chapter':
    for id in array('knowledgeIds'):ref('Knowledge',id,where)
    for id in array('assetIds'):ref('Asset',id,where)
   if model=='Knowledge':
    if not isinstance(r.get('body'),dict) or r['body'].get('format') not in ['plain','markdown'] or not isinstance(r['body'].get('text'),str):error(where,'Invalid knowledge body')
    for id in array('entityIds'):ref('Entity',id,where)
   if model=='Question':
    qtype=r.get('type');answer=r.get('answer',{});options=r.get('options')
    if not isinstance(answer,dict):error(where,'Answer must be an object');answer={}
    if qtype not in ['single','multiple','term','short','image','case','fill','matching']:error(where,'Unsupported question type')
    if not isinstance(r.get('stem'),str) or not r['stem'].strip():error(where,'Empty stem')
    if not isinstance(options,list):error(where,'Options must be an array');options=[]
    ids=[x.get('id') for x in options if isinstance(x,dict)]
    if len(ids)!=len(options) or any(not isinstance(x,str) for x in ids) or len(ids)!=len(set(ids)):error(where,'Invalid/duplicate option IDs');ids=[x for x in ids if isinstance(x,str)]
    if qtype in ['single','multiple']:
     chosen=answer.get('optionIds',[])
     if not isinstance(chosen,list) or any(x not in ids for x in chosen):error(where,'Answer references unknown options')
     elif (r['review'].get('status') if isinstance(r.get('review'),dict) else None) not in ['needs-review','draft'] and (not chosen or qtype=='single' and len(chosen)!=1):error(where,'Verified choice requires an answer')
    for id in [r.get('imageAssetId'),answer.get('imageAssetId')]:
     if id:ref('Asset',id,where)
   if model=='Entity':
    if not isinstance(r.get('names'),dict) or not r['names'].get('zh'):error(where,'Entity Chinese name required')
    if not isinstance(r.get('aliases'),list):error(where,'Entity aliases must be an array')
   if model=='LearningState':
    if r.get('scope')!='example-only':error(where,'Content importer cannot apply real learning records')
    if r.get('legacyVersion')!=1 or not isinstance(r.get('payload'),dict) or r['payload'].get('version')!=1:error(where,'Legacy storage version must remain 1')
    if r.get('storageKey')!='wmu-course-study:v1:'+r.get('courseId',''):error(where,'Storage namespace changed')
   if model in ['Source','Asset']:
    rights=r.get('rights',{})
    if not isinstance(rights,dict):error(where,'Rights must be an object');rights={}
    if rights.get('status') not in ['unknown','restricted','owned','approved','public-domain','link-only']:error(where,'Explicit rights status required')
    if rights.get('status') in ['unknown','restricted']:warnings.append({'at':where,'message':'Not cleared for public redistribution'})
   if model=='Source' and not valid_uri(r.get('uri','')):error(where,'Unsafe source URI')
   if model=='Asset':
    for rendition in [r.get('original',{})]+array('renditions'):
     if not isinstance(rendition,dict):error(where,'Rendition must be an object');continue
     uri=rendition.get('uri');sha=rendition.get('sha256')
     if not valid_uri(uri):error(where,'Unsafe asset URI');continue
     if not isinstance(sha,str) or not re.fullmatch('[0-9a-f]{64}',sha):error(where,'SHA-256 required');continue
     if verify_assets and sites and not urlsplit(uri).scheme=='https':
      try:
       p=asset_file(uri,bundle['packageDir'],sites)
       if digest(p.read_bytes())!=sha:error(where,'Asset hash mismatch: '+uri)
      except (ValueError,OSError) as e:error(where,str(e))
 return {'valid':not errors,'errors':errors,'warnings':warnings,'counts':{m:len(records.get(m,[])) for m in MODELS}}
def redistributable(rights):
 return isinstance(rights,dict) and rights.get('status') in ['owned','approved','public-domain'] and all(isinstance(rights.get(k),str) and rights[k].strip() for k in ['license','evidence','reviewedBy'])

def permitted_link(source):
 rights=source.get('rights',{});uri=source.get('uri','')
 return isinstance(rights,dict) and rights.get('status')=='link-only' and valid_uri(uri) and uri.startswith('https://') and all(isinstance(rights.get(k),str) and rights[k].strip() for k in ['license','evidence','reviewedBy'])

def public_rights(bundle):
 blocked=[]
 for model in ['Source','Asset']:
  for r in bundle['records'][model]:
   rights=r.get('rights',{});rights=rights if isinstance(rights,dict) else {};status=rights.get('status')
   evidence=rights.get('evidence');license=rights.get('license');reviewer=rights.get('reviewedBy')
   if not redistributable(rights) and not (model=='Source' and permitted_link(r)):blocked.append({'model':model,'id':r['id'],'reason':'Explicit redistribution evidence, license and reviewer are required'})
   if model=='Asset' and r.get('renditions') and rights.get('allowDerivatives') is not True:blocked.append({'model':model,'id':r['id'],'reason':'Explicit permission for image derivatives is required'})
 sources={s['id']:s for s in bundle['records'].get('Source',[])}
 for model in ['Knowledge','Question','Entity','Asset']:
  for row in bundle['records'].get(model,[]):
   if any(permitted_link(sources.get(c.get('sourceId'),{})) and c.get('role') not in ['external','link'] for c in row.get('sourceRecords',[])):blocked.append({'model':model,'id':row['id'],'reason':'External-link approval does not authorize copying medical content'})
 return {'allowed':not blocked,'blocked':blocked}
def write_owned(folder,files,kind):
 folder=Path(folder);marker=folder/'.generated-state.json';previous=load_json(marker) if marker.exists() else None
 if folder.exists() and any(folder.iterdir()) and not previous:raise ValueError('Output is not an owned generated directory: '+str(folder))
 if previous and previous.get('generator')!=kind:raise ValueError('Output belongs to another generator')
 if previous:
  for name,sha in previous['files'].items():
   p=safe_path(folder,name)
   if p.exists() and digest(p.read_bytes())!=sha:raise ValueError('Generated file was manually edited; preserved: '+str(p))
 folder.mkdir(parents=True,exist_ok=True);hashes=dict(previous['files']) if previous else {};changed=[]
 for name,body in files.items():
  if not isinstance(body,bytes):body=body.encode('utf8')
  p=safe_path(folder,name);sha=digest(body);hashes[name]=sha
  if p.exists() and previous and name not in previous['files'] and digest(p.read_bytes())!=sha:raise ValueError('Unmanaged existing file differs; preserved: '+str(p))
  if not p.exists() or digest(p.read_bytes())!=sha:
   p.parent.mkdir(parents=True,exist_ok=True);tmp=p.with_name(p.name+'.tmp');tmp.write_bytes(body);tmp.replace(p);changed.append(name)
 marker.write_text(json.dumps({'generator':kind,'files':hashes},ensure_ascii=False,indent=2),encoding='utf8',newline='\n')
 return {'changedFiles':changed,'fileHashes':hashes}

"""Generic static renderer and reversible local preview, reusing platform v1."""
from pathlib import Path
import copy,json,re
from platform_contracts import *
PORTAL=Path(__file__).resolve().parents[1];SITES=PORTAL.parent

def compile_generic(bundle):
 records=copy.deepcopy(bundle['records']);files={};assets_by_sha={}
 for asset in records['Asset']:
  for item in [asset['original']]+asset.get('renditions',[]):
   uri=item['uri']
   if urlsplit(uri).scheme=='https':raise ValueError('Remote image embedding is disabled; register a link-only Source instead')
   p=asset_file(uri,bundle['packageDir'],SITES);body=p.read_bytes()
   if digest(body)!=item['sha256']:raise ValueError('Image changed after validation: '+str(p))
   ext=p.suffix.lower()
   if ext not in ['.jpg','.jpeg','.png','.webp','.gif','.tif','.tiff','.bmp','.svg','.pdf','.bin']:raise ValueError('Unsupported resource file type '+ext)
   name='assets/'+item['sha256']+ext;files[name]=body;item['uri']=name;assets_by_sha[item['sha256']]=name
 # LearningState remains a separate protected domain; it never ships with content.
 records['LearningState']=[]
 for source in records['Source']:
  source.pop('localFile',None);source.pop('selection',None)
 for name in ['index.html','app.js','styles.css']:
  files[name]=(PORTAL/'shared/course-template'/name).read_bytes()
 files['course-data.js']=('window.STANDARD_COURSE_DATA='+json.dumps(records,ensure_ascii=False,separators=(',',':'))+';\n').encode('utf8')
 return files

def compare_packages(current,prior=None):
 diff={};duplicates=[]
 for model in MODELS:
  now={r['id']:r for r in current['records'][model]};old={r['id']:r for r in (prior or {}).get('records',{}).get(model,[])}
  diff[model]={'added':sorted(set(now)-set(old)),'removed':sorted(set(old)-set(now)),'changed':sorted(k for k in set(now)&set(old) if canonical(now[k])!=canonical(old[k]))}
  if model in ['Knowledge','Question']:
   seen={}
   for r in now.values():
    key=digest(canonical(r.get('body') if model=='Knowledge' else {'stem':r.get('stem'),'options':r.get('options'),'answer':r.get('answer')}))
    if key in seen:duplicates.append({'model':model,'ids':[seen[key],r['id']],'action':'review-only; never delete automatically'})
    else:seen[key]=r['id']
 return {'models':diff,'identical':all(not values for d in diff.values() for values in d.values()),'exactContentDuplicates':duplicates}

def snapshot_preview(bundle,out,files):
 out=Path(out);marker=out/'.preview-state.json'
 if out.exists() and any(out.iterdir()) and not marker.exists():raise ValueError('Preview target is not owned by this tool')
 previous=load_json(marker) if marker.exists() else {'versions':[],'active':None}
 for name,sha in previous.get('controlHashes',{}).items():
  p=safe_path(out,name)
  if p.exists() and digest(p.read_bytes())!=sha and digest(p.read_bytes().replace(b'\r\n',b'\n'))!=sha:raise ValueError('Preview control file was edited; preserved')
 revision=digest(canonical({'records':bundle['records'],'files':{n:digest(b if isinstance(b,bytes) else b.encode()) for n,b in files.items()}}))[:24]
 target=out/'revisions'/revision;payload={**files,'package-snapshot.json':json.dumps(bundle,ensure_ascii=False,indent=2)+'\n'}
 status=write_owned(target,payload,'platform-local-preview-v1')
 if revision not in previous['versions']:previous['versions'].append(revision)
 old=previous['active'];previous.update(active=revision,previous=old if old!=revision else previous.get('previous'),learningStorageWritten=False)
 return activate_preview(out,previous),{'revision':revision,'previous':old,'changedFileCount':len(status['changedFiles']),'output':str(target.resolve()),'learningStorageWritten':False}

def activate_preview(out,state):
 out=Path(out);revision=state['active']
 if not re.fullmatch('[0-9a-f]{24}',revision):raise ValueError('Invalid preview revision')
 path=out/'revisions'/revision;owned=load_json(path/'.generated-state.json')
 for name,sha in owned['files'].items():
  if digest(safe_path(path,name).read_bytes())!=sha:raise ValueError('Stored preview revision was edited; rollback refused')
 html='<!doctype html><meta charset="utf-8"><meta http-equiv="refresh" content="0;url=./revisions/'+revision+'/index.html"><a href="./revisions/'+revision+'/index.html">打开本地预览</a>\n'
 for name,sha in state.get('controlHashes',{}).items():
  p=safe_path(out,name)
  if p.exists() and digest(p.read_bytes())!=sha and digest(p.read_bytes().replace(b'\r\n',b'\n'))!=sha:raise ValueError('Preview control file was edited; preserved')
 out.mkdir(parents=True,exist_ok=True);(out/'index.html').write_bytes(html.encode('utf8'));state['controlHashes']={'index.html':digest(html.encode())};(out/'.preview-state.json').write_text(json.dumps(state,ensure_ascii=False,indent=2)+'\n',encoding='utf8',newline='\n')
 return state
def rollback_preview(out,revision=None):
 out=Path(out);state=load_json(out/'.preview-state.json');revision=revision or state.get('previous')
 if revision not in state['versions']:raise ValueError('No known backup revision selected')
 old=state['active'];state.update(active=revision,previous=old);activate_preview(out,state)
 return {'active':revision,'previous':old,'filesDeleted':0,'learningStorageWritten':False}

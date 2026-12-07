"""Static medical-course tooling. Local imports/builds only; no deploy command."""
from pathlib import Path
import argparse,json,sys,hashlib,re,copy,subprocess,urllib.request
from platform_contracts import *
from platform_legacy import export_regional,compile_regional,legacy_regional
PORTAL=Path(__file__).resolve().parents[1];SITES=PORTAL.parent
def emit(result,report=None):
 if report:
  p=Path(report);p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8',newline='\n')
 print(json.dumps({k:v for k,v in result.items() if k not in ['files','records','external','warnings','blocked','repositories','outputs']},ensure_ascii=False,indent=2))
def get_bundle(folder):
 folder=Path(folder)
 if (folder/'bundle.json').exists():return load_json(folder/'bundle.json')
 return read_package(folder)
def do_validate(args):
 bundle=get_bundle(args.package);r=validate(bundle,SITES,not args.no_assets);emit(r,args.report);return 0 if r['valid'] else 2
def do_import(args):
 bundle=get_bundle(args.package);r=validate(bundle,SITES)
 if not r['valid']:emit(r,args.report);return 2
 fingerprint=digest(canonical({'records':bundle['records'],'extensions':bundle['extensions'],'inputs':bundle['inputs']}))
 bundle['contentFingerprint']=fingerprint
 status=write_owned(args.out,{'bundle.json':json.dumps(bundle,ensure_ascii=False,indent=2)+'\n'},'medical-data-import-v1')
 r.update(contentFingerprint=fingerprint,changedFileCount=len(status['changedFiles']),output=str(Path(args.out).resolve()),inputFiles=len(bundle['inputs']))
 emit(r,args.report);return 0
def do_compile(args):
 bundle=get_bundle(args.package);r=validate(bundle,SITES)
 if not r['valid']:emit(r,args.report);return 2
 if args.public:
  rights=public_rights(bundle)
  if not rights['allowed']:emit({'compiled':False,'publicReleaseAllowed':False,'blockedCount':len(rights['blocked']),'blocked':rights['blocked']},args.report);return 3
 adapter=bundle.get('extensions',{}).get('adapter','regional-v1')
 if adapter=='regional-v1':files=compile_regional(bundle);owner='regional-legacy-adapter-v1'
 elif adapter=='generic-v1':
  from platform_generic import compile_generic
  files=compile_generic(bundle);owner='generic-course-v1'
 else:raise ValueError('Unsupported compiler adapter '+str(adapter))
 status=write_owned(args.out,files,owner)
 emit({'compiled':True,'mode':'public-candidate' if args.public else 'local-only','output':str(Path(args.out).resolve()),'counts':r['counts'],'changedFileCount':len(status['changedFiles']),'learningStorageWritten':False,'outputBytes':sum(len(s if isinstance(s,bytes) else s.encode('utf8')) for s in files.values())},args.report);return 0
def do_export(args):
 data=load_json(args.legacy);record,ext=export_regional(data,SITES,digest(canonical(data)))
 names={m:m.lower()+'.json' for m in MODELS};manifest={'schemaVersion':VERSION,'packageId':'regional-anatomy-standard-v1','courseId':data['id'],'publicationMode':'local-only','collections':names,'extensions':'extensions.json','markdown':[]}
 files={'manifest.json':json.dumps(manifest,ensure_ascii=False,indent=2)+'\n','extensions.json':json.dumps(ext,ensure_ascii=False,indent=2)+'\n'}
 files.update({names[m]:json.dumps(record[m],ensure_ascii=False,indent=2)+'\n' for m in MODELS})
 status=write_owned(args.out,files,'regional-standard-export-v1');emit({'exported':True,'localOnly':True,'counts':{m:len(v) for m,v in record.items()},'changedFileCount':len(status['changedFiles'])},args.report);return 0
def do_publication(args):
 bundle=get_bundle(args.package);r=validate(bundle,SITES);rights=public_rights(bundle)
 result={'valid':r['valid'],'publicReleaseAllowed':r['valid'] and rights['allowed'],'blockedCount':len(rights['blocked']),'blocked':rights['blocked'],'deploymentAttempted':False}
 emit(result,args.report);return 0 if result['publicReleaseAllowed'] else 3
def category(repo,path):
 p=Path(path);parts=p.parts
 if parts[0]=='optimized' or parts[0]=='generated':return 'rebuildable'
 if parts[0] in ['docs','scripts','shared','schemas','config','examples','content-packages','src','prompts','templates']:return 'development'
 if p.suffix.lower() in ['.pdf','.ppt','.pptx','.doc','.docx'] or parts[0] in ['images','netter','study-images'] or repo=='disease-biology-class' and parts[0]=='assets' and p.suffix.lower() in ['.jpg','.png','.jpeg']:return 'original-medical-material'
 if parts[0] in ['icons','vendor'] or p.suffix.lower() in ['.ico','.svg','.png','.jpg','.webmanifest']:return 'runtime-assets'
 return 'source-and-content-code'
def inventory():
 rows={}
 for repo in REPOS:
  base=SITES/repo;totals={};files=[]
  for p in base.rglob('*'):
   if not p.is_file() or '.git' in p.relative_to(base).parts:continue
   rel=p.relative_to(base).as_posix();cat=category(repo,rel);size=p.stat().st_size;totals[cat]=totals.get(cat,0)+size;files.append({'path':rel,'bytes':size,'category':cat})
  git_dir=Path(subprocess.run(['git','-C',str(base),'rev-parse','--absolute-git-dir'],capture_output=True,text=True,check=True).stdout.strip())
  history=sum(p.stat().st_size for p in git_dir.rglob('*') if p.is_file())
  head=subprocess.run(['git','-C',str(base),'ls-tree','-r','-l','HEAD'],capture_output=True,text=True,check=True).stdout
  head_bytes=sum(int(line.split('\t',1)[0].split()[-1]) for line in head.splitlines() if line.split('\t',1)[0].split()[-1].isdigit())
  candidate=[f for f in files if f['category'] not in ['development','original-medical-material'] and not f['path'].endswith(('.py','.md'))]
  try:
   with urllib.request.urlopen('https://syrius-qihao.github.io/'+repo+'/',timeout=12) as r:
    remote=r.read();public={'status':r.status,'entryBytes':len(remote),'entrySha256':digest(remote),'lastModified':r.headers.get('Last-Modified'),'artifactBytes':None,'limitation':'Only public entry sampled; Pages artifact/settings unavailable'}
  except Exception as e:public={'artifactBytes':None,'error':str(e)}
  rows[repo]={'categories':totals,'workingTreeBytes':sum(totals.values()),'gitHistoryPhysicalBytes':history,'headBlobBytes':head_bytes,'candidateWithoutOriginalsBytes':sum(x['bytes'] for x in candidate),'candidateUsable':False,'candidateLimitation':'Capacity-only selection; originals are still referenced and rights are not cleared','publicObservation':public,'files':files}
 return rows
def do_inventory(args):
 data=inventory();emit({'repositories':data,'measured':True,'actualPagesArtifactAvailable':False},args.report);return 0
def do_budget(args):
 cfg=load_json(PORTAL/'config/resource-budget.json');ledger=load_json(PORTAL/'config/rights-ledger.json');rows=inventory();issues=[]
 grants={r.get('uri'):r for r in ledger.get('grants',[]) if isinstance(r,dict)}
 for repo,r in rows.items():
  limit=cfg['sites'][repo];r['budget']=limit
  if r['workingTreeBytes']>limit['hardBytes']:issues.append({'repo':repo,'code':'ROOT_TOO_LARGE','bytes':r['workingTreeBytes'],'limit':limit['hardBytes']})
  uncleared=[]
  for f in r['files']:
   if f['category']!='original-medical-material':continue
   uri='site://'+repo+'/'+f['path'];grant=grants.get(uri,{})
   proof=grant.get('status') in ['owned','approved','public-domain'] and all(isinstance(grant.get(k),str) and grant[k].strip() for k in ['evidence','license','reviewedBy'])
   if not proof or grant.get('sha256')!=digest((SITES/repo/f['path']).read_bytes()):uncleared.append(f['path'])
  r['unclearedOriginalCount']=len(uncleared)
  if uncleared:issues.append({'repo':repo,'code':'RIGHTS_NOT_CLEARED','count':len(uncleared),'action':'Public release paused; unknown medical redistribution rights'})
 result={'publishAllowed':not issues,'deploymentAttempted':False,'issues':issues,'repositories':rows,'policy':cfg}
 emit(result,args.report);return 0 if not issues else 3
def validate_registry(registry):
 if registry.get('schemaVersion')!=VERSION:raise ValueError('Unsupported registry schemaVersion')
 statuses=['planned','framework','partial','ready'];ids=set();semesters={s['id'] for s in registry['semesters']}
 for key,s in registry['sites'].items():
  if key!=s.get('id') or not ID.fullmatch(key) or s.get('status') not in statuses:raise ValueError('Invalid site '+key)
  if not valid_uri(s.get('url')) or not s['url'].startswith('https://'):raise ValueError('Site requires a valid https URL: '+key)
  safe_path(SITES,s['folder'])
 for c in registry['courses']:
  if not isinstance(c.get('id'),str) or not ID.fullmatch(c['id']) or c['id'] in ids:raise ValueError('Invalid/duplicate course ID')
  ids.add(c['id'])
  if c.get('status') not in statuses or c.get('semester') not in semesters:raise ValueError('Invalid course status/semester: '+c['id'])
  if c.get('siteId') and c['siteId'] not in registry['sites']:raise ValueError('Unknown course site: '+c['id'])
  if not isinstance(c.get('enabledFeatures'),list) or c['status']=='planned' and c['enabledFeatures']:raise ValueError('Planned courses cannot expose features')
  if c.get('chapterIndex'):
   p=asset_file(c['chapterIndex'],PORTAL,SITES)
   if not p.is_file():raise ValueError('Missing chapter index: '+str(p))
 return True

def do_extraction(args):
 doc=load_json(args.file);errors=[]
 if doc.get('schemaVersion')!=VERSION:errors.append('Unsupported extraction schemaVersion')
 if not isinstance(doc.get('sourceId'),str) or not ID.fullmatch(doc['sourceId']):errors.append('Stable sourceId required')
 raw=doc.get('rawFile',{})
 if not isinstance(raw,dict) or not re.fullmatch('[0-9a-f]{64}',str(raw.get('sha256',''))):errors.append('Raw source SHA-256 required')
 for field in ['textBlocks','images']:
  if not isinstance(doc.get(field),list):errors.append(field+' must be an array');continue
  seen=set()
  for row in doc[field]:
   if not isinstance(row,dict) or not isinstance(row.get('id'),str) or not ID.fullmatch(row['id']) or row['id'] in seen:errors.append('Invalid/duplicate '+field+' ID');continue
   seen.add(row['id'])
   if not isinstance(row.get('locator'),str) or not row['locator']:errors.append('Source locator required')
   if field=='textBlocks' and not isinstance(row.get('text'),str):errors.append('Extracted text required')
   if field=='images':
    try:
     p=safe_path(Path(args.file).parent,row.get('path'))
     if digest(p.read_bytes())!=row.get('sha256'):errors.append('Extracted image fingerprint mismatch')
    except (ValueError,OSError):errors.append('Unsafe/missing extracted image')
 if doc.get('review',{}).get('status') not in REVIEW:errors.append('Extraction review status required')
 emit({'valid':not errors,'errors':errors,'rawDocumentParsed':False,'paidApiUsed':False},args.report);return 2 if errors else 0

def registry_outputs():
 registry=load_json(PORTAL/'config/course-registry.json');validate_registry(registry);shared=PORTAL/'shared';defs={}
 for key,s in registry['sites'].items():
  defs[key]={k:v for k,v in s['legacy'].items() if k not in ['published','status']};defs[key].update(name=s['name'],url=s['url'],folder=s['folder'],published=s['status'] in ['ready','partial','framework'],local=s['legacy'].get('local',False),status=s['status'],paused=s.get('paused',False))
 courses=[]
 for c in registry['courses']:
  old=copy.deepcopy(c['legacy']);labels={x['hash']:x['label'] for x in old.get('shortcuts',[])}
  old.update(id=c['id'],siteKey=c.get('siteId') or c['id'],name=c['title'],semester=c['semester'],status=c['status'],hidden=c.get('hidden',False),shortcuts=[{'hash':f,'label':labels.get(f,f)} for f in c['enabledFeatures']]);courses.append(old)
 nav='window.STUDY_SITES='+json.dumps(defs,ensure_ascii=False,separators=(',',':'))+';\n'+(shared/'navigation.js').read_text(encoding='utf8')
 runtime=(shared/'runtime.js').read_text(encoding='utf8');media=(shared/'media.css').read_text(encoding='utf8');learning=(shared/'learning.js').read_bytes().decode('utf8')
 bodies={};styles={};htmls={};input_hash=[canonical(registry),runtime.encode(),media.encode(),learning.encode(),nav.encode()]+[(shared/name).read_bytes() for name in ['medical-library.js','medical-library.css','author-notice.js','author-notice.css']]
 marker='/* End generated performance runtime. */\n';style_marker='/* Generated media styles; source: media.css */'
 for repo in REPOS:
  source=PORTAL/'src' if repo=='course-atlas' and (PORTAL/'src').is_dir() else SITES/repo
  app=(source/'app.js').read_text(encoding='utf8');bodies[repo]=app.split(marker,1)[-1]
  styles[repo]=(source/'styles.css').read_text(encoding='utf8').split(style_marker,1)[0].rstrip()
  htmls[repo]=re.sub(r'([?&]v=)[^"\s]+',r'\1BUILD_VERSION',(source/'index.html').read_text(encoding='utf8'))
  input_hash.extend([bodies[repo].encode(),styles[repo].encode(),htmls[repo].encode()])
  # Include directly referenced local assets in build/cache invalidation. Generated
  # wrappers are covered above; hashing their versioned output would be circular.
  generated={'author-notice.js','author-notice.css','medical-library.js','medical-library.css','app.js','styles.css','runtime.js','media.css','learning.js','site-links.js','courses.js','courses.json'}
  paths=re.findall(r'(?:src|href)="(\./[^"?#]+)',htmls[repo])+registry['cacheExtra'].get(repo,[])
  for relative in sorted(set(paths)):
   if relative.removeprefix('./') in generated:continue
   p=safe_path(SITES/repo,relative)
   if not p.is_file():raise ValueError('Missing referenced build input: '+str(p))
   input_hash.append(p.read_bytes())
 for p in sorted((SITES/'regional-anatomy-class/generated/standard-v1').glob('*.js')):input_hash.append(p.read_bytes())
 version=registry['releaseVersion']+'-'+digest(b'\n'.join(input_hash))[:12];outputs={}
 for repo in REPOS:
  outputs[repo+'/site-links.js']=nav
  preamble='window.StudyBuildVersion='+json.dumps(version)+';\n'+(nav+'\n' if repo=='disease-biology-class' else '')+runtime
  outputs[repo+'/runtime.js']=runtime;outputs[repo+'/media.css']=media
  for helper in ['medical-library.js','medical-library.css','author-notice.js','author-notice.css']:outputs[repo+'/'+helper]=(shared/helper).read_text(encoding='utf8')
  outputs[repo+'/app.js']='/* Generated performance runtime; source: course-atlas/shared */\n'+preamble+'\n'+marker+bodies[repo]
  outputs[repo+'/styles.css']=styles[repo]+'\n'+style_marker+'\n'+media
  outputs[repo+'/index.html']=htmls[repo].replace('BUILD_VERSION',version)
  if repo in ['regional-anatomy-class','medical-atlas']:outputs[repo+'/learning.js']=learning
  if repo!='disease-biology-class':
   paths=['./','index.html']
   for tag in re.findall(r'<(?:script|link)\b[^>]*>',outputs[repo+'/index.html']):
    match=re.search(r'(?:src|href)="(\./[^"]+)"',tag)
    if match:paths.append(match[1])
   paths+=registry['cacheExtra'].get(repo,[]);paths=list(dict.fromkeys(paths))
   site=next(s for s in registry['sites'].values() if s['folder']==repo)
   outputs[repo+'/sw.js']=(shared/'service-worker.js').read_text(encoding='utf8').replace('__PREFIX__',json.dumps(site['cachePrefix'])).replace('__VERSION__',json.dumps(version)).replace('__FILES__',json.dumps(paths))
 outputs['course-atlas/courses.json']=json.dumps({'semesters':registry['semesters'],'courses':courses},ensure_ascii=False,indent=2)+'\n'
 outputs['course-atlas/courses.js']='window.PORTAL_SEMESTERS='+json.dumps(registry['semesters'],ensure_ascii=False,separators=(',',':'))+';\nwindow.PORTAL_COURSES='+json.dumps(courses,ensure_ascii=False,separators=(',',':'))+';\n'
 return outputs,version
def do_registry(args):
 outputs,version=registry_outputs();owners_file=PORTAL/'config/generated-owners.json';owners=load_json(owners_file) if owners_file.exists() else {};differences=[]
 for name,content in outputs.items():
  p=SITES/name;b=content.encode('utf8');current=digest(p.read_bytes()) if p.exists() else None
  if current!=digest(b):
   differences.append(name)
   if args.write:
    if current and name in owners and current!=owners[name]:raise ValueError('Generated target edited since last generation: '+name)
 if args.write:
  for name,content in outputs.items():
   p=SITES/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(content.encode('utf8'));owners[name]=digest(content.encode('utf8'))
  owners_file.write_text(json.dumps(owners,indent=2),encoding='utf8',newline='\n')
 emit({'version':version,'written':args.write,'differentFiles':differences,'matches':not differences or args.write,'outputs':list(outputs)},args.report)
 return 0 if args.write or not differences else 2
def main():
 parser=argparse.ArgumentParser(description=__doc__);sub=parser.add_subparsers(dest='command',required=True)
 for name,fn in [('validate',do_validate),('import',do_import),('compile',do_compile),('publication-check',do_publication)]:
  p=sub.add_parser(name);p.add_argument('--package',required=True);p.add_argument('--report');p.set_defaults(func=fn)
  if name in ['import','compile']:p.add_argument('--out',required=True)
  if name=='compile':p.add_argument('--public',action='store_true')
  if name=='validate':p.add_argument('--no-assets',action='store_true')
 p=sub.add_parser('export-regional');p.add_argument('--legacy',required=True);p.add_argument('--out',required=True);p.add_argument('--report');p.set_defaults(func=do_export)
 p=sub.add_parser('validate-extraction');p.add_argument('--file',required=True);p.add_argument('--report');p.set_defaults(func=do_extraction)
 for name,fn in [('inventory',do_inventory),('budget-check',do_budget),('registry-build',do_registry)]:
  p=sub.add_parser(name);p.add_argument('--report');p.set_defaults(func=fn)
  if name=='registry-build':p.add_argument('--write',action='store_true')
 from platform_pipeline import add_commands
 add_commands(sub)
 args=parser.parse_args()
 try:return args.func(args)
 except (ValueError,OSError,KeyError,TypeError) as e:print(json.dumps({'valid':False,'error':str(e)},ensure_ascii=False));return 2
if __name__=='__main__':raise SystemExit(main())

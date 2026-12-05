"""Additional workflow commands; the existing platform CLI remains authoritative."""
from pathlib import Path
from types import SimpleNamespace
import copy,json,sys
from platform_contracts import *
from platform_generic import compile_generic,compare_packages,snapshot_preview,rollback_preview
PORTAL=Path(__file__).resolve().parents[1]

def api():return sys.modules['__main__'] if hasattr(sys.modules['__main__'],'get_bundle') else _api()
def _api():
 import importlib.util
 spec=importlib.util.spec_from_file_location('platform_pipeline_api',PORTAL/'scripts/platform.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
def emit(value,args):api().emit(value,args.report)
def preview(args):
 tool=api();bundle=tool.get_bundle(args.package);r=validate(bundle,PORTAL.parent)
 if not r['valid']:emit(r,args);return 2
 if bundle.get('extensions',{}).get('adapter')!='generic-v1':raise ValueError('Preview trial is generic-v1 only; existing regional compile remains unchanged')
 out=Path(args.out);previous=None
 if (out/'.preview-state.json').exists():
  old=load_json(out/'.preview-state.json')
  if old.get('active'):previous=load_json(out/'revisions'/old['active']/'package-snapshot.json')
 elif out.exists() and any(out.iterdir()):raise ValueError('Preview target is not empty/owned; preserved')
 files=compile_generic(bundle)
 if not (out/'.preview-state.json').exists():
  out.mkdir(parents=True,exist_ok=True);(out/'.preview-state.json').write_text(json.dumps({'versions':[],'active':None,'controlHashes':{}}),encoding='utf8')
 diff=compare_packages(bundle,previous);fingerprint=digest(canonical({'records':bundle['records'],'extensions':bundle['extensions'],'inputs':bundle['inputs']}))
 code=tool.do_import(SimpleNamespace(package=args.package,out=str(out/'imports'/fingerprint),report=None))
 if code:return code
 state,result=snapshot_preview(bundle,out,files);result['diff']=diff;result['active']=state['active'];emit(result,args);return 0
def diff(args):
 tool=api();b=tool.get_bundle(args.package);r=validate(b,PORTAL.parent)
 if not r['valid']:emit(r,args);return 2
 other=tool.get_bundle(args.against) if args.against else None;emit(compare_packages(b,other),args);return 0
def rollback(args):emit(rollback_preview(args.out,args.revision),args);return 0
def release(args):
 from platform_release import atlas_bundle,permitted_bundle,build_release
 ledger=load_json(args.ledger or PORTAL/'config/rights-ledger.json')
 if args.package:
  b=api().get_bundle(args.package);r=validate(b,PORTAL.parent)
  if not r['valid']:emit(r,args);return 2
  b,excluded=permitted_bundle(b,ledger)
 elif args.site=='medical-atlas':b,excluded=atlas_bundle(ledger)
 else:raise ValueError('A standard package is required for this site')
 if args.command=='release-plan':emit({'includedAssets':len(b['records']['Asset']),'withheld':excluded,'publishAllowed':not excluded,'deploymentPerformed':False},args);return 3 if excluded else 0
 result,code=build_release(b,excluded,args.out,args.site);emit(result,args);return code
def register(args):
 ledger=Path(args.ledger);data=load_json(ledger) if ledger.exists() else {'schemaVersion':VERSION,'default':'unknown','grants':[]}
 if not re.fullmatch('[0-9a-f]{64}',args.sha256):raise ValueError('Exact SHA-256 required')
 if args.scope=='asset' and (not args.uri or not valid_uri(args.uri)):raise ValueError('Safe exact asset URI required')
 if args.scope=='source' and not args.source_id:raise ValueError('Stable source ID required')
 if not all(x.strip() for x in [args.license,args.evidence,args.reviewer]):raise ValueError('License, evidence and reviewer required')
 row={'scope':args.scope,'uri':args.uri,'sourceId':args.source_id,'sha256':args.sha256,'status':args.status,'license':args.license,'evidence':args.evidence,'reviewedBy':args.reviewer,'allowDerivatives':args.allow_derivatives}
 if row in data['grants']:emit({'added':False,'duplicate':True},args);return 0
 if ledger.exists():
  backup=ledger.parent/'rights-history'/(ledger.stem+'-'+digest(ledger.read_bytes())+'.json');backup.parent.mkdir(parents=True,exist_ok=True)
  if not backup.exists():backup.write_bytes(ledger.read_bytes())
 data['grants'].append(row);ledger.parent.mkdir(parents=True,exist_ok=True);temp=ledger.with_suffix(ledger.suffix+'.tmp');temp.write_bytes((json.dumps(data,ensure_ascii=False,indent=2)+'\n').encode('utf8'));temp.replace(ledger);emit({'added':True,'ledger':str(ledger.resolve()),'medicalReviewChanged':False},args);return 0
def add_commands(sub):
 for name,fn in [('course-preview',preview),('course-diff',diff)]:
  p=sub.add_parser(name);p.add_argument('--package',required=True);p.add_argument('--report');p.set_defaults(func=fn)
  if name=='course-preview':p.add_argument('--out',required=True)
  else:p.add_argument('--against')
 p=sub.add_parser('course-rollback');p.add_argument('--out',required=True);p.add_argument('--revision');p.add_argument('--report');p.set_defaults(func=rollback)
 for name in ['release-plan','release-build']:
  p=sub.add_parser(name);p.add_argument('--site',choices=REPOS,required=True);p.add_argument('--package');p.add_argument('--ledger');p.add_argument('--report');p.set_defaults(func=release)
  if name=='release-build':p.add_argument('--out',required=True)
 p=sub.add_parser('rights-register');p.add_argument('--ledger',required=True);p.add_argument('--scope',choices=['source','asset'],required=True);p.add_argument('--uri');p.add_argument('--source-id');p.add_argument('--sha256',required=True);p.add_argument('--status',choices=['owned','approved','public-domain'],required=True);p.add_argument('--license',required=True);p.add_argument('--evidence',required=True);p.add_argument('--reviewer',required=True);p.add_argument('--allow-derivatives',action='store_true');p.add_argument('--report');p.set_defaults(func=register)

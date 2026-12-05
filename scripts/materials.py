"""Local, resumable document pipeline using the existing platform v1 contracts."""
from pathlib import Path
import argparse,copy,hashlib,io,json,os,posixpath,re,shutil,subprocess,sys,zipfile
from xml.etree import ElementTree as ET
from platform_contracts import VERSION,MODELS,ID,REVIEW,digest,canonical,load_json,safe_path,write_owned
ENGINE='materials-1.0.0'
ROOT=Path(__file__).resolve().parents[1]
# platform.py is the pre-existing CLI, not the Python standard-library module.
# Document libraries may import stdlib platform, so keep that name unambiguous.
_paths=sys.path[:];sys.path=[p for p in sys.path if Path(p or '.').resolve()!=Path(__file__).resolve().parent]
import platform as _stdlib_platform
sys.path[:]=_paths
NS={'w':'http://schemas.openxmlformats.org/wordprocessingml/2006/main','a':'http://schemas.openxmlformats.org/drawingml/2006/main','p':'http://schemas.openxmlformats.org/presentationml/2006/main','r':'http://schemas.openxmlformats.org/officeDocument/2006/relationships'}

def dump(value):return json.dumps(value,ensure_ascii=False,indent=2)+'\n'
def atomic(path,value):
 path=Path(path);path.parent.mkdir(parents=True,exist_ok=True);temp=path.with_suffix(path.suffix+'.tmp');temp.write_text(dump(value),encoding='utf8',newline='\n');temp.replace(path)
def sid(value):
 if not isinstance(value,str) or not ID.fullmatch(value) or value in ['constructor','prototype','__proto__']:raise ValueError('Invalid stable source ID')
 return value
def base(id,source,status='draft'):return {'id':id,'schemaVersion':VERSION,'sourceRecords':[{'sourceId':source,'role':'original'}],'review':{'status':status,'issues':[]}}
def init(folder):
 folder=Path(folder).resolve()
 for name in ['course-atlas','medical-atlas','regional-anatomy-class','disease-biology-class']:
  repo=ROOT.parent/name
  if repo.exists() and folder.is_relative_to(repo.resolve()):raise ValueError('Private source library must stay outside website repositories')
 folder.mkdir(parents=True,exist_ok=True)
 for name in ['originals','extracted/images','curated','ai-batches','.pipeline/checkpoints']:(folder/name).mkdir(parents=True,exist_ok=True)
 if not (folder/'sources.json').exists():atomic(folder/'sources.json',[])
 if not (folder/'.pipeline/state.json').exists():atomic(folder/'.pipeline/state.json',{'engine':ENGINE,'jobs':{}})
 return folder
def add(folder,file,source_id,pages=None,ocr='off',language='chi_sim+eng'):
 folder=init(folder);source_id=sid(source_id);path=Path(file).resolve()
 if path.suffix.lower() not in ['.pdf','.pptx','.docx'] or not path.is_file():raise ValueError('Use an existing PDF/PPTX/DOCX file; legacy .ppt/.doc requires local conversion')
 sha=digest(path.read_bytes());rows=load_json(folder/'sources.json')
 for row in rows:
  if row['id']==source_id:
   if row.get('localFile')!=str(path):raise ValueError('Stable source ID already points to another file; preserved')
   if row.get('selection')!={'pages':pages,'ocr':ocr,'language':language}:raise ValueError('Selection already registered; edit sources.json explicitly after backup')
   return {'added':False,'sourceId':source_id,'sha256':sha}
  if row.get('contentSha256')==sha:return {'added':False,'duplicateOf':row['id'],'sourceId':row['id'],'sha256':sha}
 rows.append({**base(source_id,source_id),'title':path.name,'uri':'','contentSha256':sha,'localFile':str(path),'selection':{'pages':pages,'ocr':ocr,'language':language},'rights':{'status':'unknown','license':None,'evidence':None,'reviewedBy':None}})
 atomic(folder/'sources.json',rows);return {'added':True,'sourceId':source_id,'sha256':sha}
def add_link(folder,source_id,url,title,evidence,reviewer):
 from platform_contracts import valid_uri
 if not valid_uri(url) or not url.startswith('https://'):raise ValueError('External source link must be HTTPS without credentials')
 folder=init(folder);rows=load_json(folder/'sources.json');sid(source_id)
 if any(r['id']==source_id for r in rows):raise ValueError('Source ID already exists; no overwrite')
 rows.append({**base(source_id,source_id),'title':title,'uri':url,'rights':{'status':'link-only','license':'external-link-only','evidence':evidence,'reviewedBy':reviewer}})
 atomic(folder/'sources.json',rows);return {'registered':True,'downloaded':False,'sourceId':source_id}
def revise(folder,source_id,file):
 folder=Path(folder);rows=load_json(folder/'sources.json');old=next((s for s in rows if s['id']==source_id),None);path=Path(file).resolve()
 if not old or not old.get('localFile'):raise ValueError('Unknown local source ID')
 if path.suffix.lower() not in ['.pdf','.pptx','.docx'] or not path.is_file():raise ValueError('New raw version must be PDF/PPTX/DOCX')
 if digest(Path(old['localFile']).read_bytes())!=old['contentSha256']:raise ValueError('Previous raw file has changed; preserve and review it before revision')
 history=folder/'.pipeline/source-history'/(digest(source_id.encode())[:20]+'-'+old['contentSha256']+'.json')
 if not history.exists():atomic(history,old)
 old.update(localFile=str(path),contentSha256=digest(path.read_bytes()),rights={'status':'unknown','license':None,'evidence':None,'reviewedBy':None},review={'status':'needs-review','issues':['New source version: permission and content require review']});atomic(folder/'sources.json',rows)
 return {'sourceId':source_id,'newSha256':old['contentSha256'],'previousRawPreserved':True}

_variant_cache=None
def reusable_variants(folder):
 global _variant_cache
 if _variant_cache is not None:return _variant_cache
 _variant_cache={};custom=Path(folder)/'.pipeline/reuse-manifests.json'
 manifests=load_json(custom) if custom.exists() else [str(p) for p in ROOT.parent.glob('*/optimized/manifest.json')]
 for name in manifests:
  p=Path(name)
  if not p.is_file():continue
  for r in load_json(p).get('images',[]):
   if r.get('sha256'):_variant_cache[r['sha256']]=(p.parent.parent,r['variants'])
 return _variant_cache
def choose(spec,count):
 if not spec:return list(range(1,count+1))
 values=set()
 for part in spec.split(','):
  if not re.fullmatch(r'\d+(?:-\d+)?',part):raise ValueError('Pages/slide selection must look like 1-3,5')
  a,_,b=part.partition('-');a=int(a);b=int(b or a)
  if a<1 or b<a or b>count:raise ValueError('Selection outside 1..'+str(count))
  values.update(range(a,b+1))
 return sorted(values)
def zip_read(path):
 z=zipfile.ZipFile(path)
 if sum(i.file_size for i in z.infolist())>512*1024*1024:z.close();raise ValueError('Office uncompressed data exceeds 512MiB limit')
 if any(i.flag_bits&1 for i in z.infolist()):z.close();raise ValueError('Encrypted Office input unsupported')
 return z
def rels(z,part):
 rel=posixpath.join(posixpath.dirname(part),'_rels',posixpath.basename(part)+'.rels')
 if rel not in z.namelist():return {}
 result={}
 for r in ET.fromstring(z.read(rel)):
  if r.get('TargetMode')=='External':continue
  target=posixpath.normpath(posixpath.join(posixpath.dirname(part),r.get('Target','')))
  if target.startswith('../') or target.startswith('/'):continue
  result[r.get('Id')]=target
 return result
def xml_text(node,tag):return ''.join(t.text or '' for t in node.findall('.//'+tag,NS))

class Extractor:
 def __init__(self,folder,source,sha):self.folder=Path(folder);self.source=source;self.sha=sha;self.image_created=0;self.variants_created=0;self.variants_reused=0;self.ocr_calls=0;self.issues=[]
 def block(self,text,locator,method='native',table=None):
  row={'id':'block:'+digest((self.source['id']+'|'+locator).encode())[:24],'locator':locator,'text':text,'method':method,'sourceId':self.source['id']}
  if table is not None:row['table']=table
  return row
 def image(self,data,extension,locator):
  if len(data)>100*1024*1024:raise ValueError('Embedded image exceeds100MiB; requires separate large-image workflow')
  from PIL import Image,ImageOps
  sha=digest(data);extension=extension.lower().lstrip('.')
  if extension not in ['jpg','jpeg','png','webp','tif','tiff','bmp','gif']:extension='bin'
  relative='images/'+sha+'.'+extension;p=self.folder/'extracted'/relative
  if p.exists() and digest(p.read_bytes())!=sha:raise ValueError('Existing extracted image was edited; preserved')
  if not p.exists():p.write_bytes(data);self.image_created+=1
  row={'id':'image:'+digest((self.source['id']+'|'+locator+'|'+sha).encode())[:24],'sourceId':self.source['id'],'locator':locator,'path':relative,'sha256':sha,'bytes':len(data),'renditions':[]}
  try:
   with Image.open(io.BytesIO(data)) as im:
    row.update(width=im.width,height=im.height)
    if im.width*im.height>40_000_000 or im.width>20000 or im.height>20000:
     self.issues.append({'locator':locator,'code':'LARGE_IMAGE_NO_RESIZE','message':'Preserved original; no ordinary image compression'});return row
    im=ImageOps.exif_transpose(im);im=im.convert('RGBA' if 'A' in im.getbands() else 'RGB')
    for role,width,quality in [('thumbnail',480,88),('preview',1400,90)]:
     variant=relative+'.'+role+'.webp';v=self.folder/'extracted'/variant
     reuse=reusable_variants(self.folder).get(sha)
     if not v.exists() and reuse:
      existing=reuse[1].get('thumb' if role=='thumbnail' else 'preview')
      if existing:
       original=safe_path(reuse[0],existing['path'])
       if original.is_file():
        with Image.open(original) as check:
         check.verify()
         if check.size!=(existing['width'],existing['height']):raise ValueError('Existing derivative dimensions mismatch')
        if existing.get('sha256') and digest(original.read_bytes())!=existing['sha256']:raise ValueError('Existing derivative hash mismatch')
        shutil.copyfile(original,v);self.variants_reused+=1
     if not v.exists():
      image=im.copy();image.thumbnail((width,width));image.save(v,'WEBP',quality=quality,method=6);self.variants_created+=1
     with Image.open(v) as thumb:w,h=thumb.size
     row['renditions'].append({'role':role,'path':variant,'sha256':digest(v.read_bytes()),'bytes':v.stat().st_size,'width':w,'height':h})
  except (Image.UnidentifiedImageError,OSError,ValueError,Image.DecompressionBombError) as e:self.issues.append({'locator':locator,'code':'IMAGE_PRESERVED_NO_PREVIEW','message':str(e)[:180]})
  return row
 def ocr(self,image,locator):
  executable=shutil.which('tesseract') or os.environ.get('TESSERACT_EXE')
  if not executable:self.issues.append({'locator':locator,'code':'OCR_UNAVAILABLE','message':'No Tesseract installed; text remains empty and needs review'});return ''
  self.ocr_calls+=1
  command=[executable,str(image),'stdout','-l',self.source['selection']['language'],'--psm','3']
  result=subprocess.run(command,capture_output=True,timeout=120)
  if result.returncode:self.issues.append({'locator':locator,'code':'OCR_FAILED','message':result.stderr.decode('utf8','replace')[:300]});return ''
  return result.stdout.decode('utf8','replace')
 def pdf_unit(self,reader,number,path):
  page=reader.pages[number-1];locator='pdf:page:'+str(number);images=[]
  try:text=page.extract_text() or ''
  except Exception as e:text='';self.issues.append({'locator':locator,'code':'NATIVE_TEXT_FAILED','message':str(e)[:200]})
  try:
   for n,img in enumerate(page.images):images.append(self.image(img.data,Path(img.name).suffix,locator+':image:'+str(n+1)))
  except Exception as e:self.issues.append({'locator':locator,'code':'IMAGE_EXTRACTION_REVIEW','message':str(e)[:200]})
  method='native'
  if not text.strip():
   self.issues.append({'locator':locator,'code':'LOW_TEXT','message':'Scanned/blank/diagram page; do not infer missing text'})
   if self.source['selection']['ocr']=='auto':
    renderer=shutil.which('pdftoppm') or os.environ.get('PDFTOPPM_EXE')
    if renderer:
     prefix=self.folder/'.pipeline'/('ocr-'+digest((self.sha+locator).encode())[:16]);result=subprocess.run([renderer,'-f',str(number),'-l',str(number),'-singlefile','-scale-to','2400','-png',str(path),str(prefix)],capture_output=True,timeout=120)
     if result.returncode==0 and prefix.with_suffix('.png').exists():text=self.ocr(prefix.with_suffix('.png'),locator);method='ocr' if text else 'unresolved'
     else:self.issues.append({'locator':locator,'code':'RENDER_FAILED'})
    else:self.issues.append({'locator':locator,'code':'PDF_RENDER_UNAVAILABLE'})
  return {'unit':number,'textBlocks':[self.block(text,locator,method)] if text.strip() else [],'images':images}
 def office_units(self,path):
  z=zip_read(path)
  if path.suffix.lower()=='.pptx':
   presentation=ET.fromstring(z.read('ppt/presentation.xml'));links=rels(z,'ppt/presentation.xml');parts=[links[n.get('{'+NS['r']+'}id')] for n in presentation.findall('.//p:sldId',NS)]
  else:parts=['word/document.xml']
  return z,parts
 def slide_unit(self,z,part,number):
  node=ET.fromstring(z.read(part));links=rels(z,part);blocks=[];images=[];counter=0;prefix='pptx:slide:'+str(number)
  tree=node.find('p:cSld/p:spTree',NS)
  if tree is not None:
   for shape in tree:
    # Tables remain cell arrays as well as readable text; grouped shapes are searched.
    tables=shape.findall('.//a:tbl',NS)
    for table in tables:
     rows=[[xml_text(cell,'a:t') for cell in row.findall('a:tc',NS)] for row in table.findall('a:tr',NS)];counter+=1
     blocks.append(self.block('\n'.join('\t'.join(r) for r in rows),prefix+':table:'+str(counter),table=rows))
    if not tables:
     paragraphs=[xml_text(p,'a:t') for p in shape.findall('.//a:p',NS)];text='\n'.join(paragraphs)
     if text.strip():counter+=1;blocks.append(self.block(text,prefix+':shape:'+str(counter)))
    for blip in shape.findall('.//a:blip',NS):
     target=links.get(blip.get('{'+NS['r']+'}embed'))
     if target and target in z.namelist():images.append(self.image(z.read(target),Path(target).suffix,prefix+':image:'+str(len(images)+1)))
  if not blocks and self.source['selection']['ocr']=='auto':
   for image in images:
    text=self.ocr(self.folder/'extracted'/image['path'],image['locator'])
    if text.strip():blocks.append(self.block(text,image['locator']+':ocr','ocr'))
  return {'unit':number,'textBlocks':blocks,'images':images}
 def docx_unit(self,z,node,links,number):
  locator='docx:body:'+str(number);blocks=[];images=[]
  if node.tag=='{'+NS['w']+'}tbl':
   rows=[[xml_text(cell,'w:t') for cell in row.findall('w:tc',NS)] for row in node.findall('w:tr',NS)];text='\n'.join('\t'.join(r) for r in rows)
   if text.strip():blocks.append(self.block(text,locator+':table',table=rows))
  else:
   text=xml_text(node,'w:t')
   if text.strip():blocks.append(self.block(text,locator+':paragraph'))
  for blip in node.findall('.//a:blip',NS):
   target=links.get(blip.get('{'+NS['r']+'}embed'))
   if target and target in z.namelist():images.append(self.image(z.read(target),Path(target).suffix,locator+':image:'+str(len(images)+1)))
  # DOCX has no reliable physical page numbers; body order is the stable locator.
  if not blocks and self.source['selection']['ocr']=='auto':
   for image in images:
    text=self.ocr(self.folder/'extracted'/image['path'],image['locator'])
    if text.strip():blocks.append(self.block(text,image['locator']+':ocr','ocr'))
  return {'unit':number,'textBlocks':blocks,'images':images}

def verify_cached(folder,doc):
 for image in doc['images']:
  for item in [image]+image.get('renditions',[]):
   p=safe_path(Path(folder)/'extracted',item['path'])
   if not p.is_file() or digest(p.read_bytes())!=item['sha256']:raise ValueError('Extracted resource changed/missing; preserved, choose a new library for recovery')

def run(folder,stop_after=None):
 folder=init(folder);sources=load_json(folder/'sources.json');state=load_json(folder/'.pipeline/state.json');results=[];processed=0
 for source in sources:
  if not source.get('localFile'):results.append({'sourceId':source['id'],'status':'external-link','downloaded':False});continue
  path=Path(source['localFile']);sha=digest(path.read_bytes())
  if source.get('contentSha256')!=sha:
   history=folder/'.pipeline/source-history'/(digest(source['id'].encode())[:20]+'-'+source.get('contentSha256','unknown')+'.json')
   if not history.exists():atomic(history,source)
   source['contentSha256']=sha;source['rights']={'status':'unknown','license':None,'evidence':None,'reviewedBy':None};source['review']={'status':'needs-review','issues':['Raw source changed; previous permissions/review do not automatically cover new bytes']};atomic(folder/'sources.json',sources)
  options={**source.get('selection',{}),'engine':ENGINE};job=digest(canonical({'sourceId':source['id'],'sha256':sha,'options':options}));output=folder/'extracted'/(job+'.json');old=state['jobs'].get(source['id'],{})
  if old.get('job')==job and old.get('status')=='complete' and output.is_file():
   if digest(output.read_bytes())!=old['outputSha256']:raise ValueError('Extraction JSON manually edited; preserved')
   verify_cached(folder,load_json(output));results.append({'sourceId':source['id'],'status':'cached','job':job,'extracted':False,'imagesCreated':0,'variantsCreated':0,'ocrCalls':0});continue
  extractor=Extractor(folder,source,sha);checkpoint=folder/'.pipeline/checkpoints'/(job+'.json');saved=load_json(checkpoint) if checkpoint.exists() else {'units':[],'issues':[]};done={u['unit']:u for u in saved['units']};extractor.issues=list(saved['issues']);reader=z=None
  try:
   if path.suffix.lower()=='.pdf':
    from pypdf import PdfReader
    reader=PdfReader(path)
    if reader.is_encrypted:raise ValueError('Encrypted PDF: explicit local decryption required')
    count=len(reader.pages);handler=lambda n:extractor.pdf_unit(reader,n,path)
   else:
    z,parts=extractor.office_units(path)
    if path.suffix.lower()=='.pptx':count=len(parts);handler=lambda n:extractor.slide_unit(z,parts[n-1],n)
    else:
     nodes=list(ET.fromstring(z.read('word/document.xml')).find('w:body',NS));nodes=[n for n in nodes if n.tag in ['{'+NS['w']+'}p','{'+NS['w']+'}tbl']];count=len(nodes);links=rels(z,'word/document.xml');handler=lambda n:extractor.docx_unit(z,nodes[n-1],links,n)
   selected=choose(options.get('pages'),count)
   for number in selected:
    if number in done:continue
    done[number]=handler(number);processed+=1;atomic(checkpoint,{'units':[done[n] for n in sorted(done)],'issues':extractor.issues})
    if stop_after and processed>=stop_after:
     state['jobs'][source['id']]={'job':job,'status':'interrupted','path':output.relative_to(folder).as_posix()};atomic(folder/'.pipeline/state.json',state);return {'interrupted':True,'completedUnits':len(done),'results':results,'paidApiCalls':0}
   units=[done[n] for n in selected];doc={'schemaVersion':VERSION,'sourceId':source['id'],'rawFile':{'name':path.name,'sha256':sha,'bytes':path.stat().st_size},'extractor':{'name':'materials','version':ENGINE},'selection':options,'units':selected,'textBlocks':[b for u in units for b in u['textBlocks']],'images':[i for u in units for i in u['images']],'review':{'status':'needs-review' if extractor.issues else 'draft','issues':extractor.issues}}
   # Reuse the existing extraction validator before committing the job as complete.
   temp=output.with_suffix('.candidate.json');atomic(temp,doc)
   import importlib.util
   spec=importlib.util.spec_from_file_location('platform_materials_api',ROOT/'scripts/platform.py');api=importlib.util.module_from_spec(spec);spec.loader.exec_module(api)
   from types import SimpleNamespace
   if api.do_extraction(SimpleNamespace(file=str(temp),report=None))!=0:raise ValueError('Existing validate-extraction rejected output')
   temp.replace(output);state['jobs'][source['id']]={'job':job,'status':'complete','path':output.relative_to(folder).as_posix(),'outputSha256':digest(output.read_bytes()),'sourceSha256':sha}
   results.append({'sourceId':source['id'],'status':'extracted','job':job,'selectedUnits':len(selected),'resumedUnits':len(saved['units']),'textBlocks':len(doc['textBlocks']),'images':len(doc['images']),'imagesCreated':extractor.image_created,'variantsCreated':extractor.variants_created,'variantsReused':extractor.variants_reused,'ocrCalls':extractor.ocr_calls,'issues':extractor.issues})
  except Exception as e:
   state['jobs'][source['id']]={'job':job,'status':'error','message':str(e)};results.append({'sourceId':source['id'],'status':'error','error':str(e)})
  finally:
   if z:z.close()
   atomic(folder/'.pipeline/state.json',state)
 index={'schemaVersion':VERSION,'sources':[{'sourceId':s['id'],'title':s['title'],'rightsStatus':s['rights']['status'],**state['jobs'].get(s['id'],{'status':'external-link'})} for s in sources]}
 atomic(folder/'index.json',index);return {'results':results,'paidApiCalls':0,'ok':not any(r['status']=='error' for r in results)}

def active_docs(folder):
 folder=Path(folder);state=load_json(folder/'.pipeline/state.json');rows=load_json(folder/'sources.json');result=[]
 for source in rows:
  if not source.get('localFile'):continue
  job=state['jobs'].get(source['id'],{})
  if job.get('status')!='complete':raise ValueError('Source has no complete extraction: '+source['id'])
  if digest(Path(source['localFile']).read_bytes())!=job['sourceSha256']:raise ValueError('Source changed; run processing first: '+source['id'])
  p=safe_path(folder,job['path'].replace('\\','/'))
  if digest(p.read_bytes())!=job['outputSha256']:raise ValueError('Extraction edited since completion')
  doc=load_json(p);verify_cached(folder,doc);result.append((source,doc))
 return result
def pack_ai(folder,out,max_chars=8000):
 folder=Path(folder);out=Path(out);files={};batches=[]
 if max_chars<100:raise ValueError('max-chars must be >=100')
 for source,doc in active_docs(folder):
  chunks=[];current=[];length=0
  for block in doc['textBlocks']:
   for pos in range(0,len(block['text']),max_chars):
    segment={**block,'text':block['text'][pos:pos+max_chars],'segment':{'offset':pos,'length':min(max_chars,len(block['text'])-pos)}}
    if current and length+len(segment['text'])>max_chars:chunks.append(current);current=[];length=0
    current.append(segment);length+=len(segment['text'])
  if current:chunks.append(current)
  plans=[];covered=set()
  for blocks in chunks:
   candidates=[i for i in doc['images'] if any(i['locator'].split(':image:')[0] in b['locator'] for b in blocks)]
   covered.update(i['id'] for i in candidates)
   if not candidates:plans.append((blocks,[]))
   for pos in range(0,len(candidates),8):plans.append((blocks,candidates[pos:pos+8]))
  remaining=[i for i in doc['images'] if i['id'] not in covered]
  for pos in range(0,len(remaining),8):plans.append(([],remaining[pos:pos+8]))
  for n,(blocks,selected_images) in enumerate(plans):
   image_index=[]
   for image in selected_images:
    entry={k:copy.deepcopy(image[k]) for k in ['id','locator','sha256','path']};entry['originalSha256']=image['sha256'];entry['originalLibraryPath']='extracted/'+image['path'];has_thumb=False
    for v in image.get('renditions',[]):
     if v['role']=='thumbnail':
      name='images/'+Path(v['path']).name;files[name]=(folder/'extracted'/v['path']).read_bytes();entry.update(path=name,sha256=v['sha256'],role='thumbnail');has_thumb=True
    if has_thumb:image_index.append(entry)
   chapter_id='chapter:'+digest(source['id'].encode())[:20];skeleton={m:[] for m in MODELS};skeleton['Source']=[{k:copy.deepcopy(v) for k,v in source.items() if k not in ['localFile','selection']}];skeleton['Course']=[{**base('course-draft',source['id']),'title':'资料整理草稿','status':'partial','chapterIds':[chapter_id],'enabledFeatures':['knowledge']}];skeleton['Chapter']=[{**base(chapter_id,source['id']),'courseId':'course-draft','title':source['title'],'knowledgeIds':[]}]
   data={'schemaVersion':VERSION,'sourceId':source['id'],'rawFile':doc['rawFile'],'textBlocks':blocks,'images':image_index,'imageReferences':[{'id':i['id'],'locator':i['locator'],'sha256':i['sha256'],'originalLibraryPath':'extracted/'+i['path']} for i in selected_images],'review':doc['review'],'sourceRecords':[{'sourceId':source['id'],'role':'extraction'}],'outputContract':'schemas/platform.schema.json; existing eight models only','outputSkeleton':{'manifest':{'schemaVersion':VERSION,'courseId':'course-draft'},'records':skeleton,'extensions':{'adapter':'generic-v1','inputBatchIds':[]}},'instructions':'prompts/AI_CURATE_ZH.md; no invented medical content or answers'}
   batch_id=digest(canonical(data));data['batchId']=batch_id;data['outputSkeleton']['extensions']['inputBatchIds']=[batch_id];name=source['id'].replace(':','_')+'-'+batch_id[:16]+'.json';files[name]=dump(data);batches.append({'id':batch_id,'sourceId':source['id'],'file':name,'part':n+1,'blockIds':[b['id'] for b in blocks]})
 completed=load_json(folder/'.pipeline/ai-completions.json') if (folder/'.pipeline/ai-completions.json').exists() else {}
 for batch in batches:batch['status']='completed' if batch['id'] in completed else 'pending'
 files['index.json']=dump({'schemaVersion':VERSION,'batches':batches,'paidApiCalls':0,'aiInvocationAutomatic':False});status=write_owned(out,files,'materials-ai-batches-v1')
 return {'batchCount':len(batches),'pendingBatchCount':sum(b['status']=='pending' for b in batches),'changedFileCount':len(status['changedFiles']),'newOrChangedBatchFiles':[f for f in status['changedFiles'] if f!='index.json' and not f.startswith('images/')],'paidApiCalls':0,'output':str(out.resolve())}

def literal_package(folder,out,course_id,title):
 """Verbatim draft export, not AI inference or a clinical summarizer."""
 folder=Path(folder);records={m:[] for m in MODELS};files={};chapter_ids=[];assets={}
 for source,doc in active_docs(folder):
  public_source={k:copy.deepcopy(v) for k,v in source.items() if k not in ['localFile','selection']};public_source['contentSha256']=doc['rawFile']['sha256'];records['Source'].append(public_source)
  chapter_id='chapter:'+digest(source['id'].encode())[:20];chapter_ids.append(chapter_id);knowledge_ids=[];chapter_assets=[]
  for block in doc['textBlocks']:
   kid='knowledge:'+digest((source['id']+'|'+block['locator']).encode())[:24];knowledge_ids.append(kid)
   record={**base(kid,source['id'],'needs-review'),'courseId':course_id,'chapterId':chapter_id,'title':block['text'].splitlines()[0][:100] or '原文摘录','body':{'format':'plain','text':block['text']},'entityIds':[]};record['sourceRecords'][0]['locator']=block['locator'];records['Knowledge'].append(record)
  for image in doc['images']:
   aid='sha256:'+image['sha256'];chapter_assets.append(aid)
   if aid in assets:
    ref={'sourceId':source['id'],'role':'original','locator':image['locator']}
    if ref not in assets[aid]['sourceRecords']:assets[aid]['sourceRecords'].append(ref)
    continue
   original={k:image[k] for k in ['sha256','bytes']};name='assets/'+Path(image['path']).name;files[name]=(folder/'extracted'/image['path']).read_bytes();original['uri']=name
   for key in ['width','height']:
    if key in image:original[key]=image[key]
   variants=[]
   for v in image.get('renditions',[]):
    name='assets/'+Path(v['path']).name;files[name]=(folder/'extracted'/v['path']).read_bytes();variants.append({**{k:v[k] for k in v if k!='path'},'uri':name})
   asset={**base(aid,source['id'],'needs-review'),'kind':'raster' if 'width' in original and Path(image['path']).suffix.lower()!='.bin' else 'opaque','original':original,'renditions':variants,'rights':copy.deepcopy(source['rights'])};asset['sourceRecords'][0]['locator']=image['locator'];assets[aid]=asset
  records['Chapter'].append({**base(chapter_id,source['id'],'needs-review'),'courseId':course_id,'title':source['title'],'knowledgeIds':knowledge_ids,'assetIds':list(dict.fromkeys(chapter_assets))})
 for source in load_json(folder/'sources.json'):
  if not source.get('localFile'):records['Source'].append(copy.deepcopy(source))
 if not records['Source']:raise ValueError('Register a source first')
 records['Asset']=list(assets.values());origin=records['Source'][0]['id'];records['Course']=[{**base(course_id,origin,'needs-review'),'title':title,'status':'partial','chapterIds':chapter_ids,'enabledFeatures':['knowledge','photos'],'contentMode':'verbatim-extraction'}]
 return write_package(records,files,out,'materials-literal-package-v1')

def write_package(records,files,out,owner):
 names={m:m.lower()+'.json' for m in MODELS};course=records['Course'][0]
 manifest={'schemaVersion':VERSION,'packageId':course['id']+'-v1','courseId':course['id'],'publicationMode':'local-only','collections':names,'markdown':[],'extensions':'extensions.json'}
 files={**files,'manifest.json':dump(manifest),'extensions.json':dump({'adapter':'generic-v1'})};files.update({names[m]:dump(records[m]) for m in MODELS})
 status=write_owned(out,files,owner);return {'courseId':course['id'],'counts':{m:len(records[m]) for m in MODELS},'changedFileCount':len(status['changedFiles']),'medicalInference':False,'output':str(Path(out).resolve())}

def accept_ai(folder,response,out):
 """Input is the existing normalized records object, never a parallel AI schema."""
 from platform_contracts import validate
 folder=Path(folder);payload=load_json(response);records=copy.deepcopy(payload['records']);docs=active_docs(folder);source_rows={s['id']:s for s in load_json(folder/'sources.json')};locators={s['id']:{b['locator']:b['text'] for b in d['textBlocks']} for s,d in docs};images={i['sha256']:(s,i) for s,d in docs for i in d['images']};files={}
 if set(records)!=set(MODELS):raise ValueError('AI output must contain exactly the existing eight record collections')
 batch_ids=payload.get('extensions',{}).get('inputBatchIds',[]);batch_index=load_json(folder/'ai-batches/index.json');known={b['id'] for b in batch_index['batches']}
 if not batch_ids or any(b not in known for b in batch_ids):raise ValueError('AI response must name current inputBatchIds from ai-batches/index.json')
 for s in records['Source']:
  original=source_rows.get(s['id'])
  if not original:raise ValueError('AI cannot invent source IDs or license approvals')
  if original.get('contentSha256') and s.get('contentSha256')!=original['contentSha256']:raise ValueError('AI output refers to stale/missing raw SHA-256')
  s.clear();s.update({k:copy.deepcopy(v) for k,v in original.items() if k not in ['localFile','selection']})
 for model in ['Knowledge','Question','Entity']:
  for record in records[model]:
   if record.get('review',{}).get('status') not in ['draft','needs-review']:raise ValueError('AI output cannot claim human-approved/legacy medical review')
   for ref in record['sourceRecords']:
    if ref.get('role') in ['external','link']:continue
    if ref.get('locator') not in locators.get(ref.get('sourceId'),{}):raise ValueError('AI citation has no corresponding extracted text locator')
   if model=='Question' and (record.get('answer',{}).get('text') or record.get('answer',{}).get('optionIds')):
    quote=record['answer'].get('evidenceQuote','');answer_refs=[c for c in record['sourceRecords'] if c.get('role')=='answer']
    if not quote or not any(quote in locators.get(c['sourceId'],{}).get(c.get('locator'),'') for c in answer_refs):raise ValueError('Nonempty AI answer requires a literal source quote and answer locator; absent answers must stay empty/needs-review')
 for a in records['Asset']:
  sha=a.get('original',{}).get('sha256')
  if sha not in images:raise ValueError('AI cannot invent/external-fetch images')
  source,image=images[sha];name='assets/'+Path(image['path']).name;files[name]=(folder/'extracted'/image['path']).read_bytes();a['original']={k:v for k,v in image.items() if k in ['sha256','bytes','width','height']};a['original']['uri']=name;a['rights']=copy.deepcopy(source['rights']);a['renditions']=[]
  for v in image.get('renditions',[]):
   name='assets/'+Path(v['path']).name;files[name]=(folder/'extracted'/v['path']).read_bytes();a['renditions'].append({**{k:v[k] for k in v if k!='path'},'uri':name})
 check=validate({'records':records},verify_assets=False)
 if not check['valid']:raise ValueError('Existing platform validator rejected AI data: '+json.dumps(check['errors'],ensure_ascii=False))
 result=write_package(records,files,out,'materials-ai-reviewed-draft-v1');completion_file=folder/'.pipeline/ai-completions.json';completed=load_json(completion_file) if completion_file.exists() else {}
 for id in batch_ids:completed[id]={'responseSha256':digest(Path(response).read_bytes()),'package':str(Path(out).resolve())}
 atomic(completion_file,completed);return result

def merge_packages(packages,out):
 from platform_contracts import read_package,validate,asset_file
 index={m:{} for m in MODELS};files={}
 for path in packages:
  bundle=read_package(path);checked=validate(bundle,ROOT.parent)
  if not checked['valid']:raise ValueError('Existing validator rejected batch package: '+str(checked['errors']))
  for model in MODELS:
   for row in bundle['records'][model]:
    r=copy.deepcopy(row)
    if model=='Asset':
     for item in [r['original']]+r.get('renditions',[]):
      source=asset_file(item['uri'],bundle['packageDir'],ROOT.parent);name='assets/'+item['sha256']+source.suffix.lower();files[name]=source.read_bytes();item['uri']=name
    old=index[model].get(r['id'])
    if old:
     unions=(['chapterIds'] if model=='Course' else ['knowledgeIds','assetIds'] if model=='Chapter' else [])+['sourceRecords']
     a={k:v for k,v in old.items() if k not in unions};b={k:v for k,v in r.items() if k not in unions}
     if canonical(a)!=canonical(b):raise ValueError('Conflicting stable ID; manual review required: '+model+'/'+r['id'])
     for key in unions:
      if key in old or key in r:
       values={canonical(v):v for v in old.get(key,[])+r.get(key,[])};old[key]=list(values.values())
    else:index[model][r['id']]=r
 records={m:list(index[m].values()) for m in MODELS};checked=validate({'records':records},verify_assets=False)
 if not checked['valid']:raise ValueError('Merged package rejected by existing validator: '+str(checked['errors']))
 from platform_generic import compare_packages
 duplicates=compare_packages({'records':records})['exactContentDuplicates']
 if duplicates:raise ValueError('Different IDs duplicate exact content; review before import: '+str(duplicates))
 return write_package(records,files,out,'materials-merged-batches-v1')

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--report');sub=p.add_subparsers(dest='command',required=True)
 q=sub.add_parser('init');q.add_argument('--library',required=True)
 q=sub.add_parser('add');q.add_argument('--library',required=True);q.add_argument('--file',required=True);q.add_argument('--source-id',required=True);q.add_argument('--pages');q.add_argument('--ocr',choices=['off','auto'],default='off');q.add_argument('--language',default='chi_sim+eng')
 q=sub.add_parser('link');q.add_argument('--library',required=True);q.add_argument('--source-id',required=True);q.add_argument('--url',required=True);q.add_argument('--title',required=True);q.add_argument('--evidence',required=True);q.add_argument('--reviewer',required=True)
 q=sub.add_parser('revise');q.add_argument('--library',required=True);q.add_argument('--source-id',required=True);q.add_argument('--file',required=True)
 q=sub.add_parser('merge');q.add_argument('--packages',nargs='+',required=True);q.add_argument('--out',required=True)
 for name in ['run','pack-ai','draft','prepare','accept-ai']:
  q=sub.add_parser(name);q.add_argument('--library',required=True)
  if name in ['pack-ai','draft','accept-ai']:q.add_argument('--out',required=True)
  if name=='accept-ai':q.add_argument('--input',required=True)
  if name=='pack-ai':q.add_argument('--max-chars',type=int,default=8000)
  if name=='draft':q.add_argument('--course-id',required=True);q.add_argument('--title',required=True)
  if name=='run':q.add_argument('--stop-after',type=int,help=argparse.SUPPRESS)
 a=p.parse_args()
 try:
  if a.command=='init':result={'library':str(init(a.library).resolve())}
  elif a.command=='add':result=add(a.library,a.file,a.source_id,a.pages,a.ocr,a.language)
  elif a.command=='link':result=add_link(a.library,a.source_id,a.url,a.title,a.evidence,a.reviewer)
  elif a.command=='revise':result=revise(a.library,a.source_id,a.file)
  elif a.command=='run':result=run(a.library,a.stop_after)
  elif a.command=='pack-ai':result=pack_ai(a.library,a.out,a.max_chars)
  elif a.command=='draft':result=literal_package(a.library,a.out,sid(a.course_id),a.title)
  elif a.command=='accept-ai':result=accept_ai(a.library,a.input,a.out)
  elif a.command=='merge':result=merge_packages(a.packages,a.out)
  else:
   r=run(a.library)
   if not r.get('ok'):result=r
   else:result={'processing':r,'aiBatches':pack_ai(a.library,Path(a.library)/'ai-batches')}
  if a.report:atomic(a.report,result)
  print(dump(result));return 2 if result.get('ok') is False else 0
 except (ValueError,OSError,ImportError,KeyError,TypeError) as e:
  result={'ok':False,'error':str(e),'hint':'Use a Python environment with pypdf and Pillow; no files are deleted'}
  if a.report:atomic(a.report,result)
  print(dump(result));return 2
if __name__=='__main__':raise SystemExit(main())

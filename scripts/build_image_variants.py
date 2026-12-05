"""Create reversible WebP derivatives; never write an original image."""
from pathlib import Path
from PIL import Image,ImageOps
from concurrent.futures import ThreadPoolExecutor,as_completed
import json,hashlib,time,os
ROOT=Path(__file__).resolve().parents[2]
FOLDERS={'medical-atlas':['images','netter'],'regional-anatomy-class':['netter','study-images'],'disease-biology-class':['assets']}
def convert(item):
 repo,rel=item;p=ROOT/repo/rel;b=p.read_bytes();sha=hashlib.sha256(b).hexdigest()
 with Image.open(p) as original:
  if original.width*original.height>40_000_000:return {'repo':repo,'original':rel,'skipped':'large raster: requires dedicated review','sha256':sha}
  im=ImageOps.exif_transpose(original);im=im.convert('RGBA' if 'A' in im.getbands() else 'RGB');icc=original.info.get('icc_profile',b'')
  row={'repo':repo,'original':rel,'sha256':sha,'bytes':len(b),'width':im.width,'height':im.height,'variants':{}}
  for name,edge,quality in [('thumb',480,88),('preview',1400,86)]:
   target=ROOT/repo/'optimized'/(rel+'.'+name+'.webp');target.parent.mkdir(parents=True,exist_ok=True)
   img=im.copy();img.thumbnail((edge,edge),Image.Resampling.LANCZOS)
   temporary=target.with_suffix('.tmp.webp')
   img.save(temporary,'WEBP',quality=quality,method=4,icc_profile=icc,exact=True)
   temporary.replace(target)
   row['variants'][name]={'path':target.relative_to(ROOT/repo).as_posix(),'bytes':target.stat().st_size,'width':img.width,'height':img.height,'quality':quality}
  return row
if __name__=='__main__':
 tasks=[(repo,p.relative_to(ROOT/repo).as_posix()) for repo,folders in FOLDERS.items() for folder in folders for p in (ROOT/repo/folder).rglob('*') if p.is_file() and p.suffix.lower() in ['.jpg','.jpeg','.png']]
 results=[];started=time.monotonic()
 for repo,rel in tasks:(ROOT/repo/'optimized'/rel).parent.mkdir(parents=True,exist_ok=True)
 with ThreadPoolExecutor(max_workers=4) as pool:
  for i,future in enumerate(as_completed([pool.submit(convert,t) for t in tasks]),1):
   results.append(future.result())
   if i%200==0:print(f'{i}/{len(tasks)} images, {time.monotonic()-started:.0f}s',flush=True)
 results.sort(key=lambda r:(r['repo'],r['original']))
 (ROOT/'course-atlas/docs/optimization/evidence').mkdir(parents=True,exist_ok=True)
 for repo in FOLDERS:
  records=[r for r in results if r['repo']==repo];dest=ROOT/repo/'optimized'/'manifest.json';dest.parent.mkdir(exist_ok=True)
  dest.write_text(json.dumps({'version':'20261201-p2','generator':'Pillow WebP; original files preserved','images':records},ensure_ascii=False,indent=2),encoding='utf8',newline=chr(10))
 (ROOT/'course-atlas/docs/optimization/evidence/media-build.json').write_text(json.dumps({'images':results,'elapsed_seconds':round(time.monotonic()-started,2)},ensure_ascii=False,indent=2),encoding='utf8',newline=chr(10))
 print('COMPLETE',len(results),'images',round(time.monotonic()-started),'seconds',flush=True)

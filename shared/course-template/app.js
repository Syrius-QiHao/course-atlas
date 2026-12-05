(() => {
 'use strict';
 const data=window.STANDARD_COURSE_DATA,main=document.querySelector('#main');
 const el=(tag,text,cls)=>{const e=document.createElement(tag);if(text!==undefined)e.textContent=String(text);if(cls)e.className=cls;return e;};
 const safe=uri=>{try{const u=new URL(uri,location.href);return ['http:','https:','file:'].includes(u.protocol)&&!u.username&&!u.password?u.href:'';}catch{return '';}};
 if(!data?.Course?.length){main.append(el('p','资料未能载入，请检查文件或重新生成。','error'));return;}
 const index=model=>new Map((data[model]||[]).map(x=>[x.id,x])),chapters=index('Chapter'),knowledge=index('Knowledge'),assets=index('Asset'),sources=index('Source');
 const course=data.Course[0];document.title=course.title;document.querySelector('#title').textContent=course.title;
 document.querySelector('#status').textContent='建设状态：'+course.status+'；医学审核：'+course.review.status;
 const sourceNote=record=>{
  const p=el('p','来源：','source');
  for(const citation of record.sourceRecords||[]){const s=sources.get(citation.sourceId);if(!s)continue;const label=s.title+(citation.locator?' · '+(typeof citation.locator==='string'?citation.locator:JSON.stringify(citation.locator)):'');
   if(s.uri?.startsWith('https://')&&safe(s.uri)){const a=el('a',label);a.href=safe(s.uri);a.rel='noopener noreferrer';a.target='_blank';p.append(a);}else p.append(el('span',label));p.append(el('span','；授权：'+s.rights.status+' '));
  }return p;
 };
 const viewer=document.querySelector('#viewer'),image=document.querySelector('#image');document.querySelector('#close').onclick=()=>viewer.close();
 function gallery(ids,parent){let shown=0;const grid=el('div',undefined,'gallery'),more=el('button','显示更多图谱');more.type='button';
  function append(){for(const id of ids.slice(shown,shown+6)){const a=assets.get(id);if(!a)continue;const card=el('article');
   if(a.kind!=='raster'||a.original.width*a.original.height>40000000&&!a.renditions?.length){const link=el('a','原始资源（使用专门工具打开）');link.href=safe(a.original.uri);link.download='';card.append(link,sourceNote(a));grid.append(card);continue;}
   const button=el('button');button.type='button';button.className='image-button';button.setAttribute('aria-label','查看资源 '+id);const thumb=(a.renditions||[]).find(x=>x.role==='thumbnail')||a.original;const img=el('img');img.alt=a.title||'原始资料图片';img.src=safe(thumb.uri);img.loading='lazy';img.decoding='async';img.onerror=()=>{img.replaceWith(el('span','图片未能载入，请检查发布资源。','error'));};button.append(img);button.onclick=()=>{const preview=(a.renditions||[]).find(x=>x.role==='preview')||a.original;document.querySelector('#image-title').textContent=a.title||'资料图片';image.src=safe(preview.uri);image.alt=a.title||'原始资料图片';const full=el('button','加载高清原图');full.type='button';full.dataset.original=safe(a.original.uri);full.onclick=()=>{image.src=safe(a.original.uri);full.textContent='已加载高清原图';};const original=document.querySelector('#original');original.replaceChildren(full);viewer.showModal();};card.append(button,sourceNote(a));grid.append(card);}shown+=6;more.hidden=shown>=ids.length;}
  parent.append(grid,more);more.onclick=append;append();
 }
 if(!course.chapterIds.length)main.append(el('p','当前没有获准公开展示的课程资料。未知或受限资源未打包，请先登记授权。','notice'));
 for(const id of course.chapterIds){const chapter=chapters.get(id);if(!chapter)continue;const section=el('section');section.id=id;const a=el('a',chapter.title);a.href='#'+encodeURIComponent(id);document.querySelector('#nav').append(a);section.append(el('h2',chapter.title),sourceNote(chapter));
  for(const kid of chapter.knowledgeIds){const k=knowledge.get(kid);if(!k)continue;const article=el('article');article.id=k.id;article.append(el('h3',k.title),el('span','医学审核：'+k.review.status,'badge'),el('div',k.body.text,'body'),sourceNote(k));section.append(article);}
  if(chapter.assetIds?.length)gallery(chapter.assetIds,section);
  for(const q of data.Question.filter(x=>x.chapterId===id)){const article=el('article'),details=el('details'),summary=el('summary','查看原资料答案');article.append(el('h3',q.stem),el('span','医学审核：'+q.review.status,'badge'));for(const option of q.options||[])article.append(el('p',option.id+' '+option.text));details.append(summary,el('p',q.answer.text||(q.answer.optionIds||[]).join('、')||'原资料未提供可核验答案，保持待核。'));article.append(details,sourceNote(q));section.append(article);}
  main.append(section);
 }
 const external=el('section');external.append(el('h2','资料来源与外部链接'));
 for(const s of data.Source){if(s.uri?.startsWith('https://')){const a=el('a',s.title+'（仅外部链接）');a.href=safe(s.uri);a.target='_blank';a.rel='noopener noreferrer';const line=el('p');line.append(a);external.append(line);}}
 main.append(external);window.StandardCourseReady=true;
})();
